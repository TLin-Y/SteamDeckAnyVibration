# AnyVibration

[![Support on Ko-fi](https://img.shields.io/badge/Ko--fi-Support%20me-FF5E5B?style=for-the-badge&logo=ko-fi&logoColor=white)](https://ko-fi.com/lin66961) [![Downloads](https://img.shields.io/github/downloads/TLin-Y/SteamDeckAnyVibration/total?style=for-the-badge&label=Downloads&color=0969DA)](https://github.com/TLin-Y/SteamDeckAnyVibration/releases)

> **A Decky plugin that makes vibration stronger or weaker on the Steam Deck, ArmadaOS handhelds, and Bluetooth and USB controllers.**

- **50–90% stronger or weaker on the Steam Deck** in my testing, and works with the stock motors. A [motor upgrade](#optional-steam-deck-motor-upgrade) adds about 20% more force.
- **Safe:** game-sent software signal processing only. The motor's electrical range and maximum strength stay the same. (Like a global vibration slider that works across all games, even when there's no built-in option.)
- **One button (Steam Deck):** **Find best frequency** finds the strongest force for your Deck's motors automatically.
- **Every controller has its own Gain:** turn a weak one up, or a loud one down.

(Also from me: [SteamAnyAspectRatioMods](https://github.com/TLin-Y/SteamAnyAspectRatioMods), play your favorite games at the aspect ratio you want (32:9 / 21:9 / 16:10 / 4:3 / 3:2 etc.), on the platform you choose.)

<img src="screenshots/panel.png" height="340" alt="AnyVibration panel"> <img src="screenshots/find-result.png" height="340" alt="Find best frequency result">

## Install

1. In Decky settings, enable Developer mode.
2. Download `AnyVibration-<version>.zip` from Releases.
3. Decky → Developer → Install Plugin from ZIP, and pick the zip.

## Supported devices

| Device | Status |
| --- | --- |
| Steam Deck | All features |
| Retroid Pocket Nova (ArmadaOS) | Tested |
| Other ArmadaOS handhelds (AYN Odin and Thor, Retroid Pocket, AYANEO and more) | Should work, not tested by me |
| PS4 controller mode, Bluetooth and USB | Tested with a GameSir X5s |
| Switch Pro controller mode, Bluetooth | Tested with a GameSir X5s |
| Other controllers (Xbox, PS5 and more) | Basic support, not tested by me. Short rumbles may barely change |

If you try one that I haven't tested, please [tell me how it went](https://github.com/TLin-Y/SteamDeckAnyVibration/issues).

## Use

1. Connect your Bluetooth or USB controller if you use one. The panel then shows its settings, and goes back to the handheld's own when you disconnect it. With several connected, pick one under **Controller**.
2. Turn on **Enhance vibration signal**.
3. Set **Gain**: up for stronger, down for weaker. It starts at +12 dB on the Steam Deck and at 0 dB (no change) everywhere else.
4. Press **X** to feel the current setting.

- Gain can't go past the motor's maximum, so rumble that is already at full strength can only get weaker.
- Some controllers only switch rumble on and off, or have no rumble in some of their modes, which the panel then tells you. Gain can't change those. Try another mode if yours has one.
- Settings are saved per controller type and come back when you reconnect it. The same controller can count as two types over Bluetooth and USB.

### Frequency (Steam Deck only)

| | Pros | Cons |
| --- | --- | --- |
| **Keep stock frequency** (default): the game's own rumble, stronger | Keeps each game's original feel | Less force than a tuned frequency |
| **Frequency override** (untick it): every rumble plays at one frequency | Strongest force | Flattens the game's rumble into one tone |

For the override, place the Deck flat on a desk and press **Find best frequency**. Try 5 Hz either side by hand too (**X** plays the tone).

- Diagnostic tools are built in with ultra-low overhead (<1% CPU), though please still make sure to disable any profiling once you're done.

<img src="screenshots/find-start.png" width="480" alt="Find best frequency: place the Deck on a desk">

## Replay

Press **Save last 10 s** after playing a game that rumbles, then **Replay stock** and **Replay enhanced** to compare. It plays on the controller shown in the panel. On the Steam Deck, with **Measure vibration** on, the chart shows the game's rumble (blue), AnyVibration's output (orange) and the measured vibration (green).

<img src="screenshots/replay-chart.png" width="300" alt="A NINJA GAIDEN Σ2 rumble clip replayed with AnyVibration">

## Advanced mode

Logs, a rumble capture and test signals. Data is kept in `~/homebrew/logs/AnyVibration` (under 40 MB).

## Optional: Steam Deck motor upgrade

Replace the stock motors with two small LRA motors in the grips (no cutting). The force is ~20% stronger, and the rumble now sits in your palms with clear left/right ("stereo" instead of "mono").

Use motors with specs close to stock (**13–17 mA, 8 Ω**) so the board's haptic driver stays compatible. Verified (pick by taste, all work well):

1. Switch 1 Joy-Con motor
2. Switch 2 Joy-Con motor
3. [0916 Turbo LRA](https://micromotorpro.com/product/haptic-feedback-actuator-tsl-elv091640/) (~$10 on AliExpress)

**Disconnect the battery or wear rubber gloves first.**

1. Remove the 8 back screws and pop off the shell with a pry card.
2. Unplug the stock motor's 2-pin cable with a thin pry tool (very fragile).
3. Solder the cable wires to the new motor (LRA has no +/−).
4. Stick it flat on a single surface with 3M double-sided tape and press for 30 s.
5. Plug the cables back in, then run **Find best frequency**.

<img src="screenshots/motor-inside.jpg" width="260" alt="Steam Deck opened, new motors beside the board"> <img src="screenshots/motor-parts.jpg" width="260" alt="Two 0916 LRA motors and 2-pin cables"> <img src="screenshots/motor-grip.jpg" width="260" alt="New motor mounted inside the left grip">

## License

The [MIT License](./LICENSE) applies to original code and documentation authored by TLin-Y. Build files from the Decky plugin template keep their [BSD 3-Clause license](./LICENSE-Decky-Plugin-Template.txt).
