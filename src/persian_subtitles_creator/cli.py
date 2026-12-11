from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import threading
import time
import webbrowser
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .config import default_paths
from .ffmpeg import SUPPORTED_EXTENSIONS, find_ffmpeg, install_instructions
from .hardware import detect_hardware, model_options
from .models import (
    BatchItemState,
    BatchState,
    SubtitleOptions,
    TranscriptionConfig,
    input_fingerprint,
)


def _print_progress(phase: str, progress: float, message: str) -> None:
    width = 28
    filled = min(width, max(0, round(width * progress / 100)))
    bar = "#" * filled + "-" * (width - filled)
    print(f"\r[{bar}] {progress:5.1f}%  {phase:<13}  {message[:70]}", end="", flush=True)
    if progress >= 100:
        print()


def _parse_formats(value: str) -> tuple[str, ...]:
    formats = tuple(item.strip().lower() for item in value.split(",") if item.strip())
    if not formats:
        raise argparse.ArgumentTypeError("At least one output format is required.")
    invalid = set(formats) - {"srt", "vtt", "txt"}
    if invalid:
        raise argparse.ArgumentTypeError(f"Unsupported formats: {', '.join(sorted(invalid))}")
    return formats


def _collect_inputs(values: list[str]) -> list[Path]:
    inputs: list[Path] = []
    for value in values:
        path = Path(value).expanduser().resolve()
        if path.is_dir():
            for candidate in sorted(path.iterdir()):
                if candidate.is_file() and candidate.suffix.lower() in SUPPORTED_EXTENSIONS:
                    inputs.append(candidate)
        else:
            inputs.append(path)
    unique: list[Path] = []
    seen: set[Path] = set()
    for path in inputs:
        if path not in seen:
            seen.add(path)
            unique.append(path)
    return unique


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _save_state(state: BatchState, path: Path) -> None:
    state.updated_at = _now()
    path.write_text(
        json.dumps(state.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _load_state(path: Path) -> BatchState | None:
    if not path.exists():
        return None
    try:
        return BatchState.from_dict(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, json.JSONDecodeError):
        return None


def _write_outputs_exist(item: BatchItemState) -> bool:
    return bool(item.outputs) and all(Path(path).exists() for path in item.outputs.values())


def command_transcribe(args: argparse.Namespace) -> int:
    try:
        find_ffmpeg()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 2

    inputs = _collect_inputs(args.inputs)
    if not inputs:
        print("No supported media files found.", file=sys.stderr)
        return 2
    output_dir = Path(args.output).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    state_path = output_dir / ".psub-batch.json"

    model = args.model
    if model == "auto":
        model = detect_hardware().suggested_model
    config = TranscriptionConfig(
        model=model,
        language=args.language,
        device=args.device,
        compute_type=args.compute_type,
        cpu_threads=args.cpu_threads,
        beam_size=args.beam_size,
        vad_filter=not args.no_vad,
        model_dir=args.model_dir,
        timing_mode=args.timing,
        subtitle_options=SubtitleOptions(
            max_chars_per_line=args.max_chars,
            max_lines=args.max_lines,
            max_duration=args.max_duration,
            min_duration=args.min_duration,
        ),
        formats=_parse_formats(args.formats),
    )
    try:
        config.validate()
    except ValueError as exc:
        print(f"Invalid configuration: {exc}", file=sys.stderr)
        return 2

    missing_inputs = [path for path in inputs if not path.is_file()]
    if missing_inputs:
        print(f"Input file does not exist: {missing_inputs[0]}", file=sys.stderr)
        return 2

    state = _load_state(state_path) if args.resume else None
    if state is not None and state.config != config.to_dict():
        print(
            "Transcription settings changed; starting a new batch state. "
            "Existing output files may be replaced.",
            file=sys.stderr,
        )
        state = None
    if state is None:
        state = BatchState(
            version=1,
            config=config.to_dict(),
            items=[],
            created_at=_now(),
            updated_at=_now(),
        )
    by_key = {(item.input_path, item.fingerprint): item for item in state.items}
    for input_path in inputs:
        fingerprint = input_fingerprint(input_path)
        key = (str(input_path), fingerprint)
        if key not in by_key:
            item = BatchItemState(input_path=str(input_path), fingerprint=fingerprint)
            state.items.append(item)
            by_key[key] = item
    _save_state(state, state_path)

    from .engine import run_transcription_file

    failed = False
    for input_path in inputs:
        fingerprint = input_fingerprint(input_path)
        item = by_key[(str(input_path), fingerprint)]
        if item.status == "completed" and _write_outputs_exist(item):
            print(f"Skipping completed: {input_path.name}")
            continue
        print(f"\nTranscribing: {input_path}")
        item.status = "running"
        item.error = None
        _save_state(state, state_path)
        try:
            result, outputs = run_transcription_file(
                input_path,
                output_dir,
                config,
                progress=_print_progress,
            )
            item.outputs = {key: str(value) for key, value in outputs.items()}
            item.status = "completed"
            item.error = None
            print(
                f"Saved {input_path.name}: {result.duration:.1f}s, "
                f"{len(result.segments)} segments, {len(result.cues)} cues"
            )
        except KeyboardInterrupt:
            item.status = "interrupted"
            _save_state(state, state_path)
            print("\nInterrupted. Run the same command with --resume to continue.", file=sys.stderr)
            return 130
        except Exception as exc:
            failed = True
            item.status = "failed"
            item.error = f"{type(exc).__name__}: {exc}"
            print(f"\nFailed {input_path.name}: {item.error}", file=sys.stderr)
        finally:
            _save_state(state, state_path)

    print(f"\nOutput directory: {output_dir}")
    print(f"Batch state:      {state_path}")
    if failed:
        print("Some files failed. Re-run with --resume to retry them.", file=sys.stderr)
        return 1
    return 0


def command_models(args: argparse.Namespace) -> int:
    hardware = detect_hardware()
    if args.suggest:
        print(hardware.suggested_model)
        return 0
    print(
        f"Hardware: {hardware.processor}, {hardware.cpu_count} CPUs, {hardware.ram_gb:.1f} GB RAM"
    )
    print(f"Suggested model: {hardware.suggested_model}")
    print(f"Why: {hardware.suggestion_reason}\n")
    print(f"{'MODEL':<20}{'DOWNLOAD':<12}{'SPEED':<40}QUALITY")
    print("-" * 112)
    for model in model_options():
        print(f"{model['name']:<20}{model['download']:<12}{model['speed']:<40}{model['quality']}")
    return 0


def command_serve(args: argparse.Namespace) -> int:
    import uvicorn

    from .api import create_app

    app = create_app()
    if args.open:
        url = f"http://{args.host}:{args.port}"

        def open_later() -> None:
            time.sleep(1.0)
            webbrowser.open(url)

        threading.Thread(target=open_later, daemon=True).start()
    print(f"Persian Subtitles Creator {__version__}")
    print(f"Local UI: http://{args.host}:{args.port}")
    print("Press Ctrl+C to stop.")
    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level)
    return 0


def command_doctor(_args: argparse.Namespace) -> int:
    hardware = detect_hardware()
    paths = default_paths()
    print(f"Version: {__version__}")
    print(f"OS: {hardware.os} ({hardware.machine})")
    print(f"CPU: {hardware.processor}")
    print(f"Cores: {hardware.cpu_count}")
    print(f"RAM: {hardware.ram_gb:.1f} GB")
    print(f"FFmpeg: {hardware.ffmpeg_version or 'MISSING'}")
    print(f"Suggested model: {hardware.suggested_model}")
    print(f"Data directory: {paths.data_dir}")
    print(f"Model cache: {paths.models_dir}")
    print(f"Disk free: {shutil.disk_usage(paths.data_dir).free / (1024**3):.1f} GB")
    if not hardware.ffmpeg_available:
        print("\n" + install_instructions(), file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="psub",
        description="Offline Persian subtitles and transcripts with faster-whisper.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    transcribe = subparsers.add_parser("transcribe", help="Transcribe one or more media files")
    transcribe.add_argument("inputs", nargs="+", help="Media files or directories")
    transcribe.add_argument("-o", "--output", default="output", help="Output directory")
    transcribe.add_argument(
        "-m",
        "--model",
        default="auto",
        help="tiny, base, small, medium, large-v3-turbo, large-v3, or auto",
    )
    transcribe.add_argument("--model-dir", help="Local faster-whisper model folder")
    transcribe.add_argument("--language", default="fa", help="Whisper language code")
    transcribe.add_argument("--device", default="auto", choices=["auto", "cpu", "cuda"])
    transcribe.add_argument("--compute-type", default="auto", help="int8, float16, int8_float16...")
    transcribe.add_argument("--cpu-threads", type=int, default=0, help="0 uses CPU count minus one")
    transcribe.add_argument("--beam-size", type=int, default=5)
    transcribe.add_argument("--timing", default="segment", choices=["segment", "word"])
    transcribe.add_argument("--formats", type=_parse_formats, default=("srt", "vtt", "txt"))
    transcribe.add_argument("--max-chars", type=int, default=42)
    transcribe.add_argument("--max-lines", type=int, default=2)
    transcribe.add_argument("--max-duration", type=float, default=7.0)
    transcribe.add_argument("--min-duration", type=float, default=1.2)
    transcribe.add_argument(
        "--no-vad", action="store_true", help="Disable voice activity detection"
    )
    transcribe.add_argument("--resume", action="store_true", help="Resume incomplete batch items")
    transcribe.set_defaults(func=command_transcribe)

    models = subparsers.add_parser("models", help="Show model sizes and hardware suggestion")
    models.add_argument(
        "--suggest", action="store_true", help="Print only the suggested model name"
    )
    models.set_defaults(func=command_models)

    serve = subparsers.add_parser("serve", help="Start the local web editor")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--open", action="store_true", help="Open the browser after startup")
    serve.add_argument("--log-level", default="info")
    serve.set_defaults(func=command_serve)

    doctor = subparsers.add_parser("doctor", help="Check FFmpeg, hardware, and model cache")
    doctor.set_defaults(func=command_doctor)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    os.environ.setdefault("PYTHONUTF8", "1")
    return int(args.func(args))
