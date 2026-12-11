from __future__ import annotations

from persian_subtitles_creator.models import Cue, Segment, SubtitleOptions, Word
from persian_subtitles_creator.subtitles import (
    build_cues,
    format_timestamp_srt,
    format_timestamp_vtt,
    split_balanced_lines,
)


def test_srt_timestamp() -> None:
    assert format_timestamp_srt(3723.456) == "01:02:03,456"


def test_vtt_timestamp() -> None:
    assert format_timestamp_vtt(3723.456) == "01:02:03.456"


def test_split_balanced_lines_returns_two_balanced_lines() -> None:
    text = "این یک جمله طولانی برای آزمایش شکستن زیرنویس فارسی است"
    lines = split_balanced_lines(text, max_chars=30, max_lines=2)
    assert len(lines) == 2
    assert all(len(line) <= 30 for line in lines)
    assert " ".join(lines) == text


def test_split_does_not_leave_punctuation_at_line_start() -> None:
    lines = split_balanced_lines("یک بخش کوتاه، بخش دوم جمله", max_chars=18, max_lines=2)
    assert all(not line.startswith(("،", "؛", "؟", "!", ".")) for line in lines)


def test_segment_cue_respects_max_duration() -> None:
    segment = Segment(
        id=1,
        start=0,
        end=20,
        text=(
            "این جمله اول است. این جمله دوم است. این جمله سوم است. "
            "این جمله چهارم است. این جمله پنجم است."
        ),
    )
    cues = build_cues(
        [segment],
        SubtitleOptions(max_chars_per_line=42, max_lines=2, max_duration=7, min_duration=1),
        timing_mode="segment",
    )
    assert len(cues) >= 3
    assert all(cue.end - cue.start <= 7.01 for cue in cues)
    assert all(cue.end > cue.start for cue in cues)


def test_word_mode_uses_word_boundaries() -> None:
    words = [
        Word(0.0, 0.4, "این"),
        Word(0.4, 0.8, "یک"),
        Word(0.8, 1.2, "آزمایش"),
        Word(1.2, 1.6, "است"),
    ]
    segment = Segment(1, 0, 1.6, "این یک آزمایش است", words=words)
    cues = build_cues(
        [segment],
        SubtitleOptions(max_chars_per_line=20, max_lines=2, max_duration=4, min_duration=0.5),
        timing_mode="word",
    )
    assert len(cues) == 1
    assert cues[0].start == 0.0
    assert cues[0].end == 1.6
    assert len(cues[0].words) == 4


def test_overlapping_cues_are_clamped() -> None:
    segments = [
        Segment(1, 0, 5, "اول"),
        Segment(2, 4, 8, "دوم"),
    ]
    cues = build_cues(
        segments,
        SubtitleOptions(max_chars_per_line=42, max_lines=2, max_duration=8, min_duration=0.5),
    )
    assert cues[0].end <= cues[1].start


def test_min_duration_extension_stops_at_next_cue() -> None:
    cues = build_cues(
        [Segment(1, 0, 0.2, "اول"), Segment(2, 0.3, 2, "دوم")],
        SubtitleOptions(max_chars_per_line=42, max_lines=2, max_duration=7, min_duration=1.2),
    )
    assert cues[0].end <= cues[1].start
    assert isinstance(cues[0], Cue)
