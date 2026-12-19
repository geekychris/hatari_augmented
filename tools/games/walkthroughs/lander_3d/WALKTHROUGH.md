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

1. Lander 3D: the game boots to its title screen
2. Start the game (space)
3. Move with the joystick: left, right
4. Fire

## Screenshots

None are checked in yet: they are produced by playing the script with the emulator,

```sh
python3 tools/games/walkthrough.py play lander_3d --shots tools/games/walkthroughs/lander_3d/screenshots
```

(`title`, `started`, `playing`; add `--gif out.gif` with Pillow installed for an animation).

## Replay

```sh
python3 tools/games/walkthrough.py replay lander_3d        # asserts the `expect` lines
python3 -m unittest tools.games.test_walkthrough_replay  # all games; skips without Hatari/TOS/PRG
```

## Status

**Scripted, not yet recorded.** The input script was generated from the controls documented in
`games.ini` and has not been checked against a running emulator in this repository's CI (which has no
emulator, TOS image or built games). Treat the `expect` lines as the first thing to confirm; replace the
generic script with one that actually plays the game's first level, then run `replay` and commit the
screenshots.
