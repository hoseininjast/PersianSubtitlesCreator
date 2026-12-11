# Persian model benchmark results

Only measured values are shown. WER is corpus-level edit distance divided by reference words.

- Dataset: `aliyzd95/common_voice_26_0_fa` at `842a58201a36` (test, first 20 rows, CC0-1.0)
- Hardware: Intel(R) Core(TM) i5-5257U CPU @ 2.70GHz, 4 logical CPUs, 8.0 GB RAM, Darwin 23.6.0
- Software: Python 3.11.18, CPU INT8, beam size 5, 3 threads
- Measured: 2026-12-11T02:25:40Z

| Model | WER | Audio | Inference | RTF | Model load |
| --- | ---: | ---: | ---: | ---: | ---: |
| `tiny` | 112.50% | 86.9s | 162.0s | 1.86× | 3.8s |
| `base` | 97.92% | 86.9s | 90.6s | 1.04× | 140.0s |
| `small` | 68.06% | 86.9s | 226.1s | 2.60× | 423.1s |

See `results.json` for every reference, prediction, and per-clip score.
