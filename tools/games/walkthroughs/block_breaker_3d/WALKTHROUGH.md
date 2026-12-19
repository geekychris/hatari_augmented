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

1. Block Breaker 3D: the game boots to its title screen
2. Start the game (space)
3. Move with the joystick: left, right
4. Fire

## Screenshots

None are checked in yet: they are produced by playing the script with the emulator,

```sh
python3 tools/games/walkthrough.py play block_breaker_3d --shots tools/games/walkthroughs/block_breaker_3d/screenshots
```

(`title`, `started`, `playing`; add `--gif out.gif` with Pillow installed for an animation).

## Replay

```sh
python3 tools/games/walkthrough.py replay block_breaker_3d        # asserts the `expect` lines
python3 -m unittest tools.games.test_walkthrough_replay  # all games; skips without Hatari/TOS/PRG
```

## Status

**Scripted, not yet recorded.** The input script was generated from the controls documented in
`games.ini` and has not been checked against a running emulator in this repository's CI (which has no
emulator, TOS image or built games). Treat the `expect` lines as the first thing to confirm; replace the
generic script with one that actually plays the game's first level, then run `replay` and commit the
screenshots.
