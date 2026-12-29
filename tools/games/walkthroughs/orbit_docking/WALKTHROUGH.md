# Orbit Docking: walkthrough

## Overview

Dock with a spinning station: line up on its axis, match its roll, close in gently. No friction, limited fuel. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `ORBITDCK.PRG` (game id `orbit_docking` in `atari_st_games/games.ini`).

## Controls

- Cursor keys: move across, W / S: in / out, A / D: roll
- Space / fire: start, B: autopilot, P: pause
- Help / H: rules, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen in front of the station
2. Fire starts the approach to station 1
3. Line up with the docking axis

## Screenshots

**title**: The title screen in front of the station

![title](screenshots/title.png)

**started**: Fire starts the approach to station 1

![started](screenshots/started.png)

**playing**: Line up with the docking axis

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay orbit_docking --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_orbit_docking   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
