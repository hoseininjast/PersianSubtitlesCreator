from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from .config import AppPaths
from .models import Cue, TranscriptionConfig

JOB_STATUSES = {
    "queued",
    "running",
    "completed",
    "failed",
    "partial",
    "cancelled",
    "interrupted",
}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class JobStore:
    def __init__(self, database_path: Path):
        database_path.parent.mkdir(parents=True, exist_ok=True)
        self.database_path = database_path
        self._lock = threading.RLock()
        self._connection = sqlite3.connect(database_path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute("PRAGMA foreign_keys=ON")
        self._initialize()

    def _initialize(self) -> None:
        with self._lock, self._connection:
            self._connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    status TEXT NOT NULL,
                    config_json TEXT NOT NULL,
                    error TEXT
                );

                CREATE TABLE IF NOT EXISTS job_items (
                    id TEXT PRIMARY KEY,
                    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                    position INTEGER NOT NULL,
                    source_name TEXT NOT NULL,
                    input_path TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress REAL NOT NULL DEFAULT 0,
                    phase TEXT NOT NULL DEFAULT '',
                    message TEXT NOT NULL DEFAULT '',
                    duration REAL,
                    work_dir TEXT NOT NULL,
                    output_dir TEXT NOT NULL,
                    result_path TEXT,
                    cues_json TEXT,
                    outputs_json TEXT NOT NULL DEFAULT '{}',
                    error TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_job_items_job
                    ON job_items(job_id, position);

                CREATE TABLE IF NOT EXISTS job_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                    item_id TEXT,
                    created_at REAL NOT NULL,
                    event_json TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_job_events_job
                    ON job_events(job_id, id);
                """
            )

    def close(self) -> None:
        with self._lock:
            self._connection.close()

    def create_job(
        self,
        config: TranscriptionConfig,
        items: list[dict[str, str]],
        job_id: str | None = None,
    ) -> str:
        job_id = job_id or uuid.uuid4().hex
        now = time.time()
        with self._lock, self._connection:
            self._connection.execute(
                """
                INSERT INTO jobs(id, created_at, updated_at, status, config_json)
                VALUES (?, ?, ?, 'queued', ?)
                """,
                (job_id, now, now, _json(config.to_dict())),
            )
            for position, item in enumerate(items):
                item_id = item.get("id") or uuid.uuid4().hex[:12]
                self._connection.execute(
                    """
                    INSERT INTO job_items(
                        id, job_id, position, source_name, input_path, status,
                        work_dir, output_dir
                    ) VALUES (?, ?, ?, ?, ?, 'pending', ?, ?)
                    """,
                    (
                        item_id,
                        job_id,
                        position,
                        item["source_name"],
                        item["input_path"],
                        item["work_dir"],
                        item["output_dir"],
                    ),
                )
        return job_id

    def update_job(self, job_id: str, status: str, error: str | None = None) -> None:
        if status not in JOB_STATUSES:
            raise ValueError(f"Unknown job status: {status}")
        with self._lock, self._connection:
            self._connection.execute(
                "UPDATE jobs SET status = ?, error = ?, updated_at = ? WHERE id = ?",
                (status, error, time.time(), job_id),
            )

    def update_item(self, item_id: str, **fields: Any) -> None:
        allowed = {
            "status",
            "progress",
            "phase",
            "message",
            "duration",
            "result_path",
            "cues_json",
            "outputs_json",
            "error",
        }
        updates = {key: value for key, value in fields.items() if key in allowed}
        if not updates:
            return
        assignments = ", ".join(f"{key} = ?" for key in updates)
        values = [*list(updates.values()), item_id]
        with self._lock, self._connection:
            self._connection.execute(f"UPDATE job_items SET {assignments} WHERE id = ?", values)

    def add_event(self, job_id: str, event: dict[str, Any], item_id: str | None = None) -> None:
        with self._lock, self._connection:
            self._connection.execute(
                """
                INSERT INTO job_events(job_id, item_id, created_at, event_json)
                VALUES (?, ?, ?, ?)
                """,
                (job_id, item_id, time.time(), _json(event)),
            )

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._connection.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
            if not job:
                return None
            items = self._connection.execute(
                "SELECT * FROM job_items WHERE job_id = ? ORDER BY position",
                (job_id,),
            ).fetchall()
        payload = dict(job)
        payload["config"] = json.loads(payload.pop("config_json"))
        payload["items"] = [self._serialize_item(row) for row in items]
        return payload

    def get_item(self, item_id: str) -> dict[str, Any] | None:
        with self._lock:
            item = self._connection.execute(
                "SELECT * FROM job_items WHERE id = ?",
                (item_id,),
            ).fetchone()
        return self._serialize_item(item) if item else None

    def _serialize_item(self, row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        try:
            item["outputs"] = json.loads(item.pop("outputs_json"))
        except json.JSONDecodeError:
            item["outputs"] = {}
        cues_json = item.pop("cues_json", None)
        item["cues"] = json.loads(cues_json) if cues_json else []
        return item

    def list_jobs(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        jobs: list[dict[str, Any]] = []
        for row in rows:
            job = dict(row)
            job["config"] = json.loads(job.pop("config_json"))
            items = self._connection.execute(
                """
                SELECT id, status, progress, source_name
                FROM job_items
                WHERE job_id = ?
                ORDER BY position
                """,
                (job["id"],),
            ).fetchall()
            job["items"] = [dict(item) for item in items]
            jobs.append(job)
        return jobs

    def get_cues(self, item_id: str) -> list[Cue]:
        item = self.get_item(item_id)
        if not item:
            return []
        return [Cue.from_dict(cue) for cue in item.get("cues", [])]

    def save_cues(self, item_id: str, cues: list[Cue]) -> None:
        self.update_item(item_id, cues_json=_json([cue.to_dict() for cue in cues]))

    def mark_running_interrupted(self) -> None:
        now = time.time()
        with self._lock, self._connection:
            self._connection.execute(
                "UPDATE jobs SET status = 'interrupted', updated_at = ? WHERE status = 'running'",
                (now,),
            )
            self._connection.execute(
                """
                UPDATE job_items
                SET status = 'interrupted', message = 'Service stopped while this item was running'
                WHERE status = 'running'
                """
            )

    def pending_items(self, job_id: str) -> list[dict[str, Any]]:
        job = self.get_job(job_id)
        if not job:
            return []
        return [item for item in job["items"] if item["status"] not in ("completed", "cancelled")]

    def delete_job(self, job_id: str) -> None:
        with self._lock, self._connection:
            self._connection.execute("DELETE FROM jobs WHERE id = ?", (job_id,))


class JobManager:
    def __init__(self, store: JobStore, paths: AppPaths):
        self.store = store
        self.paths = paths
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="psub-job")
        self._cancelled_jobs: set[str] = set()
        self._processes: dict[str, subprocess.Popen[str]] = {}
        self._lock = threading.RLock()

    def submit(self, job_id: str) -> None:
        with self._lock:
            self._cancelled_jobs.discard(job_id)
        self._executor.submit(self._run_job, job_id)

    def resume(self, job_id: str) -> None:
        job = self.store.get_job(job_id)
        if not job:
            raise KeyError(job_id)
        if job["status"] == "running":
            return
        for item in job["items"]:
            if item["status"] != "completed":
                self.store.update_item(
                    item["id"],
                    status="pending",
                    progress=0.0,
                    phase="",
                    message="Waiting to resume",
                    error=None,
                )
        self.store.update_job(job_id, "queued", None)
        self.submit(job_id)

    def cancel(self, job_id: str) -> bool:
        job = self.store.get_job(job_id)
        if not job or job["status"] not in ("queued", "running"):
            return False
        with self._lock:
            self._cancelled_jobs.add(job_id)
            process = self._processes.get(job_id)
        if process and process.poll() is None:
            process.terminate()
        self.store.update_job(job_id, "cancelled", "Cancelled by user")
        return True

    def shutdown(self) -> None:
        with self._lock:
            processes = list(self._processes.items())
        for job_id, process in processes:
            if process.poll() is None:
                self._cancelled_jobs.add(job_id)
                process.terminate()
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _run_job(self, job_id: str) -> None:
        job = self.store.get_job(job_id)
        if not job:
            return
        self.store.update_job(job_id, "running", None)
        had_failure = False
        was_cancelled = False
        for item in job["items"]:
            if item["status"] == "completed":
                continue
            with self._lock:
                if job_id in self._cancelled_jobs:
                    was_cancelled = True
                    break
            success = self._run_item(job_id, item, job["config"])
            if not success:
                if job_id in self._cancelled_jobs:
                    was_cancelled = True
                    break
                had_failure = True

        if was_cancelled:
            self.store.update_job(job_id, "cancelled", "Cancelled by user")
        elif had_failure:
            self.store.update_job(job_id, "partial", "One or more files failed")
        else:
            self.store.update_job(job_id, "completed", None)

    def _run_item(self, job_id: str, item: dict[str, Any], config_payload: dict[str, Any]) -> bool:
        work_dir = Path(item["work_dir"])
        work_dir.mkdir(parents=True, exist_ok=True)
        output_dir = Path(item["output_dir"])
        output_dir.mkdir(parents=True, exist_ok=True)
        events_path = work_dir / "events.jsonl"
        result_path = work_dir / "result.json"
        spec_path = work_dir / "spec.json"
        spec = {
            "input_path": item["input_path"],
            "source_name": item["source_name"],
            "work_dir": str(work_dir),
            "output_dir": str(output_dir),
            "result_path": str(result_path),
            "events_path": str(events_path),
            "config": config_payload,
        }
        spec_path.write_text(_json(spec), encoding="utf-8")
        events_path.write_text("", encoding="utf-8")

        self.store.update_item(
            item["id"],
            status="running",
            progress=0.0,
            phase="starting",
            message="Starting worker",
            error=None,
        )
        self.store.add_event(
            job_id,
            {"type": "item_started", "name": item["source_name"]},
            item_id=item["id"],
        )

        command = [sys.executable, "-m", "persian_subtitles_creator.worker", str(spec_path)]
        process = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
        with self._lock:
            self._processes[job_id] = process

        final_event: dict[str, Any] | None = None
        with events_path.open("r", encoding="utf-8") as event_file:
            while True:
                line = event_file.readline()
                if line:
                    try:
                        event = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    self._handle_worker_event(job_id, item["id"], event)
                    if event.get("type") in ("complete", "error"):
                        final_event = event
                    continue

                if process.poll() is not None:
                    break
                with self._lock:
                    cancelled = job_id in self._cancelled_jobs
                if cancelled and process.poll() is None:
                    process.terminate()
                time.sleep(0.2)

            for line in event_file:
                try:
                    event = json.loads(line)
                except json.JSONDecodeError:
                    continue
                self._handle_worker_event(job_id, item["id"], event)
                if event.get("type") in ("complete", "error"):
                    final_event = event

        stderr = ""
        if process.stderr:
            stderr = process.stderr.read()
        exit_code = process.wait()
        with self._lock:
            self._processes.pop(job_id, None)
            cancelled = job_id in self._cancelled_jobs

        if cancelled:
            self.store.update_item(
                item["id"],
                status="cancelled",
                message="Cancelled by user",
            )
            return False

        if exit_code == 0 and result_path.exists():
            try:
                result = json.loads(result_path.read_text(encoding="utf-8"))
                cues = [Cue.from_dict(cue) for cue in result["cues"]]
                self.store.update_item(
                    item["id"],
                    status="completed",
                    progress=100.0,
                    phase="complete",
                    message="Finished",
                    duration=result.get("duration"),
                    result_path=str(result_path),
                    cues_json=_json([cue.to_dict() for cue in cues]),
                    outputs_json=_json(result.get("outputs", {})),
                    error=None,
                )
                self.store.add_event(
                    job_id,
                    {"type": "item_completed", "name": item["source_name"]},
                    item_id=item["id"],
                )
                return True
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                stderr = f"Invalid worker result: {exc}\n{stderr}".strip()

        error = (final_event or {}).get("error") or stderr.strip() or "Worker failed"
        self.store.update_item(
            item["id"],
            status="failed",
            phase="error",
            message="Failed",
            error=error[-4000:],
        )
        self.store.add_event(
            job_id,
            {"type": "item_failed", "name": item["source_name"], "error": error[-1000:]},
            item_id=item["id"],
        )
        return False

    def _handle_worker_event(self, job_id: str, item_id: str, event: dict[str, Any]) -> None:
        if event.get("type") == "progress":
            self.store.update_item(
                item_id,
                progress=max(0.0, min(100.0, float(event.get("progress", 0.0)))),
                phase=str(event.get("phase", "")),
                message=str(event.get("message", "")),
            )
        self.store.add_event(job_id, event, item_id=item_id)
