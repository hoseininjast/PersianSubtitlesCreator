<p align="center">
  <img src="assets/brand/readme-hero.svg" alt="Persian Subtitles Creator — clean Persian subtitles, completely offline" width="100%">
</p>

<p align="center">
  <a href="https://github.com/hoseinfordev/PersianSubtitlesCreator/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/hoseinfordev/PersianSubtitlesCreator/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-38D6C4?style=flat-square"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-local%20API-009688?style=flat-square&logo=fastapi&logoColor=white">
  <img alt="Vue 3" src="https://img.shields.io/badge/Vue%203-TypeScript-42B883?style=flat-square&logo=vue.js&logoColor=white">
  <img alt="Docker" src="https://img.shields.io/badge/Docker-ready-2496ED?style=flat-square&logo=docker&logoColor=white">
  <img alt="100% offline" src="https://img.shields.io/badge/100%25-offline-F5B544?style=flat-square">
  <img alt="No telemetry" src="https://img.shields.io/badge/telemetry-none-8D8AFF?style=flat-square">
</p>

<p align="center">
  <strong>Turn video and audio into clean Persian subtitles and transcripts — on your machine.</strong><br>
  <a href="README.fa.md">فارسی</a> · <a href="docs/DESIGN.md">Design note</a> · <a href="benchmarks/README.md">Benchmark</a> · <a href="assets/brand/BRAND.md">Brand kit</a>
</p>

<p align="center">
  <img src="docs/media/app-workspace.png" alt="Persian Subtitles Creator local workspace with file queue, model picker, and privacy panel" width="100%">
</p>

## Why this project

Most transcription tools make privacy a setting. Here it is the architecture:
your media, model, subtitles, timings, and edits stay local. The only network
request is an explicit one-time model download — and even that can be replaced
with a manually supplied model folder.

```
video / audio  →  FFmpeg  →  faster-whisper  →  Persian cleanup  →  SRT / VTT / TXT
                                             ↘  editable cues
```

- **Runs on CPU-only machines.** `faster-whisper` with CTranslate2 INT8 is the
  default path; CUDA is used automatically when available.
- **Persian-first post-processing.** Character normalization, punctuation,
  digits, conservative ZWNJ repair, hallucination-loop cleanup, and RTL-safe
  subtitle line splitting live in a standalone, unit-tested module.
- **Everything is local.** The web UI talks to a loopback FastAPI service. No
  uploads, accounts, analytics, or hidden cloud fallback.
- **Built for real files.** Batch queues, progress, cancel, file-level resume,
  a cue editor, and regenerated exports are all part of v1.

## Features

| | Feature |
| --- | --- |
| 🎬 | Video and audio input with FFmpeg checks and platform-specific install guidance |
| 🧠 | Model picker (`tiny` → `large-v3`) with hardware-based suggestion and honest speed/quality warnings |
| 💻 | CPU-only transcription through `faster-whisper` INT8; CUDA when available |
| 🇮🇷 | Normalize `ي`/`ك`, Persian digits, punctuation, conservative half-space (ZWNJ) repair, repetition/hallucination cleanup |
| ⏱ | Segment timing for SRT, or word-level timing with timestamped WebVTT cues |
| 📄 | `.srt`, `.vtt`, and plain-text `.txt` export |
| ✂️ | Local editor for fixing cue text and start/end times before export |
| ⏯ | Progress events, cancellation, and file-level resumable batches |
| 📚 | SQLite job history and generated-output downloads |
| 🔒 | No uploads, telemetry, or hidden cloud fallback |
| 📦 | pip/pipx and Docker distributions; the Vue UI ships inside the Python package |

## Requirements

- **Python 3.10+** (3.10, 3.11, and 3.12 are tested in CI).
- **FFmpeg** on `PATH`. `ffprobe` is recommended and ships with most FFmpeg
  builds.
- **RAM:** 4 GB is enough for `tiny`/`base`; 8 GB is a practical floor for
  `small`; larger models need more.
- **Disk:** 1–5 GB for the app, models, and working audio. Models are cached
  after the first download.

### Install FFmpeg

| Platform | Command |
| --- | --- |
| macOS | `brew install ffmpeg` |
| Debian / Ubuntu | `sudo apt install ffmpeg` |
| Fedora | `sudo dnf install ffmpeg` |
| Arch | `sudo pacman -S ffmpeg` |
| Windows | `winget install Gyan.FFmpeg` (then open a new terminal) |

