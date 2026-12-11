# Persian transcription benchmark

This benchmark measures word error rate (WER) and CPU speed for the
`faster-whisper` model sizes used by Persian Subtitles Creator. It is a small,
reproducible sanity check for this project, not a general Persian ASR
leaderboard.

## Dataset and license

- Dataset mirror:
  [`aliyzd95/common_voice_26_0_fa`](https://huggingface.co/datasets/aliyzd95/common_voice_26_0_fa)
- Pinned revision: `842a58201a36b4618d9e1ed42f2ed88af59e57f3`
- Upstream source: [Mozilla Common Voice 26.0](https://commonvoice.mozilla.org/)
- Split: `test`, rows `0`–`19` (`--offset 0 --samples 20`)
- Total audio in this slice: 86.9 seconds
- License: **CC0-1.0**

The license was checked against Mozilla's
[open-data registry](https://github.com/common-voice/common-voice/blob/main/docs/open-data-registry.yaml),
which lists Common Voice datasets as `CC-0`. The Hugging Face repository is a
community-prepared mirrored subset of validated Common Voice 26.0 Persian
clips, not an official Mozilla release. Pin the mirror revision above so that
reruns use the same rows. If the mirror disappears, export the same test split
from the official Common Voice 26.0 Persian release.

Only short, individually validated clips are used. The 20-clip slice is small
and noisy, so absolute WER is high and a single clip can move the corpus score.
Use it to compare runtimes on the same data, not to predict production
accuracy.

## Normalization and scoring

Both references and predictions are normalized before scoring:

1. Run the project's Persian post-processor (`clean_text`).
2. Apply Unicode NFC and case folding.
3. Remove ZWNJ and punctuation.
4. Split on whitespace.

WER is corpus-level Levenshtein edit distance divided by the total number of
normalized reference words. The implementation is in
[`benchmark_persian.py`](benchmark_persian.py).

## Reproduce

Install the project with development dependencies, then run:

```bash
.venv/bin/python benchmarks/benchmark_persian.py \
  --models tiny base small \
  --dataset aliyzd95/common_voice_26_0_fa \
  --revision 842a58201a36b4618d9e1ed42f2ed88af59e57f3 \
  --split test \
  --offset 0 \
  --samples 20 \
  --threads 3 \
  --beam-size 5
```

The first run downloads the dataset rows and Whisper weights into
`benchmarks/.cache/`, which is ignored by Git. The script writes
`results.json` and `results.md` next to itself.

## Measured results

Hardware and settings for the committed results:

| | |
| --- | --- |
| Machine | Intel Core i5-5257U @ 2.70 GHz (2 cores / 4 threads) |
| RAM | 8 GB |
| OS | macOS 14.7.7 (Darwin 23.6.0, x86_64) |
| Python | 3.11.18 |
| faster-whisper | 1.2.1 |
| CTranslate2 | 4.9.2 |
| Compute | CPU, INT8, 3 threads, beam size 5, VAD on |
| Date | 2026-12-11 |

| Model | WER | Audio | Inference | RTF | Model load (incl. first download) |
| --- | ---: | ---: | ---: | ---: | ---: |
| `tiny` | 112.50% | 86.9s | 162.0s | 1.86× | 3.8s |
| `base` | 97.92% | 86.9s | 90.6s | 1.04× | 140.0s |
| `small` | 68.06% | 86.9s | 226.1s | 2.60× | 423.1s |

`medium`, `large-v3-turbo`, and `large-v3` were not benchmarked on this older
dual-core machine because a single run would take hours. They are available in
the app, but this repository makes no measured Persian accuracy claim for
them. See [`results.json`](results.json) for every reference, prediction, and
per-clip score.

## Notes

- Results are not comparable across CPUs, quantization settings, or thread
  counts.
- CPU-only speed is highly variable. Older laptops can be slower than real
  time even with `small`.
- Re-run the benchmark on your own machine before choosing a default model for
  a large batch.
