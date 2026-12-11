from __future__ import annotations

import pytest

from persian_subtitles_creator.hardware import suggest_model


@pytest.mark.parametrize(
    ("cpu_count", "ram_gb", "expected"),
    [
        (8, 3.5, "tiny"),
        (8, 5.0, "base"),
        (2, 16.0, "base"),
        (4, 8.0, "small"),
        (12, 24.0, "medium"),
        (12, 8.0, "small"),
    ],
)
def test_suggest_model_is_conservative(
    cpu_count: int,
    ram_gb: float,
    expected: str,
) -> None:
    assert suggest_model(cpu_count, ram_gb)[0] == expected
