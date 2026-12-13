import {
  ButtonItem,
  ConfirmModal,
  DialogButton,
  DropdownItem,
  Field,
  Focusable,
  PanelSection,
  PanelSectionRow,
  SliderField,
  ToggleField,
  showModal,
  staticClasses,
} from "@decky/ui";
import { callable, definePlugin, toaster } from "@decky/api";
import { useEffect, useState } from "react";
import { MdVibration } from "react-icons/md";
import { TimelineChart, type TimelinePoint } from "./TimelineChart";
import { startFindFrequency } from "./FindFrequency";

const PLUGIN_NAME = "AnyVibration";
const PLUGIN_VERSION = "0.1";
const SAVE_DELAY_MS = 400;

type Mode = "tone" | "sweep" | "pulse" | "rumble";
type Side = "both" | "left" | "right";
type Enhance = "off" | "tone";

interface Slot {
  freq: number;
  gain_db: number;
  lfo_freq: number;
  lfo_depth: number;
}

const SLOT_INDEXES = [0, 1, 2];
const SLOT_BUTTON = { minWidth: 0, padding: "6px 12px" };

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
  enhance: Enhance;
  advanced: boolean;
  slots: (Slot | null)[];
}

const DEFAULTS: Settings = {
  mode: "tone",
  side: "both",
  duration_ms: 1500,
  gain_db: 0,
  freq: 130,
  lfo_freq: 0,
  lfo_depth: 0,
  sweep_start: 40,
  sweep_end: 400,
  on_us: 4000,
  off_us: 4000,
  rumble_low: 100,
  rumble_high: 100,
  enhance: "off",
  advanced: false,
  slots: [null, null, null],
};

const loadSettings = callable<[], Partial<Settings>>("load_settings");
const saveSettings = callable<[Settings], { ok: boolean; error?: string }>("save_settings");
const play = callable<[Settings], { ok: boolean; error?: string }>("play");
const stop = callable<[], void>("stop");
const readLog = callable<[number, string], { path: string; content: string }>("read_log");
const readSystemLog = callable<[number], { path: string; content: string }>("read_system_log");
const getTimeline = callable<[number], { now: number; points: TimelinePoint[]; measuring: boolean; error: string | null }>(
  "get_timeline",
);
const setMeasure = callable<[boolean], { running: boolean; error: string | null }>("set_measure");
const exportTimeline = callable<[], { path: string }>("export_timeline");

type ReplayMode = "stock" | "enhanced";

interface ClipInfo {
  saved: string;
  game: string;
  commands: number;
  duration_s: number;
}

interface ReplayResult {
  ok: boolean;
  error?: string;
  duration_s?: number;
  measured?: { average_db: number; peak_db: number; points: number } | null;
}

const saveClip = callable<[], { ok: boolean; error?: string; clips: ClipInfo[] }>("save_clip");
const clipList = callable<[], ClipInfo[]>("clip_list");
const replayClip = callable<[ReplayMode, number], ReplayResult>("replay_clip");

function formatScore(result: ReplayResult) {
  return result.measured
    ? `Measured: average ${result.measured.average_db} dB, peak ${result.measured.peak_db} dB`
    : "Played. Turn on Measure vibration to get a score.";
}

const LOG_TITLES = {
  plugin: "Plugin log (latest lines)",
  system: "System log (this boot)",
  capture: "Rumble capture (latest lines)",
};
const startCapture = callable<[boolean], { ok: boolean; error?: string }>("start_capture");
const stopCapture = callable<[], void>("stop_capture");
interface CaptureStats {
  wall_s: number;
  cpu_s: number;
  cpu_percent: number;
  rss_mb: number;
  game_rumbles: number;
  lag_last_ms: number;
  lag_avg_ms: number;
  lag_max_ms: number;
}

const captureStatus = callable<[], { running: boolean; error: string | null; stats: CaptureStats | null }>(
  "capture_status",
);

