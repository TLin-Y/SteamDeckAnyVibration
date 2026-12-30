import { ButtonItem, DropdownItem, Field, Focusable, PanelSection, PanelSectionRow, staticClasses, ToggleField } from "@decky/ui";
import { definePlugin } from "@decky/api";
import { useState } from "react";
import { MdVibration } from "react-icons/md";
import { showGuide } from "./components/modals/GuideModal";
import { AdvancedSection } from "./components/views/AdvancedSection";
import { MeasureSection } from "./components/views/MeasureSection";
import { ReplaySection } from "./components/views/ReplaySection";
import { TuningSection } from "./components/views/TuningSection";
import { BUILT_IN, play, PLUGIN_NAME, PLUGIN_VERSION, stop } from "./services/callables";
import { useExternalPads, watchControllers } from "./services/controllers";
import { flushSettings, padView, useFeatures, useSettings } from "./services/settings";
import { attempt } from "./services/toasts";
import type { Features, Settings } from "./services/types";

const PAD_FEATURES: Features = { tone: false, motion: false, error: null };

const BUILT_IN_ID = "built-in";

// Kept outside React so a reopened panel shows the same controller, also after it was disconnected for a while.
let lastChosen: string | null = null;

function Content() {
  const [saved, updateSaved] = useSettings();
  const builtInFeatures = useFeatures();
  const { pads, silent } = useExternalPads();
  const [chosen, setChosen] = useState(lastChosen);
  if (!saved || !builtInFeatures) {
    return null;
  }

  // With a single external controller there is nothing to choose: it is the one in use.
  const pad = pads.length > 1 && chosen === BUILT_IN_ID ? undefined : (pads.find((p) => p.id === chosen) ?? pads[0]);
  const target = pad?.index ?? BUILT_IN;
  const features = pad ? PAD_FEATURES : builtInFeatures;
  const [settings, update] = pad ? padView(saved, updateSaved, pad) : [saved, updateSaved];

  // Outside Advanced mode X always plays the signal being tuned, on both sides. Half-strength rumble leaves
  // room to feel the gain in both directions.
  const testSignal = (): Settings => {
    if (features.tone) {
      return settings.advanced ? settings : { ...settings, mode: "tone", side: "both" };
    }
    return settings.advanced
      ? { ...settings, mode: "rumble" }
      : { ...settings, mode: "rumble", rumble_low: 50, rumble_high: 50 };
  };

  const onPlay = () => {
    flushSettings();
    void attempt(() => play(testSignal(), target), "Play failed");
  };

  return (
    <Focusable onSecondaryButton={onPlay} onSecondaryActionDescription="Play">
      {pads.length > 1 && (
        <PanelSection>
          <PanelSectionRow>
            <DropdownItem
              label="Controller"
              rgOptions={[...pads.map((p) => ({ data: p.id, label: p.name })), { data: BUILT_IN_ID, label: "Built-in" }]}
              selectedOption={pad?.id ?? BUILT_IN_ID}
              onChange={(option) => {
                lastChosen = option.data as string;
                setChosen(lastChosen);
              }}
            />
          </PanelSectionRow>
        </PanelSection>
      )}
      {silent.length > 0 && (
        <PanelSection>
          {silent.map((name, i) => (
            <PanelSectionRow key={i}>
              <Field label={name} description="No rumble in this controller's current mode. Try another mode if it has one." />
            </PanelSectionRow>
          ))}
        </PanelSection>
      )}
      <TuningSection title={pads.length === 1 ? pad?.name : silent.length > 0 && !pad ? "Built-in" : undefined} settings={settings} update={update} tone={features.tone} />
      {features.motion && <MeasureSection alwaysShowChart={settings.advanced} />}
      <ReplaySection key={pad?.id ?? BUILT_IN_ID} canMeasure={features.motion} pad={target} />
      <PanelSection>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => showGuide(features.tone)}>
            Guide
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField label="Advanced mode" checked={settings.advanced} onChange={(on: boolean) => update({ advanced: on })} />
        </PanelSectionRow>
      </PanelSection>
      {settings.advanced && <AdvancedSection settings={settings} update={update} onPlay={onPlay} tone={features.tone} />}
    </Focusable>
  );
}

export default definePlugin(() => {
  const stopWatching = watchControllers();
  return {
    name: PLUGIN_NAME,
    titleView: (
      <div className={staticClasses.Title}>
        {PLUGIN_NAME} <span style={{ fontSize: "0.7em", opacity: 0.7 }}>{PLUGIN_VERSION}</span>
      </div>
    ),
    content: <Content />,
    icon: <MdVibration />,
    onDismount: () => {
      stopWatching();
      stop().catch(() => undefined);
    },
  };
});
