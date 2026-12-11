from __future__ import annotations

import json
import platform
import shutil
import subprocess
from pathlib import Path

AUDIO_EXTENSIONS = {
    ".aac",
    ".flac",
    ".m4a",
    ".mp3",
    ".ogg",
    ".opus",
    ".wav",
    ".wma",
}
VIDEO_EXTENSIONS = {
    ".avi",
    ".m4v",
    ".mkv",
    ".mov",
    ".mp4",
    ".mpeg",
    ".mpg",
    ".webm",
    ".wmv",
}
SUPPORTED_EXTENSIONS = AUDIO_EXTENSIONS | VIDEO_EXTENSIONS


class FFmpegMissingError(RuntimeError):
    pass


class MediaError(RuntimeError):
    pass


def install_instructions() -> str:
    system = platform.system()
    if system == "Darwin":
        return (
            "FFmpeg is required. Install it with Homebrew:\n"
            "  brew install ffmpeg\n"
            "Then reopen the terminal and run `ffmpeg -version`."
        )
    if system == "Windows":
        return (
            "FFmpeg is required. Install it with winget:\n"
            "  winget install Gyan.FFmpeg\n"
            "Or download a build from https://ffmpeg.org/download.html, add its bin folder "
            "to PATH, and run `ffmpeg -version` in a new terminal."
        )
    return (
        "FFmpeg is required. Install it with your package manager, for example:\n"
        "  Debian/Ubuntu: sudo apt install ffmpeg\n"
        "  Fedora:        sudo dnf install ffmpeg\n"
        "  Arch:          sudo pacman -S ffmpeg\n"
        "Then run `ffmpeg -version`."
    )


def find_ffmpeg() -> str:
    executable = shutil.which("ffmpeg")
    if not executable:
        raise FFmpegMissingError(install_instructions())
    return executable


def find_ffprobe() -> str | None:
    return shutil.which("ffprobe")


def validate_input(path: Path) -> None:
    if not path.exists():
        raise MediaError(f"Input file does not exist: {path}")
    if not path.is_file():
        raise MediaError(f"Input is not a file: {path}")
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_EXTENSIONS))
        raise MediaError(f"Unsupported media extension '{path.suffix}'. Supported: {supported}")
    if path.stat().st_size == 0:
        raise MediaError(f"Input file is empty: {path}")


def probe_duration(path: Path) -> float:
    ffprobe = find_ffprobe()
    if ffprobe:
        process = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "json",
                str(path),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if process.returncode == 0:
            try:
                payload = json.loads(process.stdout)
                return max(0.0, float(payload["format"]["duration"]))
            except (KeyError, TypeError, ValueError, json.JSONDecodeError):
                pass

    ffmpeg = find_ffmpeg()
    process = subprocess.run(
        [ffmpeg, "-hide_banner", "-i", str(path)],
        check=False,
        capture_output=True,
        text=True,
    )
    for line in process.stderr.splitlines():
        if "Duration:" in line:
            timestamp = line.split("Duration:", 1)[1].split(",", 1)[0].strip()
            try:
                hours, minutes, seconds = timestamp.split(":")
                return int(hours) * 3600 + int(minutes) * 60 + float(seconds)
            except (TypeError, ValueError):
                break
    raise MediaError(f"Could not determine media duration: {path}")


def extract_audio(input_path: Path, output_path: Path, sample_rate: int = 16000) -> None:
    ffmpeg = find_ffmpeg()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    process = subprocess.run(
        [
            ffmpeg,
            "-hide_banner",
            "-loglevel",
            "error",
            "-nostdin",
            "-y",
            "-i",
            str(input_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            str(sample_rate),
            "-c:a",
            "pcm_s16le",
            str(output_path),
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if process.returncode != 0 or not output_path.exists():
        detail = process.stderr.strip() or "FFmpeg could not extract audio."
        raise MediaError(detail)


def ffmpeg_status() -> tuple[bool, str | None]:
    executable = shutil.which("ffmpeg")
    if not executable:
        return False, None
    try:
        output = subprocess.check_output(
            [executable, "-version"],
            text=True,
            stderr=subprocess.STDOUT,
            timeout=3,
        )
        return True, output.splitlines()[0] if output else None
    except (OSError, subprocess.SubprocessError):
        return False, None
