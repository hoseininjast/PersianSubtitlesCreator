<p align="center">
  <img src="assets/brand/readme-hero.svg" alt="Persian Subtitles Creator — clean Persian subtitles, completely offline" width="100%">
</p>

<p align="center">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/badge/license-MIT-38D6C4?style=flat-square"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-local%20API-009688?style=flat-square&logo=fastapi&logoColor=white">
  <img alt="Vue 3" src="https://img.shields.io/badge/Vue%203-TypeScript-42B883?style=flat-square&logo=vue.js&logoColor=white">
  <img alt="100% offline" src="https://img.shields.io/badge/100%25-offline-F5B544?style=flat-square">
  <img alt="No telemetry" src="https://img.shields.io/badge/telemetry-none-8D8AFF?style=flat-square">
</p>

<p align="center">
  <strong>Turn video and audio into clean Persian subtitles and transcripts — on your machine.</strong><br>
  <a href="README.fa.md">فارسی</a> · <a href="docs/DESIGN.md">Design note</a> · <a href="assets/brand/BRAND.md">Brand kit</a>
</p>

> **v1 status:** stack design is awaiting maintainer approval. Installation
> commands, benchmark numbers, and download links are intentionally not
> published until they can be verified.

## Why this project

Most transcription tools make privacy a setting. Here it is the architecture:
your media, model, subtitles, and edits stay local. The only network request is
an explicit one-time model download, and even that can be replaced with a
manually supplied model folder.

```
video / audio  →  FFmpeg  →  Whisper  →  Persian cleanup  →  SRT / VTT / TXT
                                      ↘  editable cues
```

## Planned v1

| | Feature |
| --- | --- |
| 🎬 | Video and audio input with FFmpeg checks and actionable install guidance |
| 🧠 | Whisper model picker with conservative hardware suggestions and clear trade-offs |
| 💻 | CPU-only transcription through faster-whisper INT8 |
| 🇮🇷 | Tested Persian normalization, punctuation, conservative ZWNJ repair, repetition cleanup, and RTL-safe line splitting |
| ⏱ | Segment or word timestamps |
| 📄 | SRT, VTT, and plain-text transcript export |
| ✂️ | Local editor for correcting text and cue timing before export |
| ⏯ | Progress, cancellation, and file-level resumable batch jobs |
| 🔒 | No uploads, telemetry, or hidden cloud fallback |
| 📦 | pip/pipx and Docker distributions; a desktop wrapper is a later phase |

## Proposed stack

- **Core:** Python library + `psub` CLI using `faster-whisper`
- **Service:** FastAPI on loopback, isolated inference workers
- **Editor:** Vue 3 + TypeScript, compiled into the Python package
- **Media:** FFmpeg
- **Packaging:** pip/pipx, Docker; Tauri deferred

The comparison of faster-whisper, whisper.cpp, and in-browser Whisper is
documented in [the design note](docs/DESIGN.md). The short version: model size
drives quality; faster-whisper gives the best balance of CPU support, local
editor integration, and cross-platform packaging for v1.

## Interface concept

<p align="center">
  <img src="assets/brand/editor-preview.svg" alt="Concept for the local subtitle editor with video preview, waveform timeline, and RTL cue editor" width="100%">
</p>

<p align="center"><sub>Interface concept — replace with a real screenshot and demo GIF after implementation.</sub></p>

## Demo

<p align="center">
  <img src="docs/media/demo.gif" alt="Animated placeholder for the Persian Subtitles Creator demo walkthrough" width="760">
</p>

<p align="center"><sub>Animated GIF placeholder — replaced with the real 45-second walkthrough in v1.</sub></p>

## Architecture

<p align="center">
  <img src="assets/brand/architecture.svg" alt="Everything inside the dashed local boundary: browser editor, FastAPI, FFmpeg, faster-whisper, Persian post-processing, and export" width="100%">
</p>

## Benchmark policy

Whisper model quality varies with language, audio, model size, quantization,
and decoding settings. We will not publish guessed accuracy claims.

The v1 benchmark will use a pinned, licensed Mozilla Common Voice Persian
release and report the measured WER for each feasible model size on documented
hardware. The dataset license, revision, split, normalization rules, command,
and hardware will be committed alongside the results.

## Privacy contract

- Bind the web service to `127.0.0.1` by default.
- Never upload media, transcripts, timings, or usage data.
- Never add analytics or silent remote fallbacks.
- Download models only after an explicit user action.
- Support offline operation with a local model directory.

## Contributing

Contribution guidelines, development setup, and issue templates will land with
the implementation. Until then, design feedback is welcome on the stack choice.

## License

[MIT](LICENSE). Third-party models and benchmark datasets retain their own
licenses and will be documented separately.

<p align="center">
  <sub>Built for Persian — designed to stay on your computer.</sub>
</p>
