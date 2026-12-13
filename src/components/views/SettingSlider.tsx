import { PanelSectionRow, SliderField } from "@decky/ui";
import type { UpdateSettings } from "../../services/settings";
import type { Settings } from "../../services/types";

type NumberKey = { [K in keyof Settings]: Settings[K] extends number ? K : never }[keyof Settings];

type Props = {
  settings: Settings;
  update: UpdateSettings;
  name: NumberKey;
  label: string;
  min: number;
  max: number;
  step: number;
  unit: string;
};

export function SettingSlider({ settings, update, name, label, min, max, step, unit }: Props) {
  return (
    <PanelSectionRow>
      <SliderField
        label={label}
        value={settings[name]}
        min={min}
        max={max}
        step={step}
        showValue
        valueSuffix={unit}
        editableValue
        onChange={(value: number) => update({ [name]: value })}
      />
    </PanelSectionRow>
  );
}
