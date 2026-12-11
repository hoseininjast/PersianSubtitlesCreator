# Design Note: v1 Transcription Stack

Status: **accepted — implemented in v1**

## Decision summary

Decision: **ship a Python core + CLI using `faster-whisper`, with a Vue 3 +
TypeScript editor served by FastAPI.**

The runtime choice should not be presented as a Persian accuracy claim.
All three candidates can run the same OpenAI Whisper model family, so the
dominant quality factor is model size and decoding settings, not the runtime
alone. A separate Persian benchmark is required before publishing any word
error rate (WER) or model recommendation.

No official Persian WER comparison between these three runtimes was found in
their project documentation. The README will publish only numbers produced by
the benchmark in this repository, together with the exact hardware and dataset
revision used.

## Evaluation

| Option | Practical Persian quality | CPU-only older machines | Install effort | Packaging |
| --- | --- | --- | --- | --- |
| **a. faster-whisper (Python)** | Uses the standard multilingual Whisper checkpoints, including `large-v3` and `large-v3-turbo`. Accuracy should be close to whisper.cpp at comparable weights/decoding, with possible small differences from quantization. Needs empirical Persian validation. | Good with CTranslate2 INT8. Official project data reports 13 minutes of audio in 1m42s with `small` INT8, 8 threads, on an Intel i7-12700K. Older CPUs will be slower and large models can be impractical. | Lowest for the proposed stack: one Python dependency set, no native compiler for normal wheel-supported platforms. FFmpeg remains an explicit system requirement for robust media import. | Best fit for a pip/pipx library + CLI, FastAPI service, bundled SPA, Docker image, cache management, and programmatic tests. |
| **b. whisper.cpp** | Uses the upstream Whisper weights converted to GGML/GGUF, including quantized `large-v3` and turbo variants. Quality should be close to other Whisper runtimes at similar precision; quantization effects need testing. | Strongest general CPU story. Small memory footprint, integer quantization, broad CPU/ARM support, and mature native CPU optimizations. Official data shows `small` FP32 at 2m05s for 13 minutes of audio on the same i7-12700K, with an OpenVINO build at 1m45s. | Higher for this product: obtain or build a platform binary, manage model files separately, and integrate a native process or binding. Users may need compilers or architecture-specific releases. | Excellent as a standalone binary but harder to publish as one reliable Python package across macOS, Linux, and Windows. A bundled-binary distribution layer would add maintenance work. |
| **c. in-browser Whisper (transformers.js)** | Same Whisper model family through ONNX, but browser memory limits and aggressive q8/q4 quantization make the practical model ceiling lower. Accuracy risk is therefore higher for this use case, especially on ordinary laptops. | Weakest for older machines. WASM CPU inference is slow; WebGPU is not consistently available and is still experimental in some browsers. Long files and word timestamps increase memory pressure. | No Python or native build; npm/static hosting is easy. However, browser storage quotas, model caching, audio decoding, background-job behavior, and local-folder model import need custom handling. | Great for a zero-install demo, not for a dependable local CLI, batch queue, resumable jobs, or a full editing workflow. Large model assets also complicate static deployment and offline installation. |

## Why faster-whisper wins for v1

1. **Product fit.** It is a natural Python library and CLI, and the same
   environment can serve FastAPI and package a Vue build as static assets.
2. **CPU support is credible.** CTranslate2 INT8 is a documented CPU path and
   reduces memory use. It is not magic: an old dual-core machine should use
   `tiny`/`base`/`small`, not `medium` or `large`.
3. **The quality ceiling is available.** Users with adequate hardware can load
   `large-v3` or `large-v3-turbo` instead of being capped by browser memory.
4. **Operational requirements are tractable.** File-level batch resume,
   cancellation through isolated worker processes, progress events, caching,
   and local model folders are straightforward in a Python service.
5. **One release surface.** pip/pipx and Docker cover the v1 users without
   maintaining a separate native build matrix.