Windows users can also download a build from
[ffmpeg.org](https://ffmpeg.org/download.html), add its `bin` folder to `PATH`,
and reopen the terminal.

## Install and run

The package is not published to PyPI yet. Install it from a checkout:

```bash
git clone https://github.com/hoseinfordev/PersianSubtitlesCreator.git
cd PersianSubtitlesCreator
pipx install .
psub doctor          # checks FFmpeg, RAM, CPU, model cache, disk
psub serve --open    # local UI at http://127.0.0.1:8000
```

Without pipx:

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install .
psub serve --open
```

The UI is prebuilt and bundled into the wheel. To work on the frontend, see
[Development](#development).

### First run and models

The first transcription downloads the selected Whisper model once into the
platform cache (`~/Library/Caches/...` on macOS, `%LOCALAPPDATA%` on Windows,
`~/.cache/...` on Linux). This is the only network access the app performs.

For poor connections or fully offline machines, download a CTranslate2
Whisper model folder elsewhere and point the app at it:

```bash
psub transcribe talk.mp4 -o out --model small --model-dir /media/usb/whisper-small
```

The folder must contain the usual `faster-whisper` model files (`model.bin`,
`config.json`, tokenizer files, and vocabulary files). You can also paste that
path into the UI's **Local model folder** field.

Override app storage with environment variables:

| Variable | Purpose |
| --- | --- |
| `PSC_DATA_DIR` | Uploads, job database, and generated outputs |
| `PSC_CACHE_DIR` | Cache root (models default to `<cache>/models`) |
| `PSC_MODEL_DIR` | Explicit model cache directory |
| `PSC_ALLOWED_HOSTS` | Comma-separated trusted hosts for the local API |

## CLI

```bash
# See detected hardware and the suggested model
psub models

# Transcribe one file
psub transcribe interview.mkv -o subtitles

# Batch a directory, resumable across interruptions
psub transcribe clips/ -o subtitles --resume

# Word-level WebVTT timing, narrower lines, only SRT + VTT
psub transcribe talk.mp4 -o out --timing word --max-chars 38 --formats srt,vtt

# CPU tuning
psub transcribe talk.mp4 -o out --model small --cpu-threads 4 --beam-size 5
```

Useful flags:

| Flag | Default | Notes |
| --- | --- | --- |
| `-m, --model` | `auto` | `tiny`, `base`, `small`, `medium`, `large-v3-turbo`, `large-v3` |
| `--model-dir` | — | Bring-your-own model folder |
| `--timing` | `segment` | `word` adds word timing to WebVTT cues |
| `--formats` | `srt,vtt,txt` | Any subset |
| `--max-chars` | `42` | Max characters per subtitle line |
| `--max-lines` | `2` | Balanced-line target |
| `--max-duration` | `7.0` | Max cue duration in seconds |
| `--min-duration` | `1.2` | Minimum cue duration in seconds |
| `--cpu-threads` | `0` | `0` uses CPU count minus one |
| `--beam-size` | `5` | Lower is faster, usually less accurate |
| `--no-vad` | off | Disable voice activity detection |
| `--resume` | off | Skip completed items and retry incomplete ones |

The CLI writes `.psub-batch.json` in the output directory so a resumed batch
does not repeat finished files. Interrupted or failed items are retried; files
with changed settings start a fresh batch state.

## Local web UI

```bash
psub serve --open
```

The app binds to `127.0.0.1` by default. Upload files into the local queue,
choose a model, watch progress, cancel or resume jobs, then open a completed
item to fix text and timing.

<p align="center">
  <img src="docs/media/app-job.png" alt="Batch job progress with per-file status, speed, and model information" width="100%">
</p>

The cue editor keeps the original word probabilities when present, recalculates
exports on save, and lets you download each format individually.

<p align="center">
  <img src="docs/media/app-editor.png" alt="RTL cue editor with start/end timing controls and subtitle line preview" width="100%">
</p>

<p align="center">
  <img src="docs/media/demo.gif" alt="Short walkthrough of upload, transcription progress, cue editing, and export" width="760">
</p>

## Docker

The image bundles FFmpeg and the built UI. Mount `/data` and `/models` so jobs
and downloaded models survive container replacement:

```bash
docker build -t persian-subtitles-creator .
docker run --rm \
  -p 127.0.0.1:8000:8000 \
  -v psc-data:/data \
  -v psc-models:/models \
  persian-subtitles-creator
```

Open <http://127.0.0.1:8000>. The first model download is stored in the
`psc-models` volume. For a fully offline host, copy an existing model folder
into that volume or mount it read-only.

The image runs as an unprivileged user and exposes a `/api/health` healthcheck.

## Benchmark

Accuracy claims in this repository are measured, never guessed. The committed
benchmark uses a pinned **CC0-1.0** mirror of **Mozilla Common Voice 26.0
Persian** (20 test clips, 86.9 seconds) and reports corpus-level WER.

Measured on an **Intel Core i5-5257U, 4 threads, 8 GB RAM, macOS 14.7.7**,
CPU INT8, 3 threads, beam size 5, VAD on:

| Model | WER | Inference | Real-time factor |
| --- | ---: | ---: | ---: |
| `tiny` | 112.50% | 162.0s | 1.86× |
| `base` | 97.92% | 90.6s | 1.04× |
| `small` | 68.06% | 226.1s | 2.60× |

This is a small, noisy slice: use it to compare models on identical hardware,
not as a production accuracy promise. `medium`, `large-v3-turbo`, and
`large-v3` were not benchmarked on this older dual-core machine. Dataset
revision, normalization rules, the reproduction command, and per-clip results
are in [`benchmarks/README.md`](benchmarks/README.md).

## Model guidance

| Model | Approx. download | CPU experience | Suggested use |
| --- | ---: | --- | --- |
| `tiny` | 75 MB | Fastest | Quick drafts on very old hardware |
| `base` | 145 MB | Very fast | Low-memory drafts |
| `small` | 480 MB | Moderate | Balanced CPU default |
| `medium` | 1.5 GB | Slow | Better accuracy when time allows |
| `large-v3-turbo` | 1.6 GB | Very slow on older CPUs | High quality with a smaller decoder |
| `large-v3` | 2.9 GB | Impractical on many CPU-only systems | Highest expected accuracy |

`psub models` prints the suggestion for the current machine and explains why.
The app deliberately favors a conservative default. Model size is the dominant
quality factor; no runtime choice can make `tiny` reliable for difficult
Persian audio.

## Persian post-processing

The post-processor is a standalone module with no model or web dependencies:

- Normalize Arabic `ي`/`ك` to Persian `ی`/`ک`.
- Convert digits to Persian by default.
- Normalize Persian punctuation and spacing, including brackets and ellipses.
- Apply a conservative set of ZWNJ (half-space) repairs for common prefixes,
  suffixes, and compound patterns.
- Remove obvious adjacent repetitions, repeated phrases, and hallucination
  loops without rewriting legitimate speech.
- Split subtitles into balanced RTL-safe lines with configurable character,
  line-count, and duration limits.

The raw model output is preserved in the job before post-processing, so editor
changes always regenerate clean exports from the current cues.

## Architecture

<p align="center">
  <img src="assets/brand/architecture.svg" alt="Everything inside the dashed local boundary: browser editor, FastAPI, FFmpeg, faster-whisper, Persian post-processing, and export" width="100%">
</p>

- The **`psub` CLI** is the primary batch interface.
- **FastAPI** binds to loopback and serves the prebuilt **Vue 3 + TypeScript**
  SPA.
- **SQLite** stores the job manifest, item state, cue edits, and event history.
- Each transcription runs in an **isolated worker process**, so cancellation is
  reliable and inference crashes do not take down the API.
- **FFmpeg** normalizes input to mono 16 kHz WAV before inference.
- **`faster-whisper`** produces segments and word timings.
- The **Persian post-processor** cleans text and builds subtitle cues.
- **Exporters** write `.srt`, `.vtt`, and `.txt` files into the job folder.

The design comparison of `faster-whisper`, `whisper.cpp`, and in-browser
Whisper is documented in [`docs/DESIGN.md`](docs/DESIGN.md).

## Privacy

- Bind the service to `127.0.0.1` by default.
- Never upload media, transcripts, timings, or usage data.
- No analytics, telemetry, crash reporting, or silent remote fallbacks.
- Download a model only after an explicit user action.
- Support fully offline operation with a local model directory.
- Keep generated files and the job database on disk under your control.

## Development

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"

ruff format --check .
ruff check .
pytest

npm --prefix frontend ci
npm --prefix frontend run typecheck
npm --prefix frontend run build   # writes into src/persian_subtitles_creator/static
```

Run the UI in dev mode with Vite hot reload:

```bash
psub serve                       # terminal 1, API on :8000
npm --prefix frontend run dev    # terminal 2, UI on :5173
```

The integration test uses FFmpeg with a fake transcription model, so it does
not download weights. Real-model smoke tests belong in manual or nightly
checks.

### Project layout

```text
src/persian_subtitles_creator/   Python library, CLI, API, workers, exporters
  static/                        Built Vue SPA bundled into the package
frontend/                        Vue 3 + TypeScript source
tests/                           Unit and integration tests
benchmarks/                      Persian WER/speed harness and measured results
docs/                            Design note and real UI screenshots
assets/brand/                    Logo, wordmark, hero, and social assets
```

## Known limitations

- File-level resume is supported; mid-file checkpointing is not promised in v1.
- Word-level timing is used for cue construction and timestamped WebVTT, but
  SRT itself remains line/cue based.
- Very old CPUs may not support the prebuilt CTranslate2 wheels or may run
  slower than real time. Try `tiny`/`base` first.
- A community-prepared Common Voice mirror is pinned for benchmarking. See
  [the benchmark notes](benchmarks/README.md) for the upstream source and
  license caveat.
- The web UI is intended for one local user, not public deployment.
- A Tauri desktop wrapper and a `whisper.cpp` backend are possible later
  phases, not part of v1.

## Contributing

Bug reports, Persian post-processing examples, platform tests, and focused pull
requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) and
[SECURITY.md](SECURITY.md) first. Please do not attach private media; use
synthetic or openly licensed samples.

## License

[MIT](LICENSE). Third-party models, FFmpeg, and benchmark datasets retain their
own licenses; see [benchmarks/README.md](benchmarks/README.md) for the dataset
details.

<p align="center">
  <sub>Built for Persian — designed to stay on your computer.</sub>
</p>
