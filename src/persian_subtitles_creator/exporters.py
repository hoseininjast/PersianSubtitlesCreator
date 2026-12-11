from __future__ import annotations

import html
from collections.abc import Iterable
from pathlib import Path

from .models import Cue, OutputFormat, TimingMode
from .subtitles import format_timestamp_srt, format_timestamp_vtt


def _stripped_cue_text(cue: Cue) -> str:
    return " ".join(line.strip() for line in cue.text.splitlines() if line.strip())


def render_srt(cues: Iterable[Cue]) -> str:
    blocks: list[str] = []
    for index, cue in enumerate(cues, start=1):
        blocks.append(
            f"{index}\n"
            f"{format_timestamp_srt(cue.start)} --> {format_timestamp_srt(cue.end)}\n"
            f"{cue.text.strip()}"
        )
    return "\n\n".join(blocks) + ("\n" if blocks else "")


def render_vtt(cues: Iterable[Cue], word_timestamps: bool = False) -> str:
    blocks: list[str] = ["WEBVTT", ""]
    for index, cue in enumerate(cues, start=1):
        header = f"{index}\n{format_timestamp_vtt(cue.start)} --> {format_timestamp_vtt(cue.end)}"
        if word_timestamps and cue.words:
            words: list[str] = []
            for word in cue.words:
                word_text = html.escape(word.text.strip())
                if not word_text:
                    continue
                words.append(f"<{format_timestamp_vtt(word.start)}>{word_text}")
            text = " ".join(words) or html.escape(cue.text.strip())
        else:
            text = html.escape(cue.text.strip())
        blocks.append(f"{header}\n{text}")
    return "\n\n".join(blocks) + "\n"


def render_txt(cues: Iterable[Cue]) -> str:
    paragraphs = [_stripped_cue_text(cue) for cue in cues if _stripped_cue_text(cue)]
    return " ".join(paragraphs).strip() + ("\n" if paragraphs else "")


def export_cues(
    cues: list[Cue],
    output_base: Path,
    formats: Iterable[OutputFormat],
    timing_mode: TimingMode = "segment",
) -> dict[str, Path]:
    output_base.parent.mkdir(parents=True, exist_ok=True)
    written: dict[str, Path] = {}
    for output_format in formats:
        path = output_base.with_suffix(f".{output_format}")
        if output_format == "srt":
            content = render_srt(cues)
        elif output_format == "vtt":
            content = render_vtt(cues, word_timestamps=timing_mode == "word")
        elif output_format == "txt":
            content = render_txt(cues)
        else:
            raise ValueError(f"Unsupported output format: {output_format}")
        path.write_text(content, encoding="utf-8")
        written[output_format] = path
    return written


def safe_output_stem(name: str) -> str:
    stem = Path(name).stem.strip() or "transcript"
    safe = "".join(char if char.isalnum() or char in "-_. " else "_" for char in stem)
    return safe.strip(" ._") or "transcript"
