from __future__ import annotations

from pathlib import Path

import pytest

from persian_subtitles_creator import ffmpeg


@pytest.mark.parametrize(
    ("system", "expected"),
    [
        ("Darwin", "brew install ffmpeg"),
        ("Linux", "sudo apt install ffmpeg"),
        ("Windows", "winget install Gyan.FFmpeg"),
    ],
)
def test_platform_install_instructions(
    monkeypatch: pytest.MonkeyPatch,
    system: str,
    expected: str,
) -> None:
    monkeypatch.setattr(ffmpeg.platform, "system", lambda: system)
    assert expected in ffmpeg.install_instructions()


def test_missing_ffmpeg_raises_actionable_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ffmpeg.shutil, "which", lambda _name: None)
    with pytest.raises(ffmpeg.FFmpegMissingError, match="FFmpeg is required"):
        ffmpeg.find_ffmpeg()


def test_validate_input_rejects_unsupported_empty(tmp_path: Path) -> None:
    unsupported = tmp_path / "notes.txt"
    unsupported.write_text("not media", encoding="utf-8")
    with pytest.raises(ffmpeg.MediaError, match="Unsupported media extension"):
        ffmpeg.validate_input(unsupported)

    empty = tmp_path / "empty.wav"
    empty.touch()
    with pytest.raises(ffmpeg.MediaError, match="empty"):
        ffmpeg.validate_input(empty)
