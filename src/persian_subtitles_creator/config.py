from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_cache_dir, user_data_dir

APP_NAME = "persian-subtitles-creator"


def _env_path(name: str, fallback: Path) -> Path:
    value = os.environ.get(name)
    return Path(value).expanduser().resolve() if value else fallback


@dataclass(frozen=True, slots=True)
class AppPaths:
    data_dir: Path
    models_dir: Path
    jobs_dir: Path
    uploads_dir: Path
    database_path: Path

    @classmethod
    def from_environment(cls) -> AppPaths:
        data_dir = _env_path(
            "PSC_DATA_DIR",
            Path(user_data_dir(APP_NAME, appauthor=False)),
        )
        cache_dir = _env_path(
            "PSC_CACHE_DIR",
            Path(user_cache_dir(APP_NAME, appauthor=False)),
        )
        models_dir = _env_path("PSC_MODEL_DIR", cache_dir / "models")
        jobs_dir = data_dir / "jobs"
        uploads_dir = data_dir / "uploads"
        return cls(
            data_dir=data_dir,
            models_dir=models_dir,
            jobs_dir=jobs_dir,
            uploads_dir=uploads_dir,
            database_path=data_dir / "jobs.sqlite3",
        )

    def ensure(self) -> None:
        for path in (self.data_dir, self.models_dir, self.jobs_dir, self.uploads_dir):
            path.mkdir(parents=True, exist_ok=True)


def default_paths() -> AppPaths:
    paths = AppPaths.from_environment()
    paths.ensure()
    return paths
