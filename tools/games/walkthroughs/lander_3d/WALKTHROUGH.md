# Lander 3D: walkthrough

## Overview

Lunar lander in 3D over generated terrain: the Moon, Mars and an asteroid, an autopilot, MOD music. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `LANDER3D.PRG` (game id `lander_3d` in `atari_st_games/games.ini`).

## Controls

- Space / fire: full thrust, Q / E: throttle - / +
- Cursor keys / WASD or joystick: tip the lander
- P: pause, Help / H: rules, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen: the autopilot flies a demo over the moon
2. Fire starts moon 1 with three ships
3. Tip the lander and fire the engine

## Screenshots

**title**: The title screen: the autopilot flies a demo over the moon

![title](screenshots/title.png)

**started**: Fire starts moon 1 with three ships

![started](screenshots/started.png)

**playing**: Tip the lander and fire the engine

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay lander_3d --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_lander_3d   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
