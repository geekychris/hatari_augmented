# Harbour Crane: walkthrough

## Overview

A gantry crane loading a rolling ship: the load swings like a pendulum, pushed by the trolley and the wind. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `HARBOUR.PRG` (game id `harbour_crane` in `atari_st_games/games.ini`).

## Controls

- Left / right (A / D): trolley, up / down (W / S): winch
- Space / fire: grab / let go, B: autopilot, P: pause
- Help / H: rules, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen at the quay
2. Fire starts level 1
3. Move the trolley and lower the hook

## Screenshots

**title**: The title screen at the quay

![title](screenshots/title.png)

**started**: Fire starts level 1

![started](screenshots/started.png)

**playing**: Move the trolley and lower the hook

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay harbour_crane --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_harbour_crane   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