function formatStats(s: CaptureStats) {
  return [
    `Running ${s.wall_s} s | CPU ${s.cpu_s} s (${s.cpu_percent}%) | memory ${s.rss_mb} MB`,
    `Game rumbles ${s.game_rumbles} | lag last ${s.lag_last_ms} ms, avg ${s.lag_avg_ms} ms, max ${s.lag_max_ms} ms`,
  ].join("\n");
}

function showGuide() {
  showModal(
    <ConfirmModal
      bAlertDialog
      strTitle="AnyVibration guide"
      strOKButtonText="Close"
      strDescription={
        <div style={{ fontSize: "0.9em", lineHeight: 1.4 }}>
          <p style={{ margin: "0 0 0.4em" }}>
            <b>Find your motor's strongest frequency</b>
          </p>
          <p style={{ margin: "0 0 0.4em" }}>
            Easiest: press Find best frequency with the Deck flat on a desk. It measures every frequency and suggests
            the strongest; then try 5 Hz either side by hand. To do it by hand instead:
          </p>
          <ol style={{ margin: "0 0 0.8em", paddingLeft: "1.4em" }}>
            <li>Turn on Enhance vibration signal and Measure vibration.</li>
            <li>Move the cursor onto the Frequency slider and press X to feel the vibration.</li>
            <li>Press the D-pad right (or left) to change the frequency by 5 Hz, then press X again.</li>
            <li>
              Repeat until you find the strongest vibration, and stay there. The highest green line in the chart is
              the strongest; compare with the Deck held the same way each time.
            </li>
            <li>Raise Gain a few dB at a time if you want it stronger.</li>
          </ol>
          <p style={{ margin: "0 0 0.4em" }}>
            <b>What it changes</b>
          </p>
          <p style={{ margin: 0 }}>
            AnyVibration is software signal post-processing. When a game rumbles, it plays that rumble at your
            frequency and gain, following the game's strength. It does not change Steam's trackpad haptics, the
            controller firmware or the hardware: the motor's real electrical range and maximum strength stay the same.
          </p>
        </div>
      }
    />,
  );
}

function showInfo(body: string) {
  toaster.toast({ title: PLUGIN_NAME, body });
}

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

let current: Settings | null = null;
let unsaved = false;
let saveTimer: number | undefined;

function flushSave() {
  window.clearTimeout(saveTimer);
  if (unsaved && current) {
    unsaved = false;
    saveSettings(current)
      .then((result) => {
        if (!result.ok) {
          showError(result.error ?? "Could not apply settings");
        }
      })
      .catch((error) => showError(error));
  }
}

