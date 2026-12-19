# Ace Pilot 2: walkthrough

## Overview

A biplane war in 3D over the trenches and the river Sellen: eight missions of dogfights, balloons, escorts and ground attack, from behind or from the cockpit. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `ACEPILT2.PRG` (game id `ace_pilot2` in `atari_st_games/games.ini`).

## Controls

- Left / right: bank, up / down: nose down / up (I inverts)
- Space / fire: guns, A / Z: throttle, V / C: view, B: autopilot
- Return / F1: start, P: pause, Help / H: how to fly, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. Ace Pilot 2: the game boots to its title screen
2. Start the game (return)
3. Move with the joystick: left, right, up
4. Fire

## Screenshots

None are checked in yet: they are produced by playing the script with the emulator,

```sh
python3 tools/games/walkthrough.py play ace_pilot2 --shots tools/games/walkthroughs/ace_pilot2/screenshots
```

(`title`, `started`, `playing`; add `--gif out.gif` with Pillow installed for an animation).

## Replay

```sh
python3 tools/games/walkthrough.py replay ace_pilot2        # asserts the `expect` lines
python3 -m unittest tools.games.test_walkthrough_replay  # all games; skips without Hatari/TOS/PRG
```

## Status

**Scripted, not yet recorded.** The input script was generated from the controls documented in
`games.ini` and has not been checked against a running emulator in this repository's CI (which has no
emulator, TOS image or built games). Treat the `expect` lines as the first thing to confirm; replace the
generic script with one that actually plays the game's first level, then run `replay` and commit the
screenshots.
