from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from .engine import run_transcription_file
from .models import TranscriptionConfig


class EventWriter:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = path.open("a", encoding="utf-8")

    def emit(self, event: dict[str, Any]) -> None:
        self._handle.write(json.dumps(event, ensure_ascii=False) + "\n")
        self._handle.flush()

    def close(self) -> None:
        self._handle.close()


def run_worker(spec_path: Path) -> int:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    events = EventWriter(Path(spec["events_path"]))
    try:
        config = TranscriptionConfig.from_dict(spec["config"])
        events.emit(
            {
                "type": "progress",
                "phase": "starting",
                "progress": 0.0,
                "message": f"Preparing {spec['source_name']}",
            }
        )
        result, outputs = run_transcription_file(
            Path(spec["input_path"]),
            Path(spec["output_dir"]),
            config,
            progress=lambda phase, progress, message: events.emit(
                {
                    "type": "progress",
                    "phase": phase,
                    "progress": progress,
                    "message": message,
                }
            ),
            work_dir=Path(spec["work_dir"]),
        )
        payload = result.to_dict()
        payload["outputs"] = {key: str(value) for key, value in outputs.items()}
        Path(spec["result_path"]).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        events.emit({"type": "complete", "phase": "complete", "progress": 100.0})
        return 0
    except KeyboardInterrupt:
        events.emit({"type": "error", "error": "Worker interrupted"})
        return 130
    except Exception as exc:
        events.emit({"type": "error", "error": f"{type(exc).__name__}: {exc}"})
        return 1
    finally:
        events.close()


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: python -m persian_subtitles_creator.worker SPEC.json", file=sys.stderr)
        return 2
    return run_worker(Path(sys.argv[1]))


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    raise SystemExit(main())
