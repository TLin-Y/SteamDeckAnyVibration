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
3. Press **Find best frequency** with the Deck flat on a desk: it plays tones from 40 to 300 Hz for about 35 s, measures each with the motion sensor and suggests the strongest. Try 5 Hz either side by hand too. Or set **Frequency** and **Gain** yourself. Press **X** to feel the current setting, and find the frequency where your motor is strongest. Turn on **Measure vibration** to see it: the green line in the chart shows how strongly the Deck vibrates, read from its motion sensor. If Steam has switched the motion sensor off (games without gyro), Measure switches it back on; the chart shows a short gap meanwhile. The **Guide** button shows the steps.

Gain is in dB. Go up a few dB at a time to avoid overdriving the motor. Settings are remembered.

## Replay

Compare stock and enhanced vibration with real game rumble, without the game:

1. Play a game that rumbles, open AnyVibration and press **Save last 10 s of game rumble**. The last 3 clips are kept, labelled with the game.
2. Pick a clip under **Replay clip**.
3. Press **Replay stock (Steam only)** and **Replay enhanced (AnyVibration)** to feel the difference. With **Measure vibration** on, each shows the measured average and peak.

## Advanced mode

Turn on **Advanced mode** for the test tools:

- **Play / Stop / View log / View system log / Export timeline (CSV)** (the system log shows Decky's service messages for AnyVibration and the kernel's messages about the controller).
- **Chart**: always shown in Advanced mode, with the game's rumble (blue) and what AnyVibration sent (orange) next to the measured vibration (green). **Pause** freezes the chart (recording continues), **Fit** scales it to the visible game signal (**Full** shows the fixed range), **5s / 10s / 30s / 60s** zoom, and **Scroll** moves back through the paused minute. Each line shows the stronger side.
- **Saved data**: the timeline is written to `~/homebrew/logs/AnyVibration/vibration-timeline.csv` (about 4.5 h with Measure on) and the capture to `rumble-capture.log` (about 12 h of play), each with one older file (`.1`). The plugin keeps its log folder under 40 MB.
- **Saved settings**: 3 slots. Save stores the current Frequency, Gain and LFO; Load brings them back.
- **Test signal**: Tone (with LFO), Sweep (start to end frequency, to find the strongest spot), Pulse (on/off timings) and Game rumble (the signal games send), with side and duration.
- **Game rumble capture**: logs what Steam sends to the controller. View capture shows it, with running time, CPU, memory, game rumble count and lag at the top.
