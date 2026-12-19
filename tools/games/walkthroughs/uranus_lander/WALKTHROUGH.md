# Uranus Lander: walkthrough

## Overview

Land on the pads of Uranus without running out of fuel. YM2149 sound and music. Has an autopilot (see the README).

Machine: **st**, program `URANUS.PRG` (game id `uranus_lander` in `atari_st_games/games.ini`).

## Controls

- Cursor keys / A,D or joystick: rotate
- Space / W, fire or up: thrust
- M: music on/off, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. Uranus Lander: the game boots to its title screen
2. Start the game (space)
3. Move with the joystick: left, right, up
4. Fire

## Screenshots

None are checked in yet: they are produced by playing the script with the emulator,

```sh
python3 tools/games/walkthrough.py play uranus_lander --shots tools/games/walkthroughs/uranus_lander/screenshots
```

(`title`, `started`, `playing`; add `--gif out.gif` with Pillow installed for an animation).

## Replay

```sh
python3 tools/games/walkthrough.py replay uranus_lander        # asserts the `expect` lines
python3 -m unittest tools.games.test_walkthrough_replay  # all games; skips without Hatari/TOS/PRG
```

## Status

**Scripted, not yet recorded.** The input script was generated from the controls documented in
`games.ini` and has not been checked against a running emulator in this repository's CI (which has no
emulator, TOS image or built games). Treat the `expect` lines as the first thing to confirm; replace the
generic script with one that actually plays the game's first level, then run `replay` and commit the
screenshots.
