# Canyon Rail: walkthrough

## Overview

A rail shooter down a winding canyon: turrets, drones and a guardian at the end of each stage. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `CANYRAIL.PRG` (game id `canyon_rail` in `atari_st_games/games.ini`).

## Controls

- Cursor keys / WASD or joystick: move the sight
- Space / fire: fire, B: autopilot, P: pause
- Help / H: rules, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen in the canyon
2. Fire starts stage 1
3. Move the sight and fire on the targets

## Screenshots

**title**: The title screen in the canyon

![title](screenshots/title.png)

**started**: Fire starts stage 1

![started](screenshots/started.png)

**playing**: Move the sight and fire on the targets

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay canyon_rail --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_canyon_rail   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
