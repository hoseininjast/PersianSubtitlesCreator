<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from "vue";

import {
  cancelJob,
  createJob,
  deleteJob,
  getCues,
  getJob,
  getJobs,
  getSystem,
  resumeJob,
  saveCues,
} from "./api";
import BrandMark from "./components/BrandMark.vue";
import CueEditor from "./components/CueEditor.vue";
import type { Cue, Job, JobItem, SystemInfo } from "./types";

const system = ref<SystemInfo | null>(null);
const jobs = ref<Job[]>([]);
const selectedJob = ref<Job | null>(null);
const selectedItem = ref<JobItem | null>(null);
const cues = ref<Cue[]>([]);
const files = ref<File[]>([]);
const dragging = ref(false);
const loading = ref(true);
const starting = ref(false);
const saving = ref(false);
const refreshing = ref(false);
const error = ref("");
const notice = ref("");
const showAdvanced = ref(false);
const showHistory = ref(false);
const view = ref<"new" | "job" | "editor">("new");

const model = ref("auto");
const timingMode = ref<"segment" | "word">("segment");
const formats = ref<string[]>(["srt", "vtt", "txt"]);
const maxChars = ref(42);
const maxLines = ref(2);
const maxDuration = ref(7);
const minDuration = ref(1.2);
const beamSize = ref(5);
const cpuThreads = ref(0);
const computeType = ref("auto");
const modelDir = ref("");
const vadFilter = ref(true);

let pollHandle: number | undefined;

const activeJob = computed(() => selectedJob.value);
const isRunning = computed(() =>
  activeJob.value ? ["queued", "running"].includes(activeJob.value.status) : false,
);
const hasCues = computed(() =>
  activeJob.value?.items.some((item) => item.cue_count > 0) ?? false,
);
const selectedModelInfo = computed(() =>
  system.value?.models.find(
    (option) => option.name === (model.value === "auto" ? system.value?.hardware.suggested_model : model.value),
  ),
);

function fileSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDate(timestamp: number): string {
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(new Date(timestamp * 1000));
}

function statusLabel(status: string): string {
  return (
    {
      queued: "Queued",
      running: "Running",
      completed: "Completed",
      failed: "Failed",
      partial: "Partly completed",
      cancelled: "Cancelled",
      interrupted: "Interrupted",
      pending: "Pending",
    }[status] ?? status
  );
}

function addFiles(list: FileList | File[]): void {
  const incoming = Array.from(list);
  const known = new Set(files.value.map((file) => `${file.name}:${file.size}`));
  for (const file of incoming) {
    const key = `${file.name}:${file.size}`;
    if (!known.has(key)) {
      files.value.push(file);
      known.add(key);
    }
  }
}

function onDrop(event: DragEvent): void {
  dragging.value = false;
  if (event.dataTransfer?.files) addFiles(event.dataTransfer.files);
}

function onFileInput(event: Event): void {
  const input = event.target as HTMLInputElement;
  if (input.files) addFiles(input.files);
  input.value = "";
}

function removeFile(index: number): void {
  files.value.splice(index, 1);
}

function toggleFormat(format: string): void {
  if (formats.value.includes(format)) {
    if (formats.value.length > 1) {
      formats.value = formats.value.filter((entry) => entry !== format);
    }
  } else {
    formats.value.push(format);
  }
}

async function loadSystem(): Promise<void> {
  system.value = await getSystem();
}

async function loadJobs(): Promise<void> {
  jobs.value = await getJobs();
}

async function refreshJob(jobId = selectedJob.value?.id): Promise<void> {
  if (!jobId) return;
  const job = await getJob(jobId);
  selectedJob.value = job;
  selectedItem.value = job.items.find((item) => item.id === selectedItem.value?.id) ?? null;
  jobs.value = [job, ...jobs.value.filter((entry) => entry.id !== job.id)];
}

async function start(): Promise<void> {
  if (!files.value.length) {
    error.value = "Choose at least one video or audio file.";
    return;
  }
  error.value = "";
  notice.value = "";
  starting.value = true;
  const form = new FormData();
  files.value.forEach((file) => form.append("files", file));
  form.append("model", model.value);
  form.append("timing_mode", timingMode.value);
  form.append("formats", formats.value.join(","));
  form.append("max_chars", String(maxChars.value));
  form.append("max_lines", String(maxLines.value));
  form.append("max_duration", String(maxDuration.value));
  form.append("min_duration", String(minDuration.value));
  form.append("beam_size", String(beamSize.value));
  form.append("cpu_threads", String(cpuThreads.value));
  form.append("compute_type", computeType.value);
  form.append("model_dir", modelDir.value);
  form.append("vad_filter", String(vadFilter.value));
  try {
    const job = await createJob(form);
    selectedJob.value = job;
    jobs.value = [job, ...jobs.value];
    files.value = [];
    view.value = "job";
    startPolling();
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    starting.value = false;
  }
}

