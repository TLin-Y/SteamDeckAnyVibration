# Steam Deck Vibration Tuner

A Decky plugin to try different vibration signals on the Steam Deck, for example after replacing the haptic motors.

## Install

1. In Decky settings, enable Developer mode.
2. Download `VibrationTuner-<version>.zip` from Releases.
3. Decky → Developer → Install Plugin from ZIP, and pick the zip.

## Use

Open the plugin from the Quick Access menu, pick a mode, adjust the sliders and press **Play**. **Stop** ends any vibration.

- **Tone**: a steady vibration at the chosen frequency. LFO makes the strength pulse up and down.
- **Sweep**: moves from the start frequency to the end frequency, handy to find where the motor feels strongest.
- **Pulse**: switches the motor on and off with the chosen timings.
- **Game rumble**: the same signal games send, with left and right strength.

Gain raises or lowers the strength in dB. Go up a few dB at a time to avoid overdriving the motor.

The last settings are remembered.

## Game rumble

Turn on **Use tone for game rumble** to play games' rumble as the Tone settings (frequency, gain, LFO), with the strength following the game. **Capture game rumble** logs what Steam sends to the controller (View capture shows it).
