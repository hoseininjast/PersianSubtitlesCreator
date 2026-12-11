from __future__ import annotations

import math
import re
from dataclasses import replace

from .models import Cue, Segment, SubtitleOptions, TimingMode, Word

_BREAK_PUNCTUATION = set("،؛؟!.:…")


def format_timestamp_srt(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def format_timestamp_vtt(seconds: float) -> str:
    return format_timestamp_srt(seconds).replace(",", ".")


def _clean_split_text(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _best_split(text: str, limit: int) -> int | None:
    candidates: list[tuple[int, int]] = []
    for match in re.finditer(r"\s+", text):
        left = _clean_split_text(text[: match.start()])
        right = _clean_split_text(text[match.end() :])
        if not left or not right:
            continue
        if len(left) <= limit and len(right) <= limit:
            orphan_penalty = 20 if " " not in right else 0
            punctuation_bonus = -4 if left[-1:] in _BREAK_PUNCTUATION else 0
            candidates.append(
                (
                    max(len(left), len(right)) + orphan_penalty + punctuation_bonus,
                    match.start(),
                )
            )
    if candidates:
        return min(candidates)[1]
    return None


def _hard_split(text: str, limit: int) -> tuple[str, str]:
    text = _clean_split_text(text)
    split_at = min(limit, max(1, len(text) - 1))
    while split_at > 1 and text[split_at] == "\u200c":
        split_at -= 1
    return text[:split_at].rstrip(), text[split_at:].lstrip()


def _move_orphan_punctuation(left: str, right: str) -> tuple[str, str]:
    right = right.lstrip()
    while right and right[0] in _BREAK_PUNCTUATION:
        left = left.rstrip() + right[0]
        right = right[1:].lstrip()
    return left, right


def split_balanced_lines(text: str, max_chars: int, max_lines: int = 2) -> list[str]:
    if not 4 <= max_chars <= 100:
        raise ValueError("max_chars must be between 4 and 100")
    if max_lines not in (1, 2, 3):
        raise ValueError("max_lines must be 1, 2, or 3")
    text = _clean_split_text(text)
    if not text:
        return []
    if max_lines == 1:
        return [text]
    if len(text) <= max_chars:
        return [text]

    split_at = _best_split(text, max_chars)
    if split_at is None:
        left, right = _hard_split(text, max_chars)
    else:
        left = _clean_split_text(text[:split_at])
        right = _clean_split_text(text[split_at:])
    left, right = _move_orphan_punctuation(left, right)
    if not left:
        return [right]
    if not right:
        return [left]
    if max_lines == 2:
        return [left, right]

    third = None
    if len(right) > max_chars:
        split_again = _best_split(right, max_chars)
        if split_again is None:
            right, third = _hard_split(right, max_chars)
        else:
            third = _clean_split_text(right[split_again:])
            right = _clean_split_text(right[:split_again])
        right, third = _move_orphan_punctuation(right, third)
    return [line for line in (left, right, third) if line]


def chunk_text(text: str, max_chars: int) -> list[str]:
    text = _clean_split_text(text)
    if not text:
        return []
    chunks: list[str] = []
    remaining = text
    while len(remaining) > max_chars:
        split_at = _best_split(remaining, max_chars)
        if split_at is None:
            left, right = _hard_split(remaining, max_chars)
        else:
            left = _clean_split_text(remaining[:split_at])
            right = _clean_split_text(remaining[split_at:])
        if not left:
            break
        chunks.append(left)
        remaining = right
    if remaining:
        chunks.append(remaining)
    return chunks


def _segment_chunks_by_time(
    segment: Segment,
    max_chars: int,
    max_duration: float,
) -> list[tuple[float, float, str]]:
    text = _clean_split_text(segment.text)
    if not text:
        return []
    duration = max(0.05, segment.end - segment.start)
    char_chunks = chunk_text(text, max_chars)
    desired_parts = max(len(char_chunks), math.ceil(duration / max_duration))
    desired_parts = max(1, desired_parts)

    if desired_parts == 1:
        return [(segment.start, segment.end, text)]

    target_size = max(1, math.ceil(len(text) / desired_parts))
    chunks = chunk_text(text, min(max_chars, target_size))
    if len(chunks) < desired_parts:
        chunks = chunk_text(text, max(1, math.ceil(len(text) / desired_parts)))

    total_chars = sum(max(1, len(chunk)) for chunk in chunks)
    cursor = segment.start
    output: list[tuple[float, float, str]] = []
    for index, chunk in enumerate(chunks):
        if index == len(chunks) - 1:
            end = segment.end
        else:
            share = max(1, len(chunk)) / total_chars
            end = min(segment.end, cursor + duration * share)
        output.append((cursor, max(cursor + 0.05, end), chunk))
        cursor = end
    return output


def _should_flush_words(
    words: list[Word], next_word: Word | None, max_chars: int, max_duration: float
) -> bool:
    if not words or next_word is None:
        return False
    current_text = " ".join(word.text for word in words).strip()
    next_text = f"{current_text} {next_word.text}".strip()
    duration = next_word.end - words[0].start
    if len(next_text) > max_chars:
        return True
    if duration > max_duration:
        return True
    return bool(current_text and current_text[-1] in ".!؟" and len(current_text) >= max_chars * 0.5)


def _words_to_cues(
    segment: Segment,
    options: SubtitleOptions,
) -> list[Cue]:
    words = [word for word in segment.words if word.text.strip()]
    if not words:
        return []
    max_chars = options.max_chars_per_line * options.max_lines
    groups: list[list[Word]] = []
    group: list[Word] = []
    for index, word in enumerate(words):
        next_word = words[index + 1] if index + 1 < len(words) else None
        if group and _should_flush_words(group, word, max_chars, options.max_duration):
            groups.append(group)
            group = []
        group.append(word)
        if _should_flush_words(group, next_word, max_chars, options.max_duration):
            groups.append(group)
            group = []
    if group:
        groups.append(group)

    cues: list[Cue] = []
    for group_index, group in enumerate(groups):
        text = _clean_split_text(" ".join(word.text for word in group))
        if not text:
            continue
        lines = split_balanced_lines(text, options.max_chars_per_line, options.max_lines)
        start = group[0].start
        end = group[-1].end
        cues.append(
            Cue(
                id=group_index + 1,
                start=start,
                end=end,
                text="\n".join(lines),
                words=group,
            )
        )
    return cues


def build_cues(
    segments: list[Segment],
    options: SubtitleOptions | None = None,
    timing_mode: TimingMode = "segment",
) -> list[Cue]:
    options = options or SubtitleOptions()
    options.validate()
    cues: list[Cue] = []
    max_chars = options.max_chars_per_line * options.max_lines

    for segment in sorted(segments, key=lambda item: (item.start, item.end)):
        if segment.end <= segment.start or not segment.text.strip():
            continue
        if timing_mode == "word" and segment.words:
            segment_cues = _words_to_cues(segment, options)
            if segment_cues:
                cues.extend(segment_cues)
                continue

        for start, end, text in _segment_chunks_by_time(segment, max_chars, options.max_duration):
            lines = split_balanced_lines(text, options.max_chars_per_line, options.max_lines)
            if not lines:
                continue
            cues.append(
                Cue(
                    id=len(cues) + 1,
                    start=start,
                    end=end,
                    text="\n".join(lines),
                    words=[],
                )
            )

    cues = sorted(cues, key=lambda cue: (cue.start, cue.end))
    normalized: list[Cue] = []
    for index, cue in enumerate(cues):
        start = max(0.0, cue.start)
        end = max(start + 0.05, cue.end)
        next_start = cues[index + 1].start if index + 1 < len(cues) else None
        if next_start is not None and end > next_start:
            end = max(start + 0.05, next_start)
        if end - start < options.min_duration:
            desired_end = start + options.min_duration
            if next_start is None or desired_end <= next_start:
                end = desired_end
            elif next_start > start + 0.05:
                end = next_start
        normalized.append(replace(cue, id=index + 1, start=start, end=end))
    return normalized
