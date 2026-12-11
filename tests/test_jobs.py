from __future__ import annotations

from pathlib import Path

from persian_subtitles_creator.jobs import JobStore
from persian_subtitles_creator.models import Cue, TranscriptionConfig


def test_job_store_round_trip(tmp_path: Path) -> None:
    store = JobStore(tmp_path / "jobs.sqlite3")
    try:
        item_id = "abc123"
        job_id = store.create_job(
            TranscriptionConfig(model="tiny"),
            [
                {
                    "id": item_id,
                    "source_name": "sample.mp4",
                    "input_path": "/tmp/sample.mp4",
                    "work_dir": "/tmp/work",
                    "output_dir": "/tmp/output",
                }
            ],
        )
        store.update_item(item_id, status="completed", progress=100.0)
        store.save_cues(item_id, [Cue(1, 0.0, 1.0, "سلام")])
        job = store.get_job(job_id)
        assert job is not None
        assert job["items"][0]["status"] == "completed"
        assert job["items"][0]["cues"][0]["text"] == "سلام"
        assert store.list_jobs()[0]["id"] == job_id
    finally:
        store.close()
