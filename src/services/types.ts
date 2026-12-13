export type Mode = "tone" | "sweep" | "pulse" | "rumble";
export type Side = "both" | "left" | "right";
export type ReplayMode = "stock" | "enhanced";
export type LogKind = "plugin" | "system" | "capture";

export interface Settings {
  enhance: boolean;
  stock_freq: boolean;
  freq: number;
  gain_db: number;
  advanced: boolean;
  mode: Mode;
  side: Side;
  duration_ms: number;
  lfo_freq: number;
  lfo_depth: number;
  sweep_start: number;
  sweep_end: number;
  on_us: number;
  off_us: number;
  rumble_low: number;
  rumble_high: number;
}

export type Result = { ok: boolean; error?: string };

/** [monotonic time, series (0 game, 1 plugin, 2 measured), side, dB or null for off] */
export type TimelinePoint = [number, number, number, number | null];

export interface Timeline {
  now: number;
  points: TimelinePoint[];
  measuring: boolean;
  error: string | null;
}

export interface ClipInfo {
  saved: string;
  game: string;
  commands: number;
  duration_s: number;
}

export interface ReplayResult extends Result {
  measured?: { average_db: number; peak_db: number } | null;
}

export interface CaptureStats {
  wall_s: number;
  cpu_s: number;
  cpu_percent: number;
  rss_mb: number;
  game_rumbles: number;
  lag_last_ms: number;
  lag_avg_ms: number;
  lag_max_ms: number;
}

export interface FinderStatus {
  state: "idle" | "running" | "done" | "cancelled" | "error";
  done?: number;
  total?: number;
  frequency?: number | null;
  results?: [number, number][];
  best?: number | null;
  error?: string | null;
}

export interface LogText {
  path: string;
  content: string;
}
