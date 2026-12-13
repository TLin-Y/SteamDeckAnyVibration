import { callable } from "@decky/api";
import type {
  CaptureStats,
  ClipInfo,
  FinderStatus,
  LogText,
  ReplayMode,
  ReplayResult,
  Result,
  Settings,
  Timeline,
} from "./types";

// Must match "name" in plugin.json and PLUGIN_NAME in helper/__init__.py.
export const PLUGIN_NAME = "AnyVibration";
export const PLUGIN_VERSION = "1.0";

export const loadSettings = callable<[], Partial<Settings>>("load_settings");
export const saveSettings = callable<[Settings], Result>("save_settings");

export const play = callable<[Settings], Result>("play");
export const stop = callable<[], void>("stop");

export const setMeasure = callable<[boolean], { running: boolean; error: string | null }>("set_measure");
export const getTimeline = callable<[number], Timeline>("get_timeline");
export const exportTimeline = callable<[], { path: string }>("export_timeline");

export const startCapture = callable<[], Result>("start_capture");
export const stopCapture = callable<[], void>("stop_capture");
export const captureStatus = callable<[], { running: boolean; error: string | null; stats: CaptureStats | null }>(
  "capture_status",
);

export const readLog = callable<[number, "plugin" | "capture"], LogText>("read_log");
export const readSystemLog = callable<[number], LogText>("read_system_log");

export const saveClip = callable<[], Result & { clips?: ClipInfo[] }>("save_clip");
export const clipList = callable<[], ClipInfo[]>("clip_list");
export const replayClip = callable<[ReplayMode, number], ReplayResult>("replay_clip");

export const startFindFrequency = callable<[], Result>("start_find_frequency");
export const findStatus = callable<[], FinderStatus>("find_status");
export const cancelFindFrequency = callable<[], void>("cancel_find_frequency");
