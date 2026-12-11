from __future__ import annotations

import json
import os
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .config import AppPaths, default_paths
from .exporters import export_cues, safe_output_stem
from .ffmpeg import (
    SUPPORTED_EXTENSIONS,
    find_ffmpeg,
    install_instructions,
)
from .hardware import MODEL_NAMES, detect_hardware, model_options
from .jobs import JobManager, JobStore
from .models import Cue, SubtitleOptions, TranscriptionConfig, Word


class WordPayload(BaseModel):
    start: float
    end: float
    text: str
    probability: float | None = None


class CuePayload(BaseModel):
    id: int | None = None
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str = Field(min_length=1)
    words: list[WordPayload] = Field(default_factory=list)


class CueUpdatePayload(BaseModel):
    cues: list[CuePayload]


def _parse_formats(value: str) -> tuple[str, ...]:
    formats = tuple(item.strip().lower() for item in value.split(",") if item.strip())
    if not formats:
        return ("srt", "vtt", "txt")
    invalid = set(formats) - {"srt", "vtt", "txt"}
    if invalid:
        raise ValueError(f"Unsupported formats: {', '.join(sorted(invalid))}")
    return formats


def _safe_upload_name(filename: str, index: int) -> str:
    name = Path(filename or f"input-{index}").name
    sanitized = "".join(
        char if char.isalnum() or char in "-_. ()[]" else "_" for char in name
    ).strip(" .")
    return sanitized or f"input-{index}"


def _public_item(item: dict[str, Any], job_id: str) -> dict[str, Any]:
    outputs = item.get("outputs", {})
    cues = item.get("cues", [])
    return {
        "id": item.get("id", ""),
        "source_name": item.get("source_name", ""),
        "status": item.get("status", ""),
        "progress": round(float(item.get("progress", 0.0)), 1),
        "phase": item.get("phase", ""),
        "message": item.get("message", ""),
        "duration": item.get("duration"),
        "error": item.get("error"),
        "cue_count": len(cues) if cues else int(item.get("cue_count", 0)),
        "downloads": {
            output_format: f"/api/jobs/{job_id}/items/{item['id']}/download/{output_format}"
            for output_format in outputs
        },
    }


def _public_job(job: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": job["id"],
        "created_at": job["created_at"],
        "updated_at": job["updated_at"],
        "status": job["status"],
        "error": job.get("error"),
        "config": job["config"],
        "items": [_public_item(item, job["id"]) for item in job["items"]],
    }


def _static_dir() -> Path:
    return Path(__file__).resolve().parent / "static"


