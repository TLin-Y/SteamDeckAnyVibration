# AnyVibration

A Decky plugin that makes Steam Deck vibration stronger and tunable: game rumble plays at the frequency and gain you choose. Handy after replacing the haptic motors.

Also from me: [AnyAspectRatio](https://github.com/TLin-Y/SteamAnyAspectRatioMods), a Decky plugin that installs any-aspect-ratio fixes for Steam Deck games.

<img src="screenshots/panel.png" width="300" alt="AnyVibration panel">

## Install

1. In Decky settings, enable Developer mode.
2. Download `AnyVibration-<version>.zip` from Releases.
3. Decky → Developer → Install Plugin from ZIP, and pick the zip.

## Use

1. Open AnyVibration from the Quick Access menu and turn on **Enhance vibration signal**.
2. Place the Deck flat on a desk and press **Find best frequency**. It plays tones from 40 to 300 Hz for about 35 s, measures each with the motion sensor and suggests the strongest. Try 5 Hz either side by hand too: press **X** to feel the current setting.
3. Raise **Gain** a few dB at a time if you want it stronger.

<img src="screenshots/find-start.png" width="480" alt="Find best frequency: place the Deck on a desk"> <img src="screenshots/find-result.png" width="480" alt="Find best frequency result">

Turn on **Measure vibration** to see how strongly the Deck vibrates (green line in the chart). Settings are remembered.

AnyVibration is software signal post-processing: it only changes the vibration commands sent to the controller, within the firmware's own limits. It does not change Steam's trackpad haptics, the controller firmware or the hardware, so the motor's electrical range and maximum strength stay the same.

## Replay

Compare stock and enhanced vibration with real game rumble, without the game:

1. Play a game that rumbles, open AnyVibration and press **Save last 10 s** (of game rumble). The last 3 clips are kept, labelled with the game.
2. Pick a clip under **Replay clip**.
3. Press **Replay stock** and **Replay enhanced** to feel the difference. With **Measure vibration** on, each shows the measured average and peak.

The chart shows what happened: the game's rumble (blue), what AnyVibration sent (orange) and the measured vibration (green). **Pause** it and zoom with **5s / 10s / 30s / 60s** to look closer.

<img src="screenshots/replay-chart.png" width="300" alt="A NINJA GAIDEN Σ2 rumble clip replayed with AnyVibration">

## Advanced mode

- **Logs**: the plugin log, the system log (Decky's messages about AnyVibration and the kernel's about the controller), **Save timeline now (CSV)**, and **Capture game rumble** with **View capture** (every command Steam sends to the controller, plus CPU, memory and lag).
- **Chart**: always shown, with the game's rumble (blue) and what AnyVibration sent (orange) next to the measured vibration (green). **Pause** freezes it (recording continues), **Fit** scales it to the game signal (**Full** shows the fixed range), **5s / 10s / 30s / 60s** zoom, and **Scroll** moves back through the paused minute.
- **Test signal**: Play and Stop a Tone (with LFO), Sweep, Pulse or plain rumble, with side and duration.

The timeline is saved to `~/homebrew/logs/AnyVibration/vibration-timeline.csv` (about 4.5 h with Measure on) and the capture to `rumble-capture.log` (about 12 h of play), each with one older `.1` file. The log folder stays under 40 MB.
