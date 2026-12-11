from __future__ import annotations

import ctypes
import os
import platform
import shutil
import subprocess
from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class ModelOption:
    name: str
    label: str
    approximate_download: str
    speed: str
    quality: str
    recommended_ram_gb: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "label": self.label,
            "download": self.approximate_download,
            "speed": self.speed,
            "quality": self.quality,
            "recommended_ram_gb": self.recommended_ram_gb,
        }


MODEL_OPTIONS: tuple[ModelOption, ...] = (
    ModelOption(
        name="tiny",
        label="Tiny",
        approximate_download="~75 MB",
        speed="Fastest",
        quality="Lowest; suitable for slow hardware and rough drafts",
        recommended_ram_gb=2.0,
    ),
    ModelOption(
        name="base",
        label="Base",
        approximate_download="~145 MB",
        speed="Very fast",
        quality="Draft quality; useful on low-memory machines",
        recommended_ram_gb=3.0,
    ),
    ModelOption(
        name="small",
        label="Small",
        approximate_download="~480 MB",
        speed="Moderate on CPU",
        quality="Balanced CPU default for Persian",
        recommended_ram_gb=5.0,
    ),
    ModelOption(
        name="medium",
        label="Medium",
        approximate_download="~1.5 GB",
        speed="Slow on CPU",
        quality="Better Persian accuracy; use when time allows",
        recommended_ram_gb=8.0,
    ),
    ModelOption(
        name="large-v3-turbo",
        label="Large v3 Turbo",
        approximate_download="~1.6 GB",
        speed="Very slow on older CPUs",
        quality="High quality with a smaller decoder than large-v3",
        recommended_ram_gb=10.0,
    ),
    ModelOption(
        name="large-v3",
        label="Large v3",
        approximate_download="~2.9 GB",
        speed="Impractical on many CPU-only systems",
        quality="Highest expected accuracy in the Whisper family",
        recommended_ram_gb=12.0,
    ),
)

MODEL_NAMES = {option.name for option in MODEL_OPTIONS}


@dataclass(slots=True)
class HardwareInfo:
    os: str
    machine: str
    processor: str
    cpu_count: int
    ram_gb: float
    ffmpeg_available: bool
    ffmpeg_version: str | None
    suggested_model: str
    suggestion_reason: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "os": self.os,
            "machine": self.machine,
            "processor": self.processor,
            "cpu_count": self.cpu_count,
            "ram_gb": round(self.ram_gb, 1),
            "ffmpeg_available": self.ffmpeg_available,
            "ffmpeg_version": self.ffmpeg_version,
            "suggested_model": self.suggested_model,
            "suggestion_reason": self.suggestion_reason,
        }


def _macos_memory_gb() -> float:
    try:
        value = subprocess.check_output(
            ["sysctl", "-n", "hw.memsize"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2,
        ).strip()
        return int(value) / (1024**3)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0.0


def _linux_memory_gb() -> float:
    try:
        with open("/proc/meminfo", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) / (1024**2)
    except (OSError, ValueError):
        pass
    return 0.0


def _windows_memory_gb() -> float:
    class MemoryStatus(ctypes.Structure):
        _fields_ = [
            ("dwLength", ctypes.c_ulong),
            ("dwMemoryLoad", ctypes.c_ulong),
            ("ullTotalPhys", ctypes.c_ulonglong),
            ("ullAvailPhys", ctypes.c_ulonglong),
            ("ullTotalPageFile", ctypes.c_ulonglong),
            ("ullAvailPageFile", ctypes.c_ulonglong),
            ("ullTotalVirtual", ctypes.c_ulonglong),
            ("ullAvailVirtual", ctypes.c_ulonglong),
            ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
        ]

    try:
        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))  # type: ignore[attr-defined]
        return status.ullTotalPhys / (1024**3)
    except (AttributeError, OSError):
        return 0.0


def total_memory_gb() -> float:
    system = platform.system()
    if system == "Darwin":
        return _macos_memory_gb()
    if system == "Linux":
        return _linux_memory_gb()
    if system == "Windows":
        return _windows_memory_gb()
    return 0.0


def _processor_name() -> str:
    system = platform.system()
    if system == "Darwin":
        try:
            return subprocess.check_output(
                ["sysctl", "-n", "machdep.cpu.brand_string"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=2,
            ).strip()
        except (OSError, subprocess.SubprocessError):
            pass
    if system == "Linux":
        try:
            with open("/proc/cpuinfo", encoding="utf-8") as handle:
                for line in handle:
                    if line.lower().startswith("model name"):
                        return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return platform.processor() or platform.machine() or "Unknown processor"


def _ffmpeg_info() -> tuple[bool, str | None]:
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


def suggest_model(cpu_count: int, ram_gb: float) -> tuple[str, str]:
    if ram_gb and ram_gb < 4.0:
        return "tiny", "Low memory detected. Tiny minimizes RAM use."
    if ram_gb and ram_gb < 6.0:
        return "base", "Limited memory detected. Base is a safer CPU default."
    if cpu_count <= 2:
        return "base", "Only two CPU cores detected. Base is a safer CPU default."
    if cpu_count <= 4 or (ram_gb and ram_gb < 12.0):
        return "small", "Four or fewer cores or under 12 GB RAM. Small balances time and quality."
    if cpu_count >= 12 and ram_gb >= 24.0:
        return "medium", "Many CPU cores and ample RAM. Medium is a reasonable quality upgrade."
    return "small", "Small is the conservative default for CPU-only transcription."


def detect_hardware() -> HardwareInfo:
    cpu_count = os.cpu_count() or 1
    ram_gb = total_memory_gb()
    ffmpeg_available, ffmpeg_version = _ffmpeg_info()
    suggested, reason = suggest_model(cpu_count, ram_gb)
    return HardwareInfo(
        os=f"{platform.system()} {platform.release()}",
        machine=platform.machine() or "Unknown",
        processor=_processor_name(),
        cpu_count=cpu_count,
        ram_gb=ram_gb,
        ffmpeg_available=ffmpeg_available,
        ffmpeg_version=ffmpeg_version,
        suggested_model=suggested,
        suggestion_reason=reason,
    )


def model_options() -> list[dict[str, Any]]:
    return [option.to_dict() for option in MODEL_OPTIONS]
