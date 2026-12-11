# Contributing

Thanks for helping make local Persian transcription better. This project is
privacy-first: contributions must not add telemetry, analytics, silent cloud
fallbacks, or media uploads.

## Development setup

You need:

- Python 3.10 or newer
- Node.js 20 or newer
- FFmpeg and FFprobe on `PATH`

FFmpeg install examples:

```bash
# macOS
brew install ffmpeg

# Debian / Ubuntu
sudo apt update && sudo apt install ffmpeg

# Fedora
sudo dnf install ffmpeg

# Windows (PowerShell)
winget install Gyan.FFmpeg
```

Set up the Python environment with `uv`:

```bash
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -e '.[dev]'
source .venv/bin/activate
```

On Windows, activate with `.venv\Scripts\activate`.

Build the embedded web editor:

```bash
cd frontend
npm ci
npm run build
cd ..
```

## Checks

Run the same checks as CI before opening a pull request:

```bash
ruff format --check .
ruff check .
pytest
npm --prefix frontend run typecheck
npm --prefix frontend run build
python -m build
```

The Python integration test generates a short WAV and uses a fake Whisper
model; it does not download model weights. The benchmark is deliberately
separate because it needs network access and real CPU time.

## Code guidelines

- Keep the core library usable without FastAPI or the browser UI.
- Keep Persian post-processing independent of the model and web layers.
- Add tests for every punctuation, ZWNJ, repetition, or line-splitting rule.
- Preserve the privacy boundary and loopback-only default.
- Keep model downloads explicit and support `--model-dir` for offline use.
- Do not commit model weights, benchmark audio, generated jobs, or API keys.
- Do not invent accuracy or performance claims. Benchmark runs must include
  the dataset revision, settings, hardware, and reproducible command.

## Commits and pull requests

Use small, focused commits. Conventional prefixes such as `feat:`, `fix:`,
`test:`, `docs:`, and `chore:` are preferred. In a pull request, explain the
user-visible change, list the checks you ran, and call out any privacy or
packaging impact.

By contributing, you agree that your contribution is licensed under the MIT
License.
