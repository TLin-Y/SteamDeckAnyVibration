import { ButtonItem, DropdownItem, PanelSection, PanelSectionRow } from "@decky/ui";
import { useEffect, useState } from "react";
import { clipList, replayClip, saveClip } from "../../services/callables";
import { attempt, showError, showInfo } from "../../services/toasts";
import type { ClipInfo, ReplayMode, ReplayResult } from "../../services/types";

const MODES: { mode: ReplayMode; label: string }[] = [
  { mode: "stock", label: "Replay stock (Steam only)" },
  { mode: "enhanced", label: "Replay enhanced (AnyVibration)" },
];

function formatScore(result: ReplayResult) {
  return result.measured
    ? `Measured: average ${result.measured.average_db} dB, peak ${result.measured.peak_db} dB`
    : "Played. Turn on Measure vibration to get a score.";
}

export function ReplaySection() {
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
    setPlaying(mode);
    const result = await attempt(() => replayClip(mode, selected), "Replay failed");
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
          description={clips.length ? undefined : "Play a game that rumbles, then save its last 10 s here."}
          rgOptions={clips.map((c, i) => ({ data: i, label: `${c.game}, ${c.saved.slice(5)} (${c.duration_s} s)` }))}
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
          Save last 10 s of game rumble
        </ButtonItem>
      </PanelSectionRow>
      {MODES.map(({ mode, label }) => (
        <PanelSectionRow key={mode}>
          <ButtonItem
            layout="below"
            onClick={() => replay(mode)}
            disabled={!clips.length || playing !== null}
            description={scores[mode] ? formatScore(scores[mode]) : undefined}
          >
            {playing === mode ? "Playing..." : label}
          </ButtonItem>
        </PanelSectionRow>
      ))}
    </PanelSection>
  );
}
