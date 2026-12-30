import { ConfirmModal, showModal } from "@decky/ui";

export function showGuide(tone: boolean) {
  showModal(
    <ConfirmModal
      bAlertDialog
      strTitle="AnyVibration"
      strOKButtonText="Close"
      strDescription={
        <div style={{ lineHeight: 1.5 }}>
          <div>Turn on Enhance vibration signal, then set Gain: up for stronger, down for weaker.</div>
          {tone && (
            <>
              <div style={{ marginTop: "0.8em" }}>Keep stock frequency (default): the game's own rumble, stronger.</div>
              <div style={{ opacity: 0.85 }}>+ Keeps each game's original feel. − Less force than a tuned frequency.</div>
              <div style={{ marginTop: "0.8em" }}>
                Untick it to play every rumble at one frequency: place the Deck flat on a desk and press Find best
                frequency.
              </div>
              <div style={{ opacity: 0.85 }}>+ Strongest force. − Flattens the game's rumble into one tone.</div>
            </>
          )}
          <div style={{ marginTop: "0.8em", opacity: 0.85 }}>
            Software signal processing only, within the firmware's limits: no measurable electrical risk.
          </div>
        </div>
      }
    />,
  );
}
