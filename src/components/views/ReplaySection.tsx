import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow } from "@decky/ui";
import { useEffect, useState } from "react";
import { clipList, replayClip, saveClip } from "../../services/callables";
import { flushSettings } from "../../services/settings";
import { attempt, showError, showInfo } from "../../services/toasts";
import type { ClipInfo, ReplayMode, ReplayResult } from "../../services/types";

const MODES: { mode: ReplayMode; label: string }[] = [
  { mode: "stock", label: "Replay stock" },
  { mode: "enhanced", label: "Replay enhanced" },
];

// Steam names in a collection end with "[Collection name]"; the game name alone fits the dropdown.
function clipLabel(clip: ClipInfo) {
  const today = new Date().toLocaleDateString("sv");
  const [day, time] = clip.saved.split(" ");
  return `${clip.game.replace(/\s*\[.*\]$/, "")}, ${day === today ? time : `${day.slice(5)} ${time}`}`;
}

function formatScore(result: ReplayResult, canMeasure: boolean) {
  return result.measured
    ? `Measured: average ${result.measured.average_db} dB, peak ${result.measured.peak_db} dB`
    : canMeasure
      ? "Played. Turn on Measure vibration to get a score."
      : "Played.";
}

export function ReplaySection({ canMeasure, pad }: { canMeasure: boolean; pad: number }) {
  const [clips, setClips] = useState<ClipInfo[]>([]);
  const [selected, setSelected] = useState(0);
  const [playing, setPlaying] = useState<ReplayMode | null>(null);
  const [scores, setScores] = useState<Partial<Record<ReplayMode, ReplayResult>>>({});

  useEffect(() => {
    clipList().then(setClips).catch(showError);
  }, []);

  const save = async () => {
    const result = await attempt(saveClip, "Could not save the clip");
    if (result?.clips) {
      setClips(result.clips);
      setSelected(0);
      setScores({});
      const newest = result.clips[0];
      showInfo(`Clip saved: ${newest.game}, ${newest.duration_s} s, ${newest.commands} rumble commands`);
    }
  };

  const replay = async (mode: ReplayMode) => {
    flushSettings();
    setPlaying(mode);
    const result = await attempt(() => replayClip(mode, selected, pad), "Replay failed");
    if (result) {
      setScores((previous) => ({ ...previous, [mode]: result }));
    }
    setPlaying(null);
  };

  return (
    <PanelSection title="Replay">
      <PanelSectionRow>
        <DropdownItem
          label="Replay clip"
          layout="below"
          description={clips.length ? undefined : "Play a game that rumbles, then save its last 10 s here."}
          rgOptions={clips.map((c, i) => ({ data: i, label: clipLabel(c) }))}
          selectedOption={selected}
          disabled={!clips.length}
          onChange={(option) => {
            setSelected(option.data as number);
            setScores({});
          }}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        <ButtonItem layout="below" onClick={save} disabled={playing !== null}>
          Save last 10 s
        </ButtonItem>
      </PanelSectionRow>
      {MODES.map(({ mode, label }) => (
        <PanelSectionRow key={mode}>
          <ButtonItem
            layout="below"
            onClick={() => replay(mode)}
            disabled={!clips.length || playing !== null}
            description={scores[mode] ? formatScore(scores[mode], canMeasure) : undefined}
          >
            {playing === mode ? "Playing..." : label}
          </ButtonItem>
        </PanelSectionRow>
      ))}
    </PanelSection>
  );
}
