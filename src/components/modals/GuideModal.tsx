import { ConfirmModal, showModal } from "@decky/ui";

export function showGuide() {
  showModal(
    <ConfirmModal
      bAlertDialog
      strTitle="AnyVibration"
      strOKButtonText="Close"
      strDescription="AnyVibration is software signal post-processing: it only changes the vibration commands sent to the controller, within the firmware's own limits, so there is no measurable electrical risk."
    />,
  );
}
