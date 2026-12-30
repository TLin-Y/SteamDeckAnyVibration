import { useEffect, useState } from "react";
import { getFeatures, loadSettings, saveSettings } from "./callables";
import { attempt, showError } from "./toasts";
import type { ExternalPad, Features, PadSettings, Settings } from "./types";

const SAVE_DELAY_MS = 400;

export const DEFAULTS: Settings = {
  enhance: false,
  stock_freq: true,
  freq: 125,
  gain_db: 12,
  advanced: false,
  mode: "tone",
  side: "both",
  duration_ms: 1500,
  lfo_freq: 0,
  lfo_depth: 0,
  sweep_start: 40,
  sweep_end: 400,
  on_us: 4000,
  off_us: 4000,
  rumble_low: 100,
  rumble_high: 100,
  pads: {},
};

// Kept outside React so a reopened panel shows the latest values at once.
let current: Settings | null = null;
let unsaved = false;
let saveTimer: number | undefined;

export function flushSettings() {
  window.clearTimeout(saveTimer);
  if (unsaved && current) {
    unsaved = false;
    const values = current;
    void attempt(() => saveSettings(values), "Could not save the settings");
  }
}

const ALL_FEATURES: Features = { tone: true, motion: true, error: null };

export function useFeatures(): Features | null {
  const [features, setFeatures] = useState<Features | null>(null);
  useEffect(() => {
    getFeatures()
      .then(setFeatures)
      .catch(() => setFeatures(ALL_FEATURES));
  }, []);
  return features;
}

export type UpdateSettings = (patch: Partial<Settings>, saveNow?: boolean) => void;

const PAD_DEFAULTS: PadSettings = { enhance: false, gain_db: 0 };

export function padView(settings: Settings, update: UpdateSettings, pad: ExternalPad): [Settings, UpdateSettings] {
  const own = { ...PAD_DEFAULTS, ...settings.pads[pad.key] };
  const updatePad: UpdateSettings = ({ enhance, gain_db, ...shared }, saveNow) =>
    update(
      {
        ...shared,
        pads: {
          ...settings.pads,
          [pad.key]: { enhance: enhance ?? own.enhance, gain_db: gain_db ?? own.gain_db },
        },
      },
      saveNow,
    );
  return [{ ...settings, ...own }, updatePad];
}

export function useSettings(): [Settings | null, UpdateSettings] {
  const [settings, setSettings] = useState<Settings | null>(current);

  useEffect(() => {
    if (!current) {
      loadSettings()
        .then((saved) => {
          current = { ...DEFAULTS, ...saved };
        })
        .catch((error) => {
          current = { ...DEFAULTS };
          showError(error);
        })
        .finally(() => setSettings(current));
    }
    return flushSettings;
  }, []);

  const update: UpdateSettings = (patch, saveNow = false) => {
    current = { ...(current ?? DEFAULTS), ...patch };
    unsaved = true;
    window.clearTimeout(saveTimer);
    saveTimer = window.setTimeout(flushSettings, SAVE_DELAY_MS);
    setSettings(current);
    if (saveNow) {
      flushSettings();
    }
  };

  return [settings, update];
}
