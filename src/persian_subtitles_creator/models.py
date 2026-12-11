from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

TimingMode = Literal["segment", "word"]
OutputFormat = Literal["srt", "vtt", "txt"]


@dataclass(slots=True)
class Word:
    start: float
    end: float
    text: str
    probability: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "text": self.text,
            "probability": None if self.probability is None else round(self.probability, 4),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Word:
        return cls(
            start=float(value["start"]),
            end=float(value["end"]),
            text=str(value["text"]),
            probability=(None if value.get("probability") is None else float(value["probability"])),
        )


@dataclass(slots=True)
class Segment:
    id: int
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)
    avg_logprob: float | None = None
    no_speech_prob: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "text": self.text,
            "words": [word.to_dict() for word in self.words],
            "avg_logprob": self.avg_logprob,
            "no_speech_prob": self.no_speech_prob,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Segment:
        return cls(
            id=int(value.get("id", 0)),
            start=float(value["start"]),
            end=float(value["end"]),
            text=str(value["text"]),
            words=[Word.from_dict(word) for word in value.get("words", [])],
            avg_logprob=value.get("avg_logprob"),
            no_speech_prob=value.get("no_speech_prob"),
        )


@dataclass(slots=True)
class Cue:
    id: int
    start: float
    end: float
    text: str
    words: list[Word] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "start": round(self.start, 3),
            "end": round(self.end, 3),
            "text": self.text,
            "words": [word.to_dict() for word in self.words],
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Cue:
        return cls(
            id=int(value.get("id", 0)),
            start=float(value["start"]),
            end=float(value["end"]),
            text=str(value["text"]),
            words=[Word.from_dict(word) for word in value.get("words", [])],
        )


@dataclass(slots=True)
class SubtitleOptions:
    max_chars_per_line: int = 42
    max_lines: int = 2
    max_duration: float = 7.0
    min_duration: float = 1.2

    def validate(self) -> None:
        if not 12 <= self.max_chars_per_line <= 80:
            raise ValueError("max_chars_per_line must be between 12 and 80")
        if self.max_lines not in (1, 2, 3):
            raise ValueError("max_lines must be 1, 2, or 3")
        if not 2.0 <= self.max_duration <= 15.0:
            raise ValueError("max_duration must be between 2 and 15 seconds")
        if not 0.2 <= self.min_duration <= 5.0:
            raise ValueError("min_duration must be between 0.2 and 5 seconds")


@dataclass(slots=True)
class TranscriptionConfig:
    model: str = "small"
    language: str = "fa"
    device: str = "auto"
    compute_type: str = "auto"
    cpu_threads: int = 0
    beam_size: int = 5
    vad_filter: bool = True
    condition_on_previous_text: bool = False
    model_dir: str | None = None
    timing_mode: TimingMode = "segment"
    subtitle_options: SubtitleOptions = field(default_factory=SubtitleOptions)
    formats: tuple[OutputFormat, ...] = ("srt", "vtt", "txt")

    def validate(self) -> None:
        if not self.model.strip():
            raise ValueError("model is required")
        if self.timing_mode not in ("segment", "word"):
            raise ValueError("timing_mode must be 'segment' or 'word'")
        if self.beam_size < 1 or self.beam_size > 10:
            raise ValueError("beam_size must be between 1 and 10")
        if self.cpu_threads < 0:
            raise ValueError("cpu_threads cannot be negative")
        invalid = set(self.formats) - {"srt", "vtt", "txt"}
        if invalid:
            raise ValueError(f"unsupported formats: {', '.join(sorted(invalid))}")
        self.subtitle_options.validate()

    def to_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "language": self.language,
            "device": self.device,
            "compute_type": self.compute_type,
            "cpu_threads": self.cpu_threads,
            "beam_size": self.beam_size,
            "vad_filter": self.vad_filter,
            "condition_on_previous_text": self.condition_on_previous_text,
            "model_dir": self.model_dir,
            "timing_mode": self.timing_mode,
            "subtitle_options": {
                "max_chars_per_line": self.subtitle_options.max_chars_per_line,
                "max_lines": self.subtitle_options.max_lines,
                "max_duration": self.subtitle_options.max_duration,
                "min_duration": self.subtitle_options.min_duration,
            },
            "formats": list(self.formats),
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> TranscriptionConfig:
        options = value.get("subtitle_options", {})
        config = cls(
            model=str(value.get("model", "small")),
            language=str(value.get("language", "fa")),
            device=str(value.get("device", "auto")),
            compute_type=str(value.get("compute_type", "auto")),
            cpu_threads=int(value.get("cpu_threads", 0)),
            beam_size=int(value.get("beam_size", 5)),
            vad_filter=bool(value.get("vad_filter", True)),
            condition_on_previous_text=bool(value.get("condition_on_previous_text", False)),
            model_dir=value.get("model_dir"),
            timing_mode=value.get("timing_mode", "segment"),
            subtitle_options=SubtitleOptions(
                max_chars_per_line=int(options.get("max_chars_per_line", 42)),
                max_lines=int(options.get("max_lines", 2)),
                max_duration=float(options.get("max_duration", 7.0)),
                min_duration=float(options.get("min_duration", 1.2)),
            ),
            formats=tuple(value.get("formats", ("srt", "vtt", "txt"))),
        )
        config.validate()
        return config


@dataclass(slots=True)
class TranscriptionResult:
    source: str
    model: str
    language: str
    duration: float
    segments: list[Segment]
    cues: list[Cue]
    timing_mode: TimingMode
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "model": self.model,
            "language": self.language,
            "duration": round(self.duration, 3),
            "segments": [segment.to_dict() for segment in self.segments],
            "cues": [cue.to_dict() for cue in self.cues],
            "timing_mode": self.timing_mode,
            "created_at": self.created_at,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> TranscriptionResult:
        return cls(
            source=str(value["source"]),
            model=str(value.get("model", "")),
            language=str(value.get("language", "fa")),
            duration=float(value.get("duration", 0.0)),
            segments=[Segment.from_dict(segment) for segment in value.get("segments", [])],
            cues=[Cue.from_dict(cue) for cue in value.get("cues", [])],
            timing_mode=value.get("timing_mode", "segment"),
            created_at=str(value.get("created_at", "")) or datetime.now(timezone.utc).isoformat(),
            metadata=dict(value.get("metadata", {})),
        )


@dataclass(slots=True)
class BatchItemState:
    input_path: str
    fingerprint: str
    status: str = "pending"
    outputs: dict[str, str] = field(default_factory=dict)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "input_path": self.input_path,
            "fingerprint": self.fingerprint,
            "status": self.status,
            "outputs": self.outputs,
            "error": self.error,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> BatchItemState:
        return cls(
            input_path=str(value["input_path"]),
            fingerprint=str(value["fingerprint"]),
            status=str(value.get("status", "pending")),
            outputs={str(k): str(v) for k, v in value.get("outputs", {}).items()},
            error=value.get("error"),
        )


@dataclass(slots=True)
class BatchState:
    version: int
    config: dict[str, Any]
    items: list[BatchItemState]
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    updated_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "config": self.config,
            "items": [item.to_dict() for item in self.items],
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> BatchState:
        return cls(
            version=int(value.get("version", 1)),
            config=dict(value.get("config", {})),
            items=[BatchItemState.from_dict(item) for item in value.get("items", [])],
            created_at=str(value.get("created_at", "")),
            updated_at=str(value.get("updated_at", "")),
        )


def input_fingerprint(path: Path) -> str:
    stat = path.stat()
    return f"{stat.st_size}:{stat.st_mtime_ns}"