function Content() {
  const [s, setS] = useState<Settings | null>(current);
  const [capturing, setCapturing] = useState(false);
  const [measuring, setMeasuring] = useState(false);
  const [clips, setClips] = useState<ClipInfo[]>([]);
  const [selectedClip, setSelectedClip] = useState(0);
  const [replaying, setReplaying] = useState<ReplayMode | null>(null);
  const [scores, setScores] = useState<Partial<Record<ReplayMode, ReplayResult>>>({});

  useEffect(() => {
    clipList()
      .then(setClips)
      .catch((error) => showError(error));
  }, []);

  useEffect(() => {
    getTimeline(0)
      .then((result) => setMeasuring(result.measuring))
      .catch((error) => showError(error));
  }, []);

  useEffect(() => {
    captureStatus()
      .then((status) => {
        setCapturing(status.running);
        if (status.error) {
          showError(status.error);
        }
      })
      .catch((error) => showError(error));
  }, []);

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
        .finally(() => setS(current));
    }
    return flushSave;
  }, []);

  if (!s) {
    return null;
  }

  const update = (patch: Partial<Settings>) => {
    current = { ...(current ?? s), ...patch };
    unsaved = true;
    window.clearTimeout(saveTimer);
    saveTimer = window.setTimeout(flushSave, SAVE_DELAY_MS);
    setS(current);
  };

  const set = <K extends keyof Settings>(key: K, value: Settings[K]) => update({ [key]: value } as Partial<Settings>);

  const saveSlot = (i: number) => {
    const slots = [...s.slots];
    slots[i] = { freq: s.freq, gain_db: s.gain_db, lfo_freq: s.lfo_freq, lfo_depth: s.lfo_depth };
    update({ slots });
    flushSave();
    showInfo(`Saved to slot ${i + 1}: ${s.freq} Hz, ${s.gain_db} dB`);
  };

  const loadSlot = (i: number) => {
    const slot = s.slots[i];
    if (slot) {
      update(slot);
      flushSave();
      showInfo(`Loaded slot ${i + 1}: ${slot.freq} Hz, ${slot.gain_db} dB`);
    }
  };

  const onPlay = async () => {
    try {
      flushSave();
      const result = await play(s.advanced ? s : { ...s, mode: "tone", side: "both" });
      if (!result.ok) {
        showError(result.error ?? "Play failed");
      }
    } catch (error) {
      showError(error);
    }
  };

  const onSaveClip = async () => {
    try {
      const result = await saveClip();
      if (!result.ok) {
        showError(result.error ?? "Could not save the clip");
        return;
      }
      setClips(result.clips);
      setSelectedClip(0);
      setScores({});
      const newest = result.clips[0];
      showInfo(`Clip saved: ${newest.game}, ${newest.duration_s} s, ${newest.commands} rumble commands`);
    } catch (error) {
      showError(error);
    }
  };

  const onReplay = async (mode: ReplayMode) => {
    setReplaying(mode);
    try {
      const result = await replayClip(mode, selectedClip);
      if (!result.ok) {
        showError(result.error ?? "Replay failed");
      } else {
        setScores((prev) => ({ ...prev, [mode]: result }));
      }
    } catch (error) {
      showError(error);
    } finally {
      setReplaying(null);
    }
  };

  const toggleMeasure = async (enabled: boolean) => {
    try {
      const result = await setMeasure(enabled);
      setMeasuring(result.running);
      if (result.error) {
        showError(result.error);
      }
    } catch (error) {
      showError(error);
    }
  };

  const onExportTimeline = async () => {
    try {
      showInfo(`Timeline saved: ${(await exportTimeline()).path}`);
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

  const toggleCapture = async (enabled: boolean) => {
    try {
      if (enabled) {
        const result = await startCapture(false);
        if (!result.ok) {
          showError(result.error ?? "Capture failed");
        }
      } else {
        await stopCapture();
      }
      setCapturing((await captureStatus()).running);
    } catch (error) {
      showError(error);
    }
  };

  const viewLog = async (which: keyof typeof LOG_TITLES) => {
    try {
      const log = which === "system" ? await readSystemLog(150) : await readLog(300, which);
      if (which === "capture") {
        const { stats } = await captureStatus();
        if (stats) {
          log.content = formatStats(stats) + "\n\n" + log.content;
        }
      }
      showModal(
        <ConfirmModal
          bAlertDialog
          strTitle={LOG_TITLES[which]}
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
    <Focusable onSecondaryButton={onPlay} onSecondaryActionDescription="Play">
      <PanelSection>
        <PanelSectionRow>
          <ToggleField
            label="Enhance vibration signal"
            checked={s.enhance === "tone"}
            onChange={(enabled: boolean) => {
              set("enhance", enabled ? "tone" : "off");
              flushSave();
            }}
          />
        </PanelSectionRow>
        {slider("freq", "Frequency", 10, 1000, 5, " Hz")}
        {slider("gain_db", "Gain", -24, 24, 1, " dB")}
        <PanelSectionRow>
          <ButtonItem
            layout="below"
            onClick={() =>
              startFindFrequency((hz) => {
                set("freq", hz);
                flushSave();
                showInfo(`Frequency set to ${hz} Hz`);
              }, showError)
            }
          >
            Find best frequency
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField
            label="Measure vibration"
            description="Shows how strongly the Deck vibrates (green line), using the motion sensor."
            checked={measuring}
            onChange={toggleMeasure}
          />
        </PanelSectionRow>
        {(measuring || s.advanced) && (
          <PanelSectionRow>
            <TimelineChart fetch={getTimeline} />
          </PanelSectionRow>
        )}
        <PanelSectionRow>
          <DropdownItem
            label="Replay clip"
            description={clips.length ? undefined : "Play a game that rumbles, then save its last 10 s here."}
            rgOptions={clips.map((c, i) => ({ data: i, label: `${c.game}, ${c.saved.slice(5)} (${c.duration_s} s)` }))}
            selectedOption={selectedClip}
            disabled={!clips.length}
            onChange={(option) => {
              setSelectedClip(option.data as number);
              setScores({});
            }}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={onSaveClip} disabled={replaying !== null}>
            Save last 10 s of game rumble
          </ButtonItem>
        </PanelSectionRow>
        {(["stock", "enhanced"] as const).map((mode) => (
          <PanelSectionRow key={mode}>
            <ButtonItem
              layout="below"
              onClick={() => onReplay(mode)}
              disabled={!clips.length || replaying !== null}
              description={scores[mode] ? formatScore(scores[mode]) : undefined}
            >
              {replaying === mode ? "Playing..." : mode === "stock" ? "Replay stock (Steam only)" : "Replay enhanced (AnyVibration)"}
            </ButtonItem>
          </PanelSectionRow>
        ))}
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={showGuide}>
            Guide
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField label="Advanced mode" checked={s.advanced} onChange={(enabled: boolean) => set("advanced", enabled)} />
        </PanelSectionRow>
      </PanelSection>
      {s.advanced && (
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
              <ButtonItem layout="below" onClick={() => viewLog("plugin")}>
                View log
              </ButtonItem>
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem layout="below" onClick={() => viewLog("system")}>
                View system log
              </ButtonItem>
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem layout="below" onClick={onExportTimeline}>
                Save timeline now (CSV)
              </ButtonItem>
            </PanelSectionRow>
          </PanelSection>
          <PanelSection title="Saved settings">
            {SLOT_INDEXES.map((i) => {
              const slot = s.slots[i];
              return (
                <PanelSectionRow key={i}>
                  <Field
                    label={`Slot ${i + 1}`}
                    description={slot ? `${slot.freq} Hz, ${slot.gain_db} dB${slot.lfo_depth ? `, LFO ${slot.lfo_freq} Hz` : ""}` : "Empty"}
                    childrenLayout="inline"
                    childrenContainerWidth="min"
                  >
                    <Focusable style={{ display: "flex", gap: "6px" }}>
                      <DialogButton style={SLOT_BUTTON} disabled={!slot} onClick={() => loadSlot(i)}>
                        Load
                      </DialogButton>
                      <DialogButton style={SLOT_BUTTON} onClick={() => saveSlot(i)}>
                        Save
                      </DialogButton>
                    </Focusable>
                  </Field>
                </PanelSectionRow>
              );
            })}
          </PanelSection>
          <PanelSection title="Test signal">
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
            {s.mode === "tone" && [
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
          <PanelSection title="Game rumble capture">
            <PanelSectionRow>
              <ToggleField label="Capture game rumble" checked={capturing} onChange={toggleCapture} />
            </PanelSectionRow>
            <PanelSectionRow>
              <ButtonItem layout="below" onClick={() => viewLog("capture")}>
                View capture
              </ButtonItem>
            </PanelSectionRow>
          </PanelSection>
        </>
      )}
    </Focusable>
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
  icon: <MdVibration />,
  onDismount: () => {
    stop().catch(() => undefined);
  },
}));
