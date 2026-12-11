from __future__ import annotations

import argparse
import json
import platform
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from persian_subtitles_creator.config import default_paths
from persian_subtitles_creator.hardware import detect_hardware
from persian_subtitles_creator.postprocess import ZWNJ, clean_text

DEFAULT_DATASET = "aliyzd95/common_voice_26_0_fa"
DEFAULT_REVISION = "842a58201a36b4618d9e1ed42f2ed88af59e57f3"
DEFAULT_MODELS = ("tiny", "base", "small")
ROWS_ENDPOINT = "https://datasets-server.huggingface.co/rows"


def _request_json(url: str) -> dict[str, Any]:
    request = urllib.request.Request(url, headers={"User-Agent": "persian-subtitles-benchmark/0.1"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def fetch_rows(
    dataset: str,
    revision: str,
    split: str,
    offset: int,
    limit: int,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    while len(rows) < limit:
        query = urllib.parse.urlencode(
            {
                "dataset": dataset,
                "config": "default",
                "split": split,
                "offset": offset + len(rows),
                "length": min(100, limit - len(rows)),
                "revision": revision,
            }
        )
        payload = _request_json(f"{ROWS_ENDPOINT}?{query}")
        page = payload.get("rows", [])
        if not page:
            break
        rows.extend(item["row"] for item in page)
    if len(rows) < limit:
        raise RuntimeError(f"Requested {limit} rows but the dataset returned {len(rows)}")
    return rows


def download_audio(row: dict[str, Any], target: Path) -> Path:
    if target.exists() and target.stat().st_size > 0:
        return target
    audio = row.get("audio") or []
    if not audio or not audio[0].get("src"):
        raise RuntimeError(f"No audio URL for {row.get('path')}")
    request = urllib.request.Request(
        audio[0]["src"],
        headers={"User-Agent": "persian-subtitles-benchmark/0.1"},
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".part")
    with urllib.request.urlopen(request, timeout=120) as response, temporary.open("wb") as output:
        while chunk := response.read(1024 * 1024):
            output.write(chunk)
    temporary.replace(target)
    return target


def normalize_for_wer(text: str) -> list[str]:
    text = clean_text(text)
    text = unicodedata.normalize("NFC", text).casefold()
    text = text.replace(ZWNJ, "")
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    text = re.sub(r"_", " ", text)
    return text.split()


def edit_distance(reference: list[str], hypothesis: list[str]) -> int:
    if len(reference) < len(hypothesis):
        reference, hypothesis = hypothesis, reference
    previous = list(range(len(hypothesis) + 1))
    for ref_index, ref_word in enumerate(reference, start=1):
        current = [ref_index]
        for hyp_index, hyp_word in enumerate(hypothesis, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[hyp_index] + 1,
                    previous[hyp_index - 1] + (ref_word != hyp_word),
                )
            )
        previous = current
    return previous[-1]


def evaluate_model(
    model_name: str,
    samples: list[dict[str, Any]],
    cache_dir: Path,
    threads: int,
    beam_size: int,
) -> dict[str, Any]:
    from faster_whisper import WhisperModel

    started = time.perf_counter()
    model = WhisperModel(
        model_name,
        device="cpu",
        compute_type="int8",
        cpu_threads=threads,
        download_root=str(cache_dir / "models"),
    )
    load_seconds = time.perf_counter() - started

    rows: list[dict[str, Any]] = []
    audio_seconds = 0.0
    inference_seconds = 0.0
    total_distance = 0
    total_reference_tokens = 0
    for index, sample in enumerate(samples, start=1):
        started = time.perf_counter()
        segments, info = model.transcribe(
            str(sample["audio_path"]),
            language="fa",
            beam_size=beam_size,
            vad_filter=True,
            word_timestamps=False,
            condition_on_previous_text=False,
            no_speech_threshold=0.6,
            compression_ratio_threshold=2.4,
            log_prob_threshold=-1.0,
        )
        prediction = " ".join(segment.text.strip() for segment in segments).strip()
        elapsed = time.perf_counter() - started
        reference_tokens = normalize_for_wer(sample["sentence"])
        prediction_tokens = normalize_for_wer(prediction)
        distance = edit_distance(reference_tokens, prediction_tokens)
        duration = float(getattr(info, "duration", 0.0) or 0.0)
        audio_seconds += duration
        inference_seconds += elapsed
        total_distance += distance
        total_reference_tokens += len(reference_tokens)
        rows.append(
            {
                "path": sample["path"],
                "duration": round(duration, 3),
                "reference": sample["sentence"],
                "prediction": prediction,
                "word_errors": distance,
                "reference_words": len(reference_tokens),
                "wer": distance / max(1, len(reference_tokens)),
            }
        )
        print(
            f"  [{index:02d}/{len(samples):02d}] {duration:5.1f}s "
            f"WER {rows[-1]['wer']:.1%}  {sample['path']}",
            file=sys.stderr,
        )

    return {
        "model": model_name,
        "load_seconds": round(load_seconds, 3),
        "audio_seconds": round(audio_seconds, 3),
        "inference_seconds": round(inference_seconds, 3),
        "real_time_factor": inference_seconds / max(0.001, audio_seconds),
        "word_errors": total_distance,
        "reference_words": total_reference_tokens,
        "wer": total_distance / max(1, total_reference_tokens),
        "samples": rows,
    }


def markdown_report(result: dict[str, Any]) -> str:
    dataset = result["dataset"]
    hardware = result["hardware"]
    software = result["software"]
    lines = [
        "# Persian model benchmark results",
        "",
        "Only measured values are shown. WER is corpus-level edit distance divided by reference words.",
        "",
        f"- Dataset: `{dataset['name']}` at `{dataset['revision'][:12]}` "
        f"({dataset['split']}, first {dataset['samples']} rows, {dataset['license']})",
        f"- Hardware: {hardware['processor']}, {hardware['cpu_count']} logical CPUs, "
        f"{hardware['ram_gb']} GB RAM, {hardware['os']}",
        f"- Software: Python {software['python']}, CPU INT8, beam size "
        f"{result['settings']['beam_size']}, {result['settings']['cpu_threads']} threads",
        f"- Measured: {result['generated_at']}",
        "",
        "| Model | WER | Audio | Inference | RTF | Model load |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for model in result["models"]:
        lines.append(
            f"| `{model['model']}` | {model['wer']:.2%} | "
            f"{model['audio_seconds']:.1f}s | {model['inference_seconds']:.1f}s | "
            f"{model['real_time_factor']:.2f}× | {model['load_seconds']:.1f}s |"
        )
    lines.extend(
        [
            "",
            "See `results.json` for every reference, prediction, and per-clip score.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Measure Persian WER for faster-whisper models.")
    parser.add_argument("--models", nargs="+", default=list(DEFAULT_MODELS))
    parser.add_argument("--dataset", default=DEFAULT_DATASET)
    parser.add_argument("--revision", default=DEFAULT_REVISION)
    parser.add_argument("--split", default="test")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--samples", type=int, default=20)
    parser.add_argument("--threads", type=int, default=3)
    parser.add_argument("--beam-size", type=int, default=5)
    parser.add_argument("--cache-dir", type=Path, default=Path(__file__).parent / ".cache")
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "results.json")
    args = parser.parse_args()

    cache_dir = args.cache_dir.expanduser().resolve()
    cache_dir.mkdir(parents=True, exist_ok=True)
    print(f"Fetching {args.samples} rows from {args.dataset}@{args.revision[:12]}", file=sys.stderr)
    rows = fetch_rows(args.dataset, args.revision, args.split, args.offset, args.samples)
    samples: list[dict[str, Any]] = []
    for row in rows:
        audio_path = cache_dir / "audio" / f"{row['sentence_id']}.mp3"
        download_audio(row, audio_path)
        samples.append(
            {
                "path": row["path"],
                "sentence": row["sentence"],
                "sentence_id": row["sentence_id"],
                "audio_path": audio_path,
            }
        )

    hardware = detect_hardware()
    result: dict[str, Any] = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "dataset": {
            "name": args.dataset,
            "revision": args.revision,
            "split": args.split,
            "offset": args.offset,
            "samples": args.samples,
            "license": "CC0-1.0",
            "source": "Mozilla Common Voice 26.0, community-prepared validated subset",
        },
        "settings": {
            "language": "fa",
            "device": "cpu",
            "compute_type": "int8",
            "cpu_threads": args.threads,
            "beam_size": args.beam_size,
            "vad_filter": True,
            "normalization": "Post-processor + Unicode casefold; punctuation and ZWNJ removed",
        },
        "hardware": {
            "os": hardware.os,
            "machine": hardware.machine,
            "processor": hardware.processor,
            "cpu_count": hardware.cpu_count,
            "ram_gb": round(hardware.ram_gb, 1),
        },
        "software": {
            "python": platform.python_version(),
            "platform": platform.platform(),
        },
        "model_cache": str(default_paths().models_dir),
        "models": [],
    }
    for model_name in args.models:
        print(f"Benchmarking {model_name}", file=sys.stderr)
        result["models"].append(
            evaluate_model(model_name, samples, cache_dir, args.threads, args.beam_size)
        )

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    markdown_path = args.output.with_suffix(".md")
    markdown_path.write_text(markdown_report(result), encoding="utf-8")
    print(f"Wrote {args.output} and {markdown_path}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
