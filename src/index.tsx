import {
  ButtonItem,
  ConfirmModal,
  DropdownItem,
  PanelSection,
  PanelSectionRow,
  SliderField,
  showModal,
  staticClasses,
} from "@decky/ui";
import { callable, definePlugin, toaster } from "@decky/api";
import { useEffect, useRef, useState } from "react";

const PLUGIN_NAME = "Vibration Tuner";
const PLUGIN_VERSION = "0.1";
const SAVE_DELAY_MS = 400;

type Mode = "tone" | "sweep" | "pulse" | "rumble";
type Side = "both" | "left" | "right";

interface Settings {
  mode: Mode;
  side: Side;
  duration_ms: number;
  gain_db: number;
  freq: number;
  lfo_freq: number;
  lfo_depth: number;
  sweep_start: number;
  sweep_end: number;
  on_us: number;
  off_us: number;
  rumble_low: number;
  rumble_high: number;
}

const DEFAULTS: Settings = {
  mode: "tone",
  side: "both",
  duration_ms: 1500,
  gain_db: 0,
  freq: 150,
  lfo_freq: 0,
  lfo_depth: 0,
  sweep_start: 40,
  sweep_end: 400,
  on_us: 4000,
  off_us: 4000,
  rumble_low: 100,
  rumble_high: 100,
};

const loadSettings = callable<[], Partial<Settings>>("load_settings");
const saveSettings = callable<[Settings], void>("save_settings");
const play = callable<[Settings], { ok: boolean; error?: string }>("play");
const stop = callable<[], void>("stop");
const readLog = callable<[number], { path: string; content: string }>("read_log");

function showError(error: unknown) {
  toaster.toast({ title: PLUGIN_NAME, body: error instanceof Error ? error.message : String(error) });
}

const MODES: { data: Mode; label: string }[] = [
  { data: "tone", label: "Tone" },
  { data: "sweep", label: "Sweep" },
  { data: "pulse", label: "Pulse" },
  { data: "rumble", label: "Game rumble" },
];

const SIDES: { data: Side; label: string }[] = [
  { data: "both", label: "Both" },
  { data: "left", label: "Left" },
  { data: "right", label: "Right" },
];

function Content() {
  const [s, setS] = useState<Settings>(DEFAULTS);
  const [loaded, setLoaded] = useState(false);
  const unsaved = useRef<Settings | null>(null);
  const saveTimer = useRef<number | undefined>(undefined);

  const flushSave = () => {
    window.clearTimeout(saveTimer.current);
    if (unsaved.current) {
      saveSettings(unsaved.current).catch((error) => showError(error));
      unsaved.current = null;
    }
  };

  useEffect(() => {
    loadSettings()
      .then((saved) => setS({ ...DEFAULTS, ...saved }))
      .finally(() => setLoaded(true))
      .catch((error) => showError(error));
    return flushSave;
  }, []);

  const set = <K extends keyof Settings>(key: K, value: Settings[K]) =>
    setS((prev) => {
      const next = { ...prev, [key]: value };
      unsaved.current = next;
      window.clearTimeout(saveTimer.current);
      saveTimer.current = window.setTimeout(flushSave, SAVE_DELAY_MS);
      return next;
    });

  const onPlay = async () => {
    try {
      flushSave();
      const result = await play(s);
      if (!result.ok) {
        showError(result.error ?? "Play failed");
      }
    } catch (error) {
      showError(error);
    }
  };

  const onStop = async () => {
    try {
      await stop();
    } catch (error) {
      showError(error);
    }
  };

  const viewLog = async () => {
    try {
      const log = await readLog(300);
      showModal(
        <ConfirmModal
          bAlertDialog
          strTitle="Plugin log (latest lines)"
          strOKButtonText="Close"
          strDescription={
            <div>
              <div style={{ fontSize: "0.8em", opacity: 0.7, overflowWrap: "anywhere" }}>{log.path}</div>
              <pre
                style={{
                  maxHeight: "50vh",
                  overflow: "auto",
                  fontSize: "0.7em",
                  whiteSpace: "pre-wrap",
                  overflowWrap: "anywhere",
                }}
              >
                {log.content || "The log is empty."}
              </pre>
            </div>
          }
        />,
      );
    } catch (error) {
      showError(error);
    }
  };

  const slider = (key: keyof Settings, label: string, min: number, max: number, step: number, unit: string) => (
    <PanelSectionRow key={key}>
      <SliderField
        label={label}
        value={s[key] as number}
        min={min}
        max={max}
        step={step}
        showValue
        valueSuffix={unit}
        editableValue
        onChange={(value: number) => set(key, value as never)}
      />
    </PanelSectionRow>
  );

  const pulseHz = Math.round(1_000_000 / Math.max(s.on_us + s.off_us, 1));

  return (
    <>
      <PanelSection>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={onPlay}>
            Play
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={onStop}>
            Stop
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={viewLog}>
            View log
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>
      {loaded && (
        <PanelSection title="Signal">
          <PanelSectionRow>
            <DropdownItem
              label="Mode"
              rgOptions={MODES}
              selectedOption={s.mode}
              onChange={(option) => set("mode", option.data as Mode)}
            />
          </PanelSectionRow>
          {s.mode !== "rumble" && (
            <PanelSectionRow>
              <DropdownItem
                label="Side"
                rgOptions={SIDES}
                selectedOption={s.side}
                onChange={(option) => set("side", option.data as Side)}
              />
            </PanelSectionRow>
          )}
          {slider("duration_ms", "Duration", 100, 10000, 100, " ms")}
          {s.mode !== "pulse" && slider("gain_db", "Gain", -24, 24, 1, " dB")}
          {s.mode === "tone" && [
            slider("freq", "Frequency", 10, 1000, 5, " Hz"),
            slider("lfo_freq", "LFO frequency", 0, 100, 1, " Hz"),
            slider("lfo_depth", "LFO depth", 0, 255, 1, ""),
          ]}
          {s.mode === "sweep" && [
            slider("sweep_start", "Start frequency", 10, 1000, 5, " Hz"),
            slider("sweep_end", "End frequency", 10, 1000, 5, " Hz"),
          ]}
          {s.mode === "pulse" && [
            slider("on_us", "On time", 100, 30000, 100, " µs"),
            slider("off_us", "Off time", 100, 30000, 100, " µs"),
            <PanelSectionRow key="pulseHz">
              <div style={{ fontSize: "0.85em", opacity: 0.8 }}>≈ {pulseHz} Hz</div>
            </PanelSectionRow>,
          ]}
          {s.mode === "rumble" && [
            slider("rumble_low", "Left motor", 0, 100, 1, "%"),
            slider("rumble_high", "Right motor", 0, 100, 1, "%"),
          ]}
        </PanelSection>
      )}
    </>
  );
}

export default definePlugin(() => ({
  name: PLUGIN_NAME,
  titleView: (
    <div className={staticClasses.Title}>
      {PLUGIN_NAME} <span style={{ fontSize: "0.7em", opacity: 0.7 }}>{PLUGIN_VERSION}</span>
    </div>
  ),
  content: <Content />,
  icon: <span aria-hidden="true">VT</span>,
  onDismount: () => {
    stop().catch(() => undefined);
  },
}));
