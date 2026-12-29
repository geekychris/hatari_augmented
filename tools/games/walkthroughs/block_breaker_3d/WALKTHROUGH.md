# Block Breaker 3D: walkthrough

## Overview

Breakout down a tunnel: a paddle that moves in two directions, bricks 3 deep, capsules, eight levels. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `BBREAK3D.PRG` (game id `block_breaker_3d` in `atari_st_games/games.ini`).

## Controls

- Cursor keys / WASD or joystick: move the paddle
- Space / fire: serve, B: autopilot, P: pause
- Help / H: rules, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with a level preview
2. Fire starts level 1
3. Serve, then move the paddle to follow the ball

## Screenshots

**title**: The title screen with a level preview

![title](screenshots/title.png)

**started**: Fire starts level 1

![started](screenshots/started.png)

**playing**: Serve, then move the paddle to follow the ball

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay block_breaker_3d --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_block_breaker_3d   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
