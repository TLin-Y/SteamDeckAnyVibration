import { ButtonItem, Focusable, PanelSection, PanelSectionRow, staticClasses, ToggleField } from "@decky/ui";
import { definePlugin } from "@decky/api";
import { MdVibration } from "react-icons/md";
import { showGuide } from "./components/modals/GuideModal";
import { AdvancedSection } from "./components/views/AdvancedSection";
import { MeasureSection } from "./components/views/MeasureSection";
import { ReplaySection } from "./components/views/ReplaySection";
import { TuningSection } from "./components/views/TuningSection";
import { play, PLUGIN_NAME, PLUGIN_VERSION, stop } from "./services/callables";
import { flushSettings, useSettings } from "./services/settings";
import { attempt } from "./services/toasts";

function Content() {
  const [settings, update] = useSettings();
  if (!settings) {
    return null;
  }

  // Outside Advanced mode X always plays the tone being tuned, on both sides.
  const onPlay = () => {
    flushSettings();
    void attempt(() => play(settings.advanced ? settings : { ...settings, mode: "tone", side: "both" }), "Play failed");
  };

  return (
    <Focusable onSecondaryButton={onPlay} onSecondaryActionDescription="Play">
      <TuningSection settings={settings} update={update} />
      <MeasureSection alwaysShowChart={settings.advanced} />
      <ReplaySection />
      <PanelSection>
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={showGuide}>
            Guide
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ToggleField label="Advanced mode" checked={settings.advanced} onChange={(on: boolean) => update({ advanced: on })} />
        </PanelSectionRow>
      </PanelSection>
      {settings.advanced && <AdvancedSection settings={settings} update={update} onPlay={onPlay} />}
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
