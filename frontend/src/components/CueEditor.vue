<script setup lang="ts">
import { computed, ref } from "vue";

import type { Cue, JobItem } from "../types";

const props = defineProps<{
  cues: Cue[];
  item: JobItem;
  saving: boolean;
}>();

const emit = defineEmits<{
  save: [cues: Cue[]];
  close: [];
}>();

function cloneCues(cues: Cue[]): Cue[] {
  return cues.map((cue) => ({
    ...cue,
    words: cue.words.map((word) => ({ ...word })),
  }));
}

const draft = ref<Cue[]>(cloneCues(props.cues));
const dirty = computed(() => JSON.stringify(draft.value) !== JSON.stringify(props.cues));

function splitCue(cue: Cue): void {
  const midpoint = cue.start + (cue.end - cue.start) / 2;
  const words = cue.text.trim().split(/\s+/);
  if (words.length < 2) return;
  const wordMidpoint = Math.ceil(words.length / 2);
  const firstText = words.slice(0, wordMidpoint).join(" ");
  const secondText = words.slice(wordMidpoint).join(" ");
  const index = draft.value.findIndex((entry) => entry === cue);
  if (index < 0) return;
  draft.value.splice(
    index,
    1,
    { ...cue, end: Number(midpoint.toFixed(3)), text: firstText, words: [] },
    {
      ...cue,
      id: cue.id + 0.1,
      start: Number(midpoint.toFixed(3)),
      text: secondText,
      words: [],
    },
  );
  renumber();
}

function addCue(): void {
  const previous = draft.value.at(-1);
  const start = previous ? previous.end : 0;
  draft.value.push({
    id: draft.value.length + 1,
    start,
    end: start + 2,
    text: "",
    words: [],
  });
}

function removeCue(index: number): void {
  draft.value.splice(index, 1);
  renumber();
}

function renumber(): void {
  draft.value.forEach((cue, index) => {
    cue.id = index + 1;
  });
}

function formatTime(value: number): string {
  const minutes = Math.floor(value / 60);
  const seconds = value % 60;
  return `${String(minutes).padStart(2, "0")}:${seconds.toFixed(2).padStart(5, "0")}`;
}

function save(): void {
  const invalid = draft.value.find((cue) => cue.end <= cue.start || !cue.text.trim());
  if (invalid) return;
  emit("save", cloneCues(draft.value));
}
</script>

<template>
  <section class="editor-shell">
    <header class="editor-header">
      <div>
        <button class="text-button" type="button" @click="emit('close')">← Back to job</button>
        <h2>Edit cues</h2>
        <p>{{ item.source_name }} · {{ draft.length }} cues · {{ formatTime(item.duration ?? 0) }}</p>
      </div>
      <div class="editor-actions">
        <button class="secondary-button" type="button" @click="addCue">+ Cue</button>
        <button class="primary-button" type="button" :disabled="saving || !dirty" @click="save">
          {{ saving ? "Saving…" : "Save & export" }}
        </button>
      </div>
    </header>

    <div class="editor-toolbar">
      <span class="pill mint">RTL text</span>
      <span class="pill">Word-aligned timings preserved</span>
      <span class="pill">{{ dirty ? "Unsaved changes" : "Saved" }}</span>
    </div>

    <div class="cue-list">
      <article v-for="(cue, index) in draft" :key="cue.id" class="cue-card">
        <div class="cue-number">{{ String(index + 1).padStart(2, "0") }}</div>
        <div class="cue-fields">
          <div class="time-row">
            <label>
              <span>Start</span>
              <input v-model.number="cue.start" type="number" min="0" step="0.01" />
            </label>
            <label>
              <span>End</span>
              <input v-model.number="cue.end" type="number" min="0" step="0.01" />
            </label>
            <span class="cue-duration">{{ (cue.end - cue.start).toFixed(2) }}s</span>
          </div>
          <textarea v-model="cue.text" dir="rtl" lang="fa" rows="3" spellcheck="false" />
        </div>
        <div class="cue-tools">
          <button type="button" title="Split cue in half" @click="splitCue(cue)">Split</button>
          <button type="button" title="Delete cue" @click="removeCue(index)">Delete</button>
        </div>
      </article>
    </div>

    <footer class="editor-footer">
      <div class="download-row">
        <a
          v-for="(url, format) in item.downloads"
          :key="format"
          class="secondary-button"
          :href="url"
        >
          Download {{ format.toUpperCase() }}
        </a>
      </div>
      <button class="primary-button" type="button" :disabled="saving || !dirty" @click="save">
        {{ saving ? "Saving…" : "Save & regenerate exports" }}
      </button>
    </footer>
  </section>
</template>