`whisper.cpp` remains a sensible optional backend in a later release,
especially for very old CPUs or a Tauri desktop bundle. v1 should expose a
small transcription-backend interface so that this does not require a rewrite.

## Proposed v1 architecture

```text
Vue 3 + TypeScript editor
          │ localhost only
          ▼
FastAPI API ──► SQLite job manifest / resumable queue
          │
          ▼
FFmpeg audio normalization ──► faster-whisper worker process
          │                              │
          │                              ▼
          │                     Persian post-processing
          │                              │
          └──────────► SRT / VTT / TXT ◄─┘
                         │
                         ▼
                  Documented model cache
                  or user-provided model folder
```

- Python library and `psub` CLI are the primary interfaces.
- FastAPI binds to loopback by default and serves the built Vue SPA.
- A worker subprocess makes cancellation reliable and keeps inference failures
  away from the API process.
- Jobs are checkpointed per file. A resumed batch skips completed outputs and
  retries incomplete items; mid-file checkpointing is not promised for v1.
- FFmpeg is checked before a job starts. Missing-FFmpeg errors include
  platform-specific installation instructions.
- Model selection is conservative: inspect RAM/CPU/GPU, suggest a safe default,
  and always show a speed/quality warning. CPU-only remains fully supported.
- The transcription backend requests word timestamps, but export can degrade to
  segment timing when the backend does not provide them.
- Persian normalization and subtitle line splitting live in a standalone,
  fully unit-tested module with no web or model dependencies.

## Quality and privacy gates

- Benchmark with **Mozilla Common Voice Persian**. The project’s current
  open-data registry identifies the dataset as **CC0**. Pin the exact release
  and checksum in `benchmarks/`, verify the license again when the benchmark is
  added, and publish the test split and normalization rules.
- Measure `tiny`, `base`, `small`, `medium`, `large-v3-turbo`, and `large-v3`
  where the machine can finish them. Record CPU model, core count, RAM,
  quantization, beam size, thread count, and elapsed time.
- Exclude `distil-whisper` from Persian claims: the useful Distil Whisper
  checkpoints are English-focused.
- No uploads, telemetry, analytics, or remote post-processing. Network access is
  used only for an explicit model download; `--model-dir` and offline mode use
  local files only.

## Risks and mitigations

| Risk | Mitigation |
| --- | --- |
| A CPU-only machine is much slower than the reference machine. | Conservative hardware probe, realistic ETA, progress events, cancellation, and published benchmarks. |
| Whisper produces Persian punctuation and spacing artifacts. | Keep model output raw; apply the tested Persian post-processor afterward. |
| Very old x86 CPUs may have poor wheel/runtime support. | Document tested CPU requirements, detect unsupported instruction sets where possible, and leave room for a future whisper.cpp backend. |
| Model download is painful on poor connections. | Show cache location, support a manual model folder, and provide checksum/instructions instead of silently retrying downloads. |
| Browser editor exposes a local service. | Bind to `127.0.0.1`, validate origins, require a per-run token if needed, and never expose the API publicly by default. |

## Decision and next steps

Option **(a)** was approved and is the v1 implementation. The measured
benchmark results live in [`benchmarks/`](../benchmarks/README.md). The next
backend decision point is optional: a `whisper.cpp` adapter for very old CPUs
or a Tauri desktop wrapper. Neither should change the core library, the export
format, or the post-processing contract.

## References

- faster-whisper README and benchmark:
  <https://github.com/SYSTRAN/faster-whisper>
- whisper.cpp README, CPU support, and benchmarks:
  <https://github.com/ggml-org/whisper.cpp>
- Transformers.js documentation:
  <https://huggingface.co/docs/transformers.js/>
- Common Voice open-data registry entry (`CC-0`):
  <https://github.com/common-voice/common-voice/blob/main/docs/open-data-registry.yaml>