function startPolling(): void {
  stopPolling();
  pollHandle = window.setInterval(async () => {
    if (!selectedJob.value || view.value === "new") return;
    if (!["queued", "running"].includes(selectedJob.value.status)) return;
    try {
      await refreshJob();
    } catch (reason) {
      error.value = reason instanceof Error ? reason.message : String(reason);
    }
  }, 1200);
}

function stopPolling(): void {
  if (pollHandle !== undefined) {
    window.clearInterval(pollHandle);
    pollHandle = undefined;
  }
}

async function openJob(job: Job): Promise<void> {
  selectedJob.value = job;
  selectedItem.value = null;
  cues.value = [];
  showHistory.value = false;
  view.value = "job";
  await refreshJob(job.id);
  startPolling();
}

async function cancel(): Promise<void> {
  if (!selectedJob.value) return;
  try {
    await cancelJob(selectedJob.value.id);
    await refreshJob();
    notice.value = "Transcription cancelled. You can resume it later.";
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  }
}

async function resume(): Promise<void> {
  if (!selectedJob.value) return;
  refreshing.value = true;
  try {
    await resumeJob(selectedJob.value.id);
    await refreshJob();
    startPolling();
    notice.value = "Job resumed.";
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    refreshing.value = false;
  }
}

async function openEditor(item: JobItem): Promise<void> {
  if (!selectedJob.value) return;
  try {
    const payload = await getCues(selectedJob.value.id, item.id);
    selectedItem.value = item;
    cues.value = payload.cues;
    view.value = "editor";
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  }
}

async function persistCues(updated: Cue[]): Promise<void> {
  if (!selectedJob.value || !selectedItem.value) return;
  saving.value = true;
  try {
    const payload = await saveCues(selectedJob.value.id, selectedItem.value.id, updated);
    cues.value = payload.cues;
    selectedItem.value = payload.item;
    await refreshJob();
    notice.value = "Cues saved and SRT/VTT/TXT exports regenerated.";
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    saving.value = false;
  }
}

async function removeJob(job: Job): Promise<void> {
  try {
    await deleteJob(job.id);
    jobs.value = jobs.value.filter((entry) => entry.id !== job.id);
    if (selectedJob.value?.id === job.id) {
      newTranscription();
    }
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  }
}

function newTranscription(): void {
  stopPolling();
  selectedJob.value = null;
  selectedItem.value = null;
  cues.value = [];
  view.value = "new";
  error.value = "";
  notice.value = "";
  showHistory.value = false;
}

function dismissMessage(): void {
  error.value = "";
  notice.value = "";
}

onMounted(async () => {
  try {
    await Promise.all([loadSystem(), loadJobs()]);
  } catch (reason) {
    error.value = reason instanceof Error ? reason.message : String(reason);
  } finally {
    loading.value = false;
  }
});

onBeforeUnmount(stopPolling);
</script>

