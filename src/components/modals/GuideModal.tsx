import { ConfirmModal, showModal } from "@decky/ui";

export function showGuide() {
  showModal(
    <ConfirmModal
      bAlertDialog
      strTitle="AnyVibration"
      strOKButtonText="Close"
      strDescription={
        <div style={{ lineHeight: 1.5 }}>
          <div>A. Auto: place the Deck flat on a desk and press Find best frequency.</div>
          <div>B. Manual: on the Frequency slider press X to feel it, change it by 5 Hz with the D-pad, repeat.</div>
          <div style={{ marginTop: "0.8em", opacity: 0.85 }}>
            AnyVibration is software signal post-processing: it only changes the vibration commands sent to the
            controller, within the firmware's own limits, so there is no measurable electrical risk.
          </div>
        </div>
      }
    />,
  );
}
