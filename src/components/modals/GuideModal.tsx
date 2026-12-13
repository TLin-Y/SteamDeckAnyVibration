import { ConfirmModal, showModal } from "@decky/ui";

const HEADING = { margin: "0 0 0.4em" };

export function showGuide() {
  showModal(
    <ConfirmModal
      bAlertDialog
      strTitle="AnyVibration guide"
      strOKButtonText="Close"
      strDescription={
        <div style={{ fontSize: "0.9em", lineHeight: 1.4 }}>
          <p style={HEADING}>
            <b>Find your motor's strongest frequency</b>
          </p>
          <p style={HEADING}>
            Easiest: press Find best frequency with the Deck flat on a desk. It measures every frequency and suggests
            the strongest; then try 5 Hz either side by hand. To do it by hand instead:
          </p>
          <ol style={{ margin: "0 0 0.8em", paddingLeft: "1.4em" }}>
            <li>Turn on Enhance vibration signal and Measure vibration.</li>
            <li>Move the cursor onto the Frequency slider and press X to feel the vibration.</li>
            <li>Press the D-pad right (or left) to change the frequency by 5 Hz, then press X again.</li>
            <li>
              Repeat until you find the strongest vibration, and stay there. The highest green line in the chart is
              the strongest; compare with the Deck held the same way each time.
            </li>
            <li>Raise Gain a few dB at a time if you want it stronger.</li>
          </ol>
          <p style={HEADING}>
            <b>What it changes</b>
          </p>
          <p style={{ margin: 0 }}>
            AnyVibration is software signal post-processing. When a game rumbles, it plays that rumble at your
            frequency and gain, following the game's strength. It does not change Steam's trackpad haptics, the
            controller firmware or the hardware: the motor's real electrical range and maximum strength stay the same.
          </p>
        </div>
      }
    />,
  );
}