def create_app(
    paths: AppPaths | None = None,
    static_dir: Path | None = None,
) -> FastAPI:
    app_paths = paths or default_paths()
    app_paths.ensure()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.paths = app_paths
        app.state.store = JobStore(app_paths.database_path)
        app.state.store.mark_running_interrupted()
        app.state.manager = JobManager(app.state.store, app_paths)
        try:
            yield
        finally:
            app.state.manager.shutdown()
            app.state.store.close()

    app = FastAPI(
        title="Persian Subtitles Creator",
        description="Local-only Persian subtitle and transcript generation.",
        version=__version__,
        lifespan=lifespan,
    )

    allowed_hosts = os.environ.get(
        "PSC_ALLOWED_HOSTS",
        "localhost,127.0.0.1,testserver,0.0.0.0,::1,[::1]",
    ).split(",")
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def store(request: Request) -> JobStore:
        return request.app.state.store

    def manager(request: Request) -> JobManager:
        return request.app.state.manager

    @app.get("/api/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "version": __version__}

    @app.get("/api/system")
    def system_info() -> dict[str, Any]:
        hardware = detect_hardware()
        return {
            "version": __version__,
            "hardware": hardware.to_dict(),
            "models": model_options(),
            "ffmpeg": {
                "available": hardware.ffmpeg_available,
                "version": hardware.ffmpeg_version,
                "install_instructions": install_instructions(),
            },
            "paths": {
                "model_cache": str(app_paths.models_dir),
                "data": str(app_paths.data_dir),
            },
            "privacy": {
                "host": "127.0.0.1 by default",
                "telemetry": False,
                "uploads": False,
                "model_downloads": "explicit only",
            },
        }

    @app.post("/api/jobs", status_code=202)
    async def create_job(
        request: Request,
        files: Annotated[list[UploadFile], File(description="Media files")],
        model: Annotated[str, Form()] = "auto",
        timing_mode: Annotated[str, Form()] = "segment",
        formats: Annotated[str, Form()] = "srt,vtt,txt",
        max_chars: Annotated[int, Form()] = 42,
        max_lines: Annotated[int, Form()] = 2,
        max_duration: Annotated[float, Form()] = 7.0,
        min_duration: Annotated[float, Form()] = 1.2,
        beam_size: Annotated[int, Form()] = 5,
        cpu_threads: Annotated[int, Form()] = 0,
        compute_type: Annotated[str, Form()] = "auto",
        model_dir: Annotated[str, Form()] = "",
        vad_filter: Annotated[bool, Form()] = True,
    ) -> dict[str, Any]:
        if not files:
            raise HTTPException(status_code=400, detail="Upload at least one media file.")
        try:
            find_ffmpeg()
        except RuntimeError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        selected_model = model.strip()
        if selected_model == "auto":
            selected_model = detect_hardware().suggested_model
        if not selected_model:
            raise HTTPException(status_code=400, detail="Model is required.")
        if selected_model not in MODEL_NAMES and not model_dir.strip():
            raise HTTPException(status_code=400, detail=f"Unknown model: {selected_model}")
        if model_dir.strip() and not Path(model_dir).expanduser().exists():
            raise HTTPException(status_code=400, detail="The local model folder does not exist.")

        try:
            config = TranscriptionConfig(
                model=selected_model,
                model_dir=model_dir.strip() or None,
                timing_mode=timing_mode,  # type: ignore[arg-type]
                formats=_parse_formats(formats),  # type: ignore[arg-type]
                beam_size=beam_size,
                cpu_threads=cpu_threads,
                compute_type=compute_type,
                vad_filter=vad_filter,
                subtitle_options=SubtitleOptions(
                    max_chars_per_line=max_chars,
                    max_lines=max_lines,
                    max_duration=max_duration,
                    min_duration=min_duration,
                ),
            )
            config.validate()
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        job_id = uuid.uuid4().hex
        upload_dir = request.app.state.paths.uploads_dir / job_id
        upload_dir.mkdir(parents=True, exist_ok=True)
        items: list[dict[str, str]] = []
        try:
            for index, upload in enumerate(files):
                original_name = _safe_upload_name(upload.filename or "", index)
                suffix = Path(original_name).suffix.lower()
                if suffix not in SUPPORTED_EXTENSIONS:
                    raise HTTPException(
                        status_code=400,
                        detail=f"Unsupported file type for {original_name}.",
                    )
                destination = upload_dir / f"{index:03d}-{original_name}"
                with destination.open("wb") as handle:
                    while chunk := await upload.read(1024 * 1024):
                        handle.write(chunk)
                await upload.close()
                item_id = uuid.uuid4().hex[:12]
                work_dir = request.app.state.paths.jobs_dir / job_id / item_id
                output_dir = work_dir / "output"
                work_dir.mkdir(parents=True, exist_ok=True)
                output_dir.mkdir(parents=True, exist_ok=True)
                items.append(
                    {
                        "id": item_id,
                        "source_name": Path(upload.filename or original_name).name,
                        "input_path": str(destination),
                        "work_dir": str(work_dir),
                        "output_dir": str(output_dir),
                    }
                )
        except Exception:
            shutil.rmtree(upload_dir, ignore_errors=True)
            shutil.rmtree(request.app.state.paths.jobs_dir / job_id, ignore_errors=True)
            raise

        if not items:
            raise HTTPException(status_code=400, detail="No valid media files were uploaded.")
        job_id = store(request).create_job(config, items, job_id=job_id)
        manager(request).submit(job_id)
        job = store(request).get_job(job_id)
        assert job is not None
        return _public_job(job)

    @app.get("/api/jobs")
    def list_jobs(request: Request, limit: int = 50) -> list[dict[str, Any]]:
        return [_public_job(job) for job in store(request).list_jobs(max(1, min(limit, 200)))]

    @app.get("/api/jobs/{job_id}")
    def get_job(request: Request, job_id: str) -> dict[str, Any]:
        job = store(request).get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        return _public_job(job)

    @app.post("/api/jobs/{job_id}/cancel")
    def cancel_job(request: Request, job_id: str) -> dict[str, Any]:
        job = store(request).get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        if not manager(request).cancel(job_id):
            raise HTTPException(status_code=409, detail="Job is not running.")
        return {"status": "cancelled"}

    @app.post("/api/jobs/{job_id}/resume")
    def resume_job(request: Request, job_id: str) -> dict[str, Any]:
        job = store(request).get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        if job["status"] == "running":
            raise HTTPException(status_code=409, detail="Job is already running.")
        manager(request).resume(job_id)
        return {"status": "queued"}

    @app.get("/api/jobs/{job_id}/items/{item_id}/cues")
    def get_cues(request: Request, job_id: str, item_id: str) -> dict[str, Any]:
        job = store(request).get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        item = next((entry for entry in job["items"] if entry["id"] == item_id), None)
        if not item:
            raise HTTPException(status_code=404, detail="Item not found.")
        return {
            "item": _public_item(item, job_id),
            "config": job["config"],
            "cues": item.get("cues", []),
        }

    @app.patch("/api/jobs/{job_id}/items/{item_id}/cues")
    def update_cues(
        request: Request,
        job_id: str,
        item_id: str,
        payload: CueUpdatePayload,
    ) -> dict[str, Any]:
        job = store(request).get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        item = next((entry for entry in job["items"] if entry["id"] == item_id), None)
        if not item:
            raise HTTPException(status_code=404, detail="Item not found.")
        cues: list[Cue] = []
        for index, cue in enumerate(sorted(payload.cues, key=lambda value: value.start), start=1):
            if cue.end <= cue.start:
                raise HTTPException(status_code=400, detail=f"Cue {index} ends before it starts.")
            if not cue.text.strip():
                raise HTTPException(status_code=400, detail=f"Cue {index} is empty.")
            cues.append(
                Cue(
                    id=index,
                    start=cue.start,
                    end=cue.end,
                    text=cue.text.strip(),
                    words=[
                        Word(
                            start=word.start,
                            end=word.end,
                            text=word.text,
                            probability=word.probability,
                        )
                        for word in cue.words
                    ],
                )
            )
        store(request).save_cues(item_id, cues)
        config = TranscriptionConfig.from_dict(job["config"])
        output_dir = Path(item["output_dir"])
        outputs = export_cues(
            cues,
            output_dir / safe_output_stem(item["source_name"]),
            config.formats,
            config.timing_mode,
        )
        store(request).update_item(
            item_id,
            outputs_json=json.dumps(
                {key: str(value) for key, value in outputs.items()},
                ensure_ascii=False,
            ),
        )
        updated = store(request).get_job(job_id)
        assert updated is not None
        public_item = next(entry for entry in updated["items"] if entry["id"] == item_id)
        return {"item": _public_item(public_item, job_id), "cues": [cue.to_dict() for cue in cues]}

    @app.get("/api/jobs/{job_id}/items/{item_id}/download/{output_format}")
    def download(
        request: Request,
        job_id: str,
        item_id: str,
        output_format: str,
    ) -> FileResponse:
        job = store(request).get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        item = next((entry for entry in job["items"] if entry["id"] == item_id), None)
        if not item:
            raise HTTPException(status_code=404, detail="Item not found.")
        path_value = item.get("outputs", {}).get(output_format)
        if not path_value:
            raise HTTPException(status_code=404, detail="Output is not available.")
        path = Path(path_value).resolve()
        allowed_root = Path(item["output_dir"]).resolve()
        if allowed_root not in path.parents or not path.is_file():
            raise HTTPException(status_code=404, detail="Output is not available.")
        filename = f"{safe_output_stem(item['source_name'])}.{output_format}"
        return FileResponse(path, filename=filename)

    @app.delete("/api/jobs/{job_id}")
    def delete_job(request: Request, job_id: str) -> dict[str, str]:
        job = store(request).get_job(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        manager(request).cancel(job_id)
        store(request).delete_job(job_id)
        shutil.rmtree(request.app.state.paths.uploads_dir / job_id, ignore_errors=True)
        shutil.rmtree(request.app.state.paths.jobs_dir / job_id, ignore_errors=True)
        return {"status": "deleted"}

    static_root = static_dir or _static_dir()
    if (static_root / "index.html").exists():
        assets_dir = static_root / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/{full_path:path}")
        def spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not found.")
            candidate = (static_root / full_path).resolve()
            if candidate.is_file() and static_root.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(static_root / "index.html")

    elif static_dir is None:

        @app.get("/")
        def root_without_build() -> JSONResponse:
            return JSONResponse(
                {
                    "service": "Persian Subtitles Creator",
                    "version": __version__,
                    "message": "The API is running. Build the frontend with `npm run build`.",
                }
            )

    return app


app = create_app()
