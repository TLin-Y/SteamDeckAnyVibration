import { PanelSection, PanelSectionRow, ToggleField } from "@decky/ui";
import { useEffect, useState } from "react";
import { getTimeline, setMeasure } from "../../services/callables";
import { attempt, showError } from "../../services/toasts";
import { TimelineChart } from "./TimelineChart";

export function MeasureSection({ alwaysShowChart }: { alwaysShowChart: boolean }) {
  const [measuring, setMeasuring] = useState(false);

  useEffect(() => {
    getTimeline(0)
      .then((result) => setMeasuring(result.measuring))
      .catch(showError);
  }, []);

  const toggle = async (enabled: boolean) => {
    const result = await attempt(() => setMeasure(enabled));
    if (result) {
      setMeasuring(result.running);
      if (result.error) {
        showError(result.error);
      }
    }
  };

  return (
    <PanelSection>
      <PanelSectionRow>
        <ToggleField
          label="Measure vibration"
          description="Shows how strongly the Deck vibrates (green line), using the motion sensor."
          checked={measuring}
          onChange={toggle}
        />
      </PanelSectionRow>
      {(measuring || alwaysShowChart) && (
        <PanelSectionRow>
          <TimelineChart fetch={getTimeline} />
        </PanelSectionRow>
      )}
    </PanelSection>
  );
}
