from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from persian_subtitles_creator import api
from persian_subtitles_creator.api import create_app
from persian_subtitles_creator.config import AppPaths
from persian_subtitles_creator.jobs import JobStore
from persian_subtitles_creator.models import Cue, TranscriptionConfig


def make_paths(tmp_path: Path) -> AppPaths:
    return AppPaths(
        data_dir=tmp_path / "data",
        models_dir=tmp_path / "models",
        jobs_dir=tmp_path / "data" / "jobs",
        uploads_dir=tmp_path / "data" / "uploads",
        database_path=tmp_path / "data" / "jobs.sqlite3",
    )


def test_health_and_system(tmp_path: Path) -> None:
    app = create_app(paths=make_paths(tmp_path), static_dir=tmp_path / "missing")
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        system = client.get("/api/system")
        assert system.status_code == 200
        payload = system.json()
        assert payload["privacy"]["telemetry"] is False
        assert payload["models"]
        assert "suggested_model" in payload["hardware"]


def test_job_list_starts_empty(tmp_path: Path) -> None:
    app = create_app(paths=make_paths(tmp_path), static_dir=tmp_path / "missing")
    with TestClient(app) as client:
        response = client.get("/api/jobs")
        assert response.status_code == 200
        assert response.json() == []


def test_job_list_serializes_summary_items(tmp_path: Path) -> None:
    paths = make_paths(tmp_path)
    paths.ensure()
    store = JobStore(paths.database_path)
    try:
        job_id = store.create_job(
            TranscriptionConfig(model="tiny"),
            [
                {
                    "id": "item123",
                    "source_name": "sample.wav",
                    "input_path": str(tmp_path / "sample.wav"),
                    "work_dir": str(tmp_path / "work"),
                    "output_dir": str(tmp_path / "output"),
                }
            ],
        )
        store.update_item("item123", status="completed", progress=100.0)
        store.save_cues("item123", [Cue(1, 0.0, 1.0, "سلام")])
    finally:
        store.close()

    app = create_app(paths=paths, static_dir=tmp_path / "missing")
    with TestClient(app) as client:
        response = client.get("/api/jobs")
        assert response.status_code == 200
        jobs = response.json()
        assert jobs[0]["id"] == job_id
        assert jobs[0]["items"][0]["id"] == "item123"
        assert jobs[0]["items"][0]["status"] == "completed"


def test_upload_creates_local_job_and_delete_cleans_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    paths = make_paths(tmp_path)
    monkeypatch.setattr(api, "find_ffmpeg", lambda: "/fake/ffmpeg")
    monkeypatch.setattr(api.JobManager, "submit", lambda _self, _job_id: None)
    app = create_app(paths=paths, static_dir=tmp_path / "missing")

    with TestClient(app) as client:
        response = client.post(
            "/api/jobs",
            files={"files": ("sample.wav", b"RIFF", "audio/wav")},
            data={"model": "tiny", "formats": "srt,vtt"},
        )
        assert response.status_code == 202, response.text
        job = response.json()
        assert job["status"] == "queued"
        assert job["items"][0]["source_name"] == "sample.wav"
        assert (paths.uploads_dir / job["id"]).is_dir()

        deleted = client.delete(f"/api/jobs/{job['id']}")
        assert deleted.status_code == 200
        assert not (paths.uploads_dir / job["id"]).exists()