<template>
  <div class="app">
    <header class="topbar">
      <button class="brand" type="button" @click="newTranscription">
        <BrandMark />
        <span>
          <strong>Persian Subtitles Creator</strong>
          <small>LOCAL-FIRST · OPEN SOURCE</small>
        </span>
      </button>
      <nav class="top-actions">
        <button class="ghost-button" type="button" @click="showHistory = !showHistory">
          History <span class="count">{{ jobs.length }}</span>
        </button>
        <span class="local-badge"><span class="status-dot"></span> Offline</span>
        <button class="primary-button compact" type="button" @click="newTranscription">
          New transcription
        </button>
      </nav>
    </header>

    <main class="main">
      <div v-if="loading" class="loading-card">
        <span class="spinner"></span>
        <p>Checking local hardware and FFmpeg…</p>
      </div>

      <template v-else>
        <div v-if="error || notice" class="message-bar" :class="{ error }" role="status">
          <span>{{ error || notice }}</span>
          <button type="button" aria-label="Dismiss" @click="dismissMessage">×</button>
        </div>

        <section v-if="view === 'new'" class="landing-grid">
          <div class="setup-panel">
            <div class="eyebrow"><span>01</span> ADD MEDIA</div>
            <label
              class="dropzone"
              :class="{ dragging }"
              @dragover.prevent="dragging = true"
              @dragleave.prevent="dragging = false"
              @drop.prevent="onDrop"
            >
              <input type="file" multiple accept="video/*,audio/*,.mkv,.m4a,.opus,.flac" @change="onFileInput" />
              <span class="drop-icon">
                <svg viewBox="0 0 32 32" aria-hidden="true">
                  <path d="M8 4h11l6 6v18H8z" />
                  <path d="M19 4v7h7M12 21l4-4 4 4M16 17v8" />
                </svg>
              </span>
              <strong>Drop video or audio files here</strong>
              <span>or click to browse · MP4, MKV, MOV, MP3, WAV, M4A, FLAC</span>
            </label>

            <div v-if="files.length" class="file-list">
              <div v-for="(file, index) in files" :key="`${file.name}-${file.size}`" class="file-row">
                <span class="file-type">{{ file.name.split(".").pop()?.toUpperCase().slice(0, 4) }}</span>
                <span class="file-meta">
                  <strong>{{ file.name }}</strong>
                  <small>{{ fileSize(file.size) }}</small>
                </span>
                <button type="button" aria-label="Remove file" @click="removeFile(index)">×</button>
              </div>
            </div>

            <div class="section-divider"></div>
            <div class="eyebrow"><span>02</span> TRANSCRIPTION SETTINGS</div>

            <div class="settings-grid">
              <label class="field">
                <span>Model</span>
                <select v-model="model">
                  <option value="auto">
                    Auto · {{ system?.hardware.suggested_model }} suggested
                  </option>
                  <option v-for="option in system?.models" :key="option.name" :value="option.name">
                    {{ option.label }} · {{ option.download }}
                  </option>
                </select>
              </label>
              <label class="field">
                <span>Timing</span>
                <select v-model="timingMode">
                  <option value="segment">Segment timestamps</option>
                  <option value="word">Word-aligned cues</option>
                </select>
              </label>
            </div>

            <div v-if="selectedModelInfo" class="model-note">
              <strong>{{ selectedModelInfo.label }}</strong>
              <span>{{ selectedModelInfo.speed }} · {{ selectedModelInfo.quality }}</span>
            </div>

            <div class="format-row">
              <span>Output</span>
              <button
                v-for="format in ['srt', 'vtt', 'txt']"
                :key="format"
                class="format-chip"
                :class="{ active: formats.includes(format) }"
                type="button"
                @click="toggleFormat(format)"
              >
                {{ format.toUpperCase() }}
              </button>
            </div>

            <button class="advanced-toggle" type="button" @click="showAdvanced = !showAdvanced">
              <span>{{ showAdvanced ? "−" : "+" }} Advanced settings</span>
              <small>Line length, duration, beam size, threads, local model</small>
            </button>

            <div v-if="showAdvanced" class="advanced-grid">
              <label class="field">
                <span>Max characters / line</span>
                <input v-model.number="maxChars" type="number" min="12" max="80" />
              </label>
              <label class="field">
                <span>Max lines / cue</span>
                <input v-model.number="maxLines" type="number" min="1" max="3" />
              </label>
              <label class="field">
                <span>Max cue duration (s)</span>
                <input v-model.number="maxDuration" type="number" min="2" max="15" step="0.5" />
              </label>
              <label class="field">
                <span>Min cue duration (s)</span>
                <input v-model.number="minDuration" type="number" min="0.2" max="5" step="0.1" />
              </label>
              <label class="field">
                <span>Beam size</span>
                <input v-model.number="beamSize" type="number" min="1" max="10" />
              </label>
              <label class="field">
                <span>CPU threads</span>
                <input v-model.number="cpuThreads" type="number" min="0" :max="system?.hardware.cpu_count" />
              </label>
              <label class="field">
                <span>Compute type</span>
                <select v-model="computeType">
                  <option value="auto">Auto (recommended)</option>
                  <option value="int8">int8</option>
                  <option value="float32">float32</option>
                  <option value="float16">float16 (CUDA)</option>
                  <option value="int8_float16">int8_float16 (CUDA)</option>
                </select>
              </label>
              <label class="field">
                <span>Local model folder</span>
                <input v-model="modelDir" type="text" placeholder="Bring your own model" />
              </label>
              <label class="toggle-field">
                <input v-model="vadFilter" type="checkbox" />
                <span>Voice activity detection</span>
              </label>
            </div>

            <button
              class="primary-button start-button"
              type="button"
              :disabled="starting || !files.length || !system?.ffmpeg.available"
              @click="start"
            >
              <span v-if="starting" class="spinner small"></span>
              {{ starting ? "Preparing local job…" : "Generate Persian subtitles" }}
            </button>
            <p class="privacy-note">
              Your files stay on this computer. A model download may use the network once.
            </p>
          </div>

          <aside class="side-column">
            <section class="system-card">
              <div class="card-heading">
                <div>
                  <span class="eyebrow">THIS MACHINE</span>
                  <h2>Ready for local processing</h2>
                </div>
                <span class="system-status" :class="{ warning: !system?.ffmpeg.available }">
                  {{ system?.ffmpeg.available ? "READY" : "FFMPEG MISSING" }}
                </span>
              </div>
              <dl class="spec-list">
                <div><dt>CPU</dt><dd>{{ system?.hardware.processor }}</dd></div>
                <div><dt>Cores</dt><dd>{{ system?.hardware.cpu_count }}</dd></div>
                <div><dt>Memory</dt><dd>{{ system?.hardware.ram_gb }} GB</dd></div>
                <div><dt>FFmpeg</dt><dd class="truncate">{{ system?.ffmpeg.version || "Not installed" }}</dd></div>
                <div><dt>Suggested</dt><dd>{{ system?.hardware.suggested_model }}</dd></div>
              </dl>
              <p class="spec-reason">{{ system?.hardware.suggestion_reason }}</p>
              <pre v-if="!system?.ffmpeg.available" class="install-help">{{ system?.ffmpeg.install_instructions }}</pre>
              <div class="path-box">
                <span>Model cache</span>
                <code>{{ system?.paths.model_cache }}</code>
              </div>
            </section>

            <section class="privacy-card">
              <div class="privacy-icon">
                <svg viewBox="0 0 32 32" aria-hidden="true">
                  <path d="M16 3l11 5v8c0 7-4.7 11.3-11 13-6.3-1.7-11-6-11-13V8l11-5z" />
                  <path d="M11 16l3 3 7-7" />
                </svg>
              </div>
              <div>
                <strong>Built for privacy</strong>
                <p>No telemetry. No cloud upload. No hidden fallback. Loopback only.</p>
              </div>
            </section>

            <section class="recent-card">
              <div class="card-heading simple">
                <h3>Recent jobs</h3>
                <button class="text-button" type="button" @click="showHistory = true">View all</button>
              </div>
              <p v-if="!jobs.length" class="empty-copy">Your completed and resumable jobs appear here.</p>
              <button
                v-for="job in jobs.slice(0, 3)"
                :key="job.id"
                class="recent-row"
                type="button"
                @click="openJob(job)"
              >
                <span class="recent-icon" :class="job.status">{{ job.status === "completed" ? "✓" : "…" }}</span>
                <span>
                  <strong>{{ job.items[0]?.source_name || "Untitled" }}</strong>
                  <small>{{ formatDate(job.created_at) }} · {{ statusLabel(job.status) }}</small>
                </span>
                <span class="chevron">→</span>
              </button>
            </section>
          </aside>
        </section>

        <section v-else-if="view === 'job' && activeJob" class="job-view">
          <div class="job-heading">
            <div>
              <button class="text-button" type="button" @click="newTranscription">← New transcription</button>
              <div class="eyebrow">LOCAL JOB · {{ activeJob.id.slice(0, 8) }}</div>
              <h1>{{ activeJob.items.length === 1 ? activeJob.items[0].source_name : `${activeJob.items.length} files` }}</h1>
              <p>
                Model {{ activeJob.config.model }} · {{ activeJob.config.timing_mode === "word" ? "word-aligned" : "segment" }} timestamps
              </p>
            </div>
            <div class="job-buttons">
              <button v-if="isRunning" class="secondary-button danger" type="button" @click="cancel">
                Cancel
              </button>
              <button
                v-if="!isRunning && activeJob.status !== 'completed'"
                class="secondary-button"
                type="button"
                :disabled="refreshing"
                @click="resume"
              >
                Resume
              </button>
              <button
                v-if="hasCues"
                class="primary-button"
                type="button"
                @click="openEditor(activeJob.items.find((item) => item.cue_count > 0)!)"
              >
                Open editor
              </button>
            </div>
          </div>

          <div class="job-layout">
            <div class="job-items">
              <article v-for="item in activeJob.items" :key="item.id" class="job-item-card">
                <div class="item-heading">
                  <span class="file-type large">{{ item.source_name.split(".").pop()?.toUpperCase().slice(0, 4) }}</span>
                  <div>
                    <h3>{{ item.source_name }}</h3>
                    <p>{{ statusLabel(item.status) }} <template v-if="item.phase">· {{ item.phase }}</template></p>
                  </div>
                  <span class="item-percent">{{ item.progress.toFixed(0) }}%</span>
                </div>
                <div class="progress-track">
                  <div
                    class="progress-fill"
                    :class="{ complete: item.status === 'completed', failed: item.status === 'failed' }"
                    :style="{ width: `${item.progress}%` }"
                  ></div>
                </div>
                <p class="item-message">{{ item.error || item.message || "Waiting…" }}</p>
                <div v-if="item.cue_count" class="item-footer">
                  <span>{{ item.cue_count }} cues ready</span>
                  <div class="download-row">
                    <a
                      v-for="(url, format) in item.downloads"
                      :key="format"
                      class="mini-download"
                      :href="url"
                    >
                      {{ format.toUpperCase() }}
                    </a>
                  </div>
                  <button class="text-button" type="button" @click="openEditor(item)">Edit cues →</button>
                </div>
              </article>
            </div>

            <aside class="job-summary">
              <section class="system-card compact-card">
                <span class="eyebrow">JOB SUMMARY</span>
                <dl class="spec-list">
                  <div><dt>Status</dt><dd>{{ statusLabel(activeJob.status) }}</dd></div>
                  <div><dt>Files</dt><dd>{{ activeJob.items.length }}</dd></div>
                  <div><dt>Format</dt><dd>{{ activeJob.config.formats.map((item) => item.toUpperCase()).join(" · ") }}</dd></div>
                  <div><dt>Lines</dt><dd>{{ activeJob.config.subtitle_options.max_lines }} × {{ activeJob.config.subtitle_options.max_chars_per_line }} chars</dd></div>
                  <div><dt>Max cue</dt><dd>{{ activeJob.config.subtitle_options.max_duration }}s</dd></div>
                </dl>
                <div class="privacy-strip">
                  <span class="status-dot"></span> Everything stays local
                </div>
              </section>
              <section class="tip-card">
                <strong>Quality tip</strong>
                <p>
                  Tiny and base models are useful drafts. Small is the balanced CPU default;
                  medium and large models need more time.
                </p>
              </section>
            </aside>
          </div>
        </section>

        <CueEditor
          v-else-if="view === 'editor' && selectedItem"
          :cues="cues"
          :item="selectedItem"
          :saving="saving"
          @save="persistCues"
          @close="view = 'job'"
        />
      </template>
    </main>

    <div v-if="showHistory" class="history-overlay" @click.self="showHistory = false">
      <aside class="history-panel">
        <header>
          <div>
            <span class="eyebrow">LOCAL HISTORY</span>
            <h2>Transcription jobs</h2>
          </div>
          <button class="icon-button" type="button" @click="showHistory = false">×</button>
        </header>
        <div class="history-list">
          <article v-for="job in jobs" :key="job.id" class="history-row">
            <button class="history-main" type="button" @click="openJob(job)">
              <span class="recent-icon" :class="job.status">{{ job.status === "completed" ? "✓" : "…" }}</span>
              <span>
                <strong>{{ job.items[0]?.source_name || "Untitled" }}</strong>
                <small>{{ formatDate(job.created_at) }} · {{ job.items.length }} file(s) · {{ statusLabel(job.status) }}</small>
              </span>
            </button>
            <button class="icon-button danger" type="button" title="Delete job" @click="removeJob(job)">×</button>
          </article>
          <p v-if="!jobs.length" class="empty-copy">No local jobs yet.</p>
        </div>
        <footer>
          <span><span class="status-dot"></span> Stored on this machine</span>
          <button class="primary-button compact" type="button" @click="newTranscription">New job</button>
        </footer>
      </aside>
    </div>

    <footer class="site-footer">
      <span>Persian Subtitles Creator {{ system?.version }}</span>
      <span>Local-first · No telemetry · MIT</span>
    </footer>
  </div>
</template>
