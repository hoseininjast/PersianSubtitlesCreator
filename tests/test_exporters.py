from __future__ import annotations

from pathlib import Path

from persian_subtitles_creator.exporters import export_cues, render_srt, render_txt, render_vtt
from persian_subtitles_creator.models import Cue, Word


def sample_cues() -> list[Cue]:
    return [
        Cue(
            id=1,
            start=1.0,
            end=3.5,
            text="سلام دنیا\nاین یک آزمایش است",
            words=[
                Word(1.0, 1.4, "سلام"),
                Word(1.4, 1.8, "دنیا"),
                Word(2.0, 2.4, "این"),
                Word(2.4, 2.8, "یک"),
                Word(2.8, 3.5, "آزمایش"),
            ],
        ),
        Cue(2, 4.0, 5.0, "پایان"),
    ]


def test_render_srt() -> None:
    output = render_srt(sample_cues())
    assert "00:00:01,000 --> 00:00:03,500" in output
    assert "سلام دنیا\nاین یک آزمایش است" in output


def test_render_vtt_with_word_timestamps() -> None:
    output = render_vtt(sample_cues(), word_timestamps=True)
    assert output.startswith("WEBVTT")
    assert "<00:00:01.000>سلام" in output
    assert "<00:00:02.800>آزمایش" in output


def test_render_txt_removes_cue_line_breaks() -> None:
    assert render_txt(sample_cues()) == "سلام دنیا این یک آزمایش است پایان\n"


def test_export_all_formats(tmp_path: Path) -> None:
    written = export_cues(sample_cues(), tmp_path / "sample", ("srt", "vtt", "txt"), "word")
    assert set(written) == {"srt", "vtt", "txt"}
    assert all(path.exists() and path.read_text(encoding="utf-8") for path in written.values())
