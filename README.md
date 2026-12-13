# AnyVibration

A Decky plugin that makes Steam Deck vibration stronger and tunable: game rumble plays at the frequency and gain you choose. Handy after replacing the haptic motors.

Also from me: [AnyAspectRatio](https://github.com/TLin-Y/SteamAnyAspectRatioMods), a Decky plugin that installs any-aspect-ratio fixes for Steam Deck games.

## Install

1. In Decky settings, enable Developer mode.
2. Download `AnyVibration-<version>.zip` from Releases.
3. Decky → Developer → Install Plugin from ZIP, and pick the zip.

## Use

1. Open AnyVibration from the Quick Access menu.
2. Turn on **Enhance vibration signal**.
3. Set **Frequency** and **Gain**. Press **X** to feel the current setting, and find the frequency where your motor is strongest. The **Guide** button shows the steps.

Gain is in dB. Go up a few dB at a time to avoid overdriving the motor. Settings are remembered.

## Advanced mode

Turn on **Advanced mode** for the test tools:

- **Play / Stop / View log / View system log** (the system log shows Decky's service messages for AnyVibration and the kernel's messages about the controller).
- **Signal view**: a live chart of the last 10 s: the game's rumble, what AnyVibration sent, and (with **Measure vibration** on) the vibration measured by the motion sensor. **Export timeline (CSV)** saves the recorded points to `~/homebrew/logs/AnyVibration/timeline.csv`.
- **Saved settings**: 3 slots. Save stores the current Frequency, Gain and LFO; Load brings them back.
- **Test signal**: Tone (with LFO), Sweep (start to end frequency, to find the strongest spot), Pulse (on/off timings) and Game rumble (the signal games send), with side and duration.
- **Game rumble capture**: logs what Steam sends to the controller. View capture shows it, with running time, CPU, memory, game rumble count and lag at the top.
