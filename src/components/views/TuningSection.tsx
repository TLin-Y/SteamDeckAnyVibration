import { ButtonItem, PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { showFindFrequency } from "../modals/FindFrequencyModal";
import type { UpdateSettings } from "../../services/settings";
import { showInfo } from "../../services/toasts";
import type { Settings } from "../../services/types";
import { SettingSlider } from "./SettingSlider";

type Props = { title?: string; settings: Settings; update: UpdateSettings; tone: boolean };

export function TuningSection({ title, settings, update, tone }: Props) {
  const useFrequency = (hz: number) => {
    update({ freq: hz }, true);
    showInfo(`Frequency set to ${hz} Hz`);
  };

  return (
    <PanelSection title={title}>
      <PanelSectionRow>
        <ToggleField
          label="Enhance vibration signal"
          checked={settings.enhance}
          onChange={(enabled: boolean) => update({ enhance: enabled }, true)}
        />
      </PanelSectionRow>
      {tone && (
        <PanelSectionRow>
          <ToggleField
            label="Keep stock frequency"
            description="Only adds gain to the game's own rumble."
            checked={settings.stock_freq}
            onChange={(on: boolean) => update({ stock_freq: on }, true)}
          />
        </PanelSectionRow>
      )}
      {tone && !settings.stock_freq && (
        <SettingSlider settings={settings} update={update} name="freq" label="Frequency" min={10} max={1000} step={5} unit=" Hz" />
      )}
      <SettingSlider settings={settings} update={update} name="gain_db" label="Gain" min={-24} max={24} step={1} unit=" dB" />
      {tone && !settings.stock_freq && (
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => showFindFrequency(useFrequency)}>
            Find best frequency
          </ButtonItem>
        </PanelSectionRow>
      )}
    </PanelSection>
  );
}
