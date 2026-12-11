from __future__ import annotations

import os
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .config import default_paths
from .exporters import export_cues
from .ffmpeg import extract_audio, probe_duration, validate_input
from .models import Cue, Segment, TranscriptionConfig, TranscriptionResult, Word
from .postprocess import clean_text
from .subtitles import build_cues

ProgressCallback = Callable[[str, float, str], None]


def _noop_progress(_phase: str, _progress: float, _message: str) -> None:
    return None


def _detect_cuda() -> bool:
    try:
        import ctranslate2

        return ctranslate2.get_cuda_device_count() > 0
    except (ImportError, RuntimeError, OSError):
        return False


def _resolve_runtime(config: TranscriptionConfig) -> tuple[str, str, int]:
    requested_device = config.device.lower()
    if requested_device == "auto":
        device = "cuda" if _detect_cuda() else "cpu"
    else:
        device = requested_device
    if device not in ("cpu", "cuda", "auto"):
        raise ValueError("device must be 'auto', 'cpu', or 'cuda'")

    compute_type = config.compute_type.lower()
    if compute_type == "auto":
        compute_type = "float16" if device == "cuda" else "int8"
    if device == "cpu" and compute_type in ("float16", "int8_float16"):
        raise ValueError("float16 compute types are not supported on CPU")

    cpu_threads = config.cpu_threads
    if cpu_threads <= 0:
        cpu_threads = max(1, (os.cpu_count() or 2) - 1)
    return device, compute_type, cpu_threads


def _load_model(config: TranscriptionConfig, device: str, compute_type: str, cpu_threads: int):
    from faster_whisper import WhisperModel

    paths = default_paths()
    if config.model_dir:
        model_source: str | Path = Path(config.model_dir).expanduser().resolve()
        if not model_source.exists():
            raise FileNotFoundError(f"Local model folder does not exist: {model_source}")
    else:
        configured_path = Path(config.model).expanduser()
        model_source = configured_path if configured_path.exists() else config.model

    return WhisperModel(
        str(model_source),
        device=device,
        compute_type=compute_type,
        cpu_threads=cpu_threads,
        download_root=str(paths.models_dir),
    )


def _raw_words(raw_segment: Any) -> list[Word]:
    output: list[Word] = []
    for raw_word in getattr(raw_segment, "words", None) or []:
        word_text = clean_text(getattr(raw_word, "word", "") or "")
        if not word_text:
            continue
        output.append(
            Word(
                start=float(getattr(raw_word, "start", 0.0)),
                end=float(getattr(raw_word, "end", 0.0)),
                text=word_text,
                probability=getattr(raw_word, "probability", None),
            )
        )
    return output


def transcribe_audio(
    audio_path: Path,
    config: TranscriptionConfig,
    duration: float,
    progress: ProgressCallback = _noop_progress,
) -> tuple[list[Segment], list[Cue], dict[str, Any]]:
    config.validate()
    device, compute_type, cpu_threads = _resolve_runtime(config)
    progress("loading_model", 8.0, f"Loading model {config.model} ({device}, {compute_type})")
    model = _load_model(config, device, compute_type, cpu_threads)
    progress("transcribing", 12.0, "Transcribing with faster-whisper")

    raw_segments, info = model.transcribe(
        str(audio_path),
        language=config.language or None,
        beam_size=config.beam_size,
        vad_filter=config.vad_filter,
        word_timestamps=True,
        condition_on_previous_text=config.condition_on_previous_text,
        no_speech_threshold=0.6,
        compression_ratio_threshold=2.4,
        log_prob_threshold=-1.0,
    )

    segments: list[Segment] = []
    effective_duration = float(getattr(info, "duration", 0.0) or duration or 0.0)
    for index, raw_segment in enumerate(raw_segments):
        text = clean_text(getattr(raw_segment, "text", "") or "")
        if not text:
            continue
        start = float(getattr(raw_segment, "start", 0.0))
        end = float(getattr(raw_segment, "end", start + 0.1))
        segments.append(
            Segment(
                id=index + 1,
                start=start,
                end=max(start + 0.05, end),
                text=text,
                words=_raw_words(raw_segment),
                avg_logprob=getattr(raw_segment, "avg_logprob", None),
                no_speech_prob=getattr(raw_segment, "no_speech_prob", None),
            )
        )
        if effective_duration > 0:
            percentage = 12.0 + 78.0 * min(1.0, end / effective_duration)
            progress(
                "transcribing", percentage, f"Transcribed {end:.1f}s of {effective_duration:.1f}s"
            )

    progress("postprocessing", 92.0, "Normalizing Persian text and splitting subtitle lines")
    cues = build_cues(segments, config.subtitle_options, config.timing_mode)
    metadata = {
        "device": device,
        "compute_type": compute_type,
        "cpu_threads": cpu_threads,
        "vad_filter": config.vad_filter,
        "beam_size": config.beam_size,
        "detected_language": getattr(info, "language", config.language),
        "language_probability": getattr(info, "language_probability", None),
    }
    return segments, cues, metadata


def run_transcription_file(
    input_path: Path,
    output_dir: Path,
    config: TranscriptionConfig,
    progress: ProgressCallback = _noop_progress,
    work_dir: Path | None = None,
) -> tuple[TranscriptionResult, dict[str, Path]]:
    input_path = input_path.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    validate_input(input_path)
    output_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="psub-audio-", dir=work_dir) as temporary:
        audio_path = Path(temporary) / "audio.wav"
        progress("extracting", 2.0, "Probing media")
        duration = probe_duration(input_path)
        progress("extracting", 4.0, "Extracting 16 kHz mono audio with FFmpeg")
        extract_audio(input_path, audio_path)
        progress("extracting", 8.0, "Audio extraction complete")
        segments, cues, metadata = transcribe_audio(audio_path, config, duration, progress)

    result = TranscriptionResult(
        source=str(input_path),
        model=config.model,
        language=config.language,
        duration=duration,
        segments=segments,
        cues=cues,
        timing_mode=config.timing_mode,
        metadata=metadata,
    )
    progress("exporting", 96.0, "Writing subtitle files")
    from .exporters import safe_output_stem

    output_base = output_dir / safe_output_stem(input_path.name)
    written = export_cues(cues, output_base, config.formats, config.timing_mode)
    progress("complete", 100.0, "Finished")
    return result, written
