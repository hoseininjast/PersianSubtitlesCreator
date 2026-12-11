export interface ModelOption {
  name: string;
  label: string;
  download: string;
  speed: string;
  quality: string;
  recommended_ram_gb: number;
}

export interface HardwareInfo {
  os: string;
  machine: string;
  processor: string;
  cpu_count: number;
  ram_gb: number;
  ffmpeg_available: boolean;
  ffmpeg_version: string | null;
  suggested_model: string;
  suggestion_reason: string;
}

export interface SystemInfo {
  version: string;
  hardware: HardwareInfo;
  models: ModelOption[];
  ffmpeg: {
    available: boolean;
    version: string | null;
    install_instructions: string;
  };
  paths: {
    model_cache: string;
    data: string;
  };
  privacy: {
    host: string;
    telemetry: boolean;
    uploads: boolean;
    model_downloads: string;
  };
}

export interface JobItem {
  id: string;
  source_name: string;
  status: string;
  progress: number;
  phase: string;
  message: string;
  duration: number | null;
  error: string | null;
  cue_count: number;
  downloads: Record<string, string>;
}

export interface Config {
  model: string;
  timing_mode: "segment" | "word";
  formats: string[];
  subtitle_options: {
    max_chars_per_line: number;
    max_lines: number;
    max_duration: number;
    min_duration: number;
  };
  model_dir: string | null;
}

export interface Job {
  id: string;
  created_at: number;
  updated_at: number;
  status: string;
  error: string | null;
  config: Config;
  items: JobItem[];
}

export interface Word {
  start: number;
  end: number;
  text: string;
  probability?: number | null;
}

export interface Cue {
  id: number;
  start: number;
  end: number;
  text: string;
  words: Word[];
}

export interface CueResponse {
  item: JobItem;
  config: Config;
  cues: Cue[];
}
