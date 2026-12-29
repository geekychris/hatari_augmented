# Ridge Runner: walkthrough

## Overview

A hover-bike race down a winding valley against three rivals: gates add time, finish in the top three to go on. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `RIDGERUN.PRG` (game id `ridge_runner` in `atari_st_games/games.ini`).

## Controls

- Left / right (A / D): steer, up (W): throttle, down (S): brake
- Space / fire / Shift: boost, B: autopilot, P: pause
- Help / H: rules, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen on the first track
2. Fire starts the race on Green Valley
3. Accelerate and steer up the road

## Screenshots

**title**: The title screen on the first track

![title](screenshots/title.png)

**started**: Fire starts the race on Green Valley

![started](screenshots/started.png)

**playing**: Accelerate and steer up the road

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay ridge_runner --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_ridge_runner   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
