import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { useEffect, useState } from "react";
import { showLog } from "../modals/LogModal";
import { captureStatus, exportTimeline, startCapture, stop, stopCapture } from "../../services/callables";
import type { UpdateSettings } from "../../services/settings";
import { attempt, showError, showInfo } from "../../services/toasts";
import type { Mode, Settings, Side } from "../../services/types";
import { SettingSlider } from "./SettingSlider";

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

function Button({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <PanelSectionRow>
      <ButtonItem layout="below" onClick={onClick}>
        {label}
      </ButtonItem>
    </PanelSectionRow>
  );
}

function LogsSection() {
  const [capturing, setCapturing] = useState(false);

  useEffect(() => {
    captureStatus()
      .then((status) => {
        setCapturing(status.running);
        if (status.error) {
          showError(status.error);
        }
      })
      .catch(showError);
  }, []);

  const toggleCapture = async (enabled: boolean) => {
    await attempt<unknown>(enabled ? startCapture : stopCapture, "Capture failed");
    const status = await attempt(captureStatus);
    setCapturing(status?.running ?? false);
  };

  const saveTimeline = async () => {
    const result = await attempt(exportTimeline);
    if (result) {
      showInfo(`Timeline saved: ${result.path}`);
    }
  };

  return (
    <PanelSection title="Logs">
      <Button label="View log" onClick={() => showLog("plugin")} />
      <Button label="View system log" onClick={() => showLog("system")} />
      <Button label="Save timeline now (CSV)" onClick={saveTimeline} />
      <PanelSectionRow>
        <ToggleField label="Capture game rumble" checked={capturing} onChange={toggleCapture} />
      </PanelSectionRow>
      <Button label="View capture" onClick={() => showLog("capture")} />
    </PanelSection>
  );
}

type Props = { settings: Settings; update: UpdateSettings; onPlay: () => void; tone: boolean };

function TestSignalSection({ settings, update, onPlay, tone }: Props) {
  const s: Settings = tone ? settings : { ...settings, mode: "rumble" };
  const slider = { settings: s, update };
  const pulseHz = Math.round(1_000_000 / Math.max(s.on_us + s.off_us, 1));
  return (
    <PanelSection title="Test signal">
      <Button label="Play" onClick={onPlay} />
      <Button label="Stop" onClick={() => attempt(stop)} />
      {tone && (
        <PanelSectionRow>
          <DropdownItem label="Mode" rgOptions={MODES} selectedOption={s.mode} onChange={(o) => update({ mode: o.data as Mode })} />
        </PanelSectionRow>
      )}
      {s.mode !== "rumble" && (
        <PanelSectionRow>
          <DropdownItem label="Side" rgOptions={SIDES} selectedOption={s.side} onChange={(o) => update({ side: o.data as Side })} />
        </PanelSectionRow>
      )}
      <SettingSlider {...slider} name="duration_ms" label="Duration" min={100} max={10000} step={100} unit=" ms" />
      {s.mode === "tone" && (
        <>
          <SettingSlider {...slider} name="lfo_freq" label="LFO frequency" min={0} max={100} step={1} unit=" Hz" />
          <SettingSlider {...slider} name="lfo_depth" label="LFO depth" min={0} max={255} step={1} unit="" />
        </>
      )}
      {s.mode === "sweep" && (
        <>
          <SettingSlider {...slider} name="sweep_start" label="Start frequency" min={10} max={1000} step={5} unit=" Hz" />
          <SettingSlider {...slider} name="sweep_end" label="End frequency" min={10} max={1000} step={5} unit=" Hz" />
        </>
      )}
      {s.mode === "pulse" && (
        <>
          <SettingSlider {...slider} name="on_us" label="On time" min={100} max={30000} step={100} unit=" µs" />
          <SettingSlider {...slider} name="off_us" label="Off time" min={100} max={30000} step={100} unit=" µs" />
          <PanelSectionRow>
            <div style={{ fontSize: "0.85em", opacity: 0.8 }}>≈ {pulseHz} Hz</div>
          </PanelSectionRow>
        </>
      )}
      {s.mode === "rumble" && (
        <>
          <SettingSlider {...slider} name="rumble_low" label="Left motor" min={0} max={100} step={1} unit="%" />
          <SettingSlider {...slider} name="rumble_high" label="Right motor" min={0} max={100} step={1} unit="%" />
        </>
      )}
    </PanelSection>
  );
}

export function AdvancedSection(props: Props) {
  return (
    <>
      <LogsSection />
      <TestSignalSection {...props} />
    </>
  );
}
