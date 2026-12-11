from __future__ import annotations

import math
import struct
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from persian_subtitles_creator import engine
from persian_subtitles_creator.models import TranscriptionConfig


class FakeRawWord(SimpleNamespace):
    pass


class FakeRawSegment(SimpleNamespace):
    pass


class FakeModel:
    def transcribe(self, *_args, **_kwargs):
        segments = [
            FakeRawSegment(
                start=0.0,
                end=1.4,
                text="سلام, اين يك آزمايش است",
                words=[
                    FakeRawWord(word="سلام,", start=0.0, end=0.4, probability=0.9),
                    FakeRawWord(word="اين", start=0.4, end=0.7, probability=0.9),
                    FakeRawWord(word="يك", start=0.7, end=0.9, probability=0.9),
                    FakeRawWord(word="آزمايش", start=0.9, end=1.2, probability=0.9),
                    FakeRawWord(word="است", start=1.2, end=1.4, probability=0.9),
                ],
                avg_logprob=-0.1,
                no_speech_prob=0.01,
            )
        ]
        info = SimpleNamespace(duration=1.4, language="fa", language_probability=0.99)
        return iter(segments), info


def write_tone(path: Path, seconds: float = 1.4) -> None:
    sample_rate = 16000
    frame_count = int(sample_rate * seconds)
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(sample_rate)
        frames = bytearray()
        for index in range(frame_count):
            value = int(5000 * math.sin(2 * math.pi * 440 * index / sample_rate))
            frames.extend(struct.pack("<h", value))
        handle.writeframes(bytes(frames))


@pytest.mark.integration
def test_short_audio_to_srt_vtt_txt(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    audio = tmp_path / "short sample.wav"
    write_tone(audio)
    output = tmp_path / "output"
    monkeypatch.setattr(engine, "_load_model", lambda *args, **kwargs: FakeModel())
    progress_events: list[tuple[str, float]] = []

    result, written = engine.run_transcription_file(
        audio,
        output,
        TranscriptionConfig(
            model="tiny",
            device="cpu",
            compute_type="int8",
            cpu_threads=1,
            beam_size=1,
            timing_mode="word",
        ),
        progress=lambda phase, progress, _message: progress_events.append((phase, progress)),
    )

    assert result.duration > 1
    assert result.cues
    assert "سلام" in result.cues[0].text
    assert "اين" not in result.cues[0].text
    assert set(written) == {"srt", "vtt", "txt"}
    assert all(path.exists() for path in written.values())
    assert written["vtt"].read_text(encoding="utf-8").startswith("WEBVTT")
    assert any(progress == 100.0 for _phase, progress in progress_events)
