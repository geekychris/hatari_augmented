# Boing Pinball: walkthrough

## Overview

Pinball with three tables and the Boing ball: the classic Amiga tilted, scrolling view with a dot-matrix display. MOD music. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `BOINGPIN.PRG` (game id `boing_pinball` in `atari_st_games/games.ini`).

## Controls

- Left Shift / Z / Alt: left flippers, right Shift / /: right
- Space / down / Return: plunger, left / right / up: nudge
- Title: left / right table, fire / F1 start. P: pause, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. Boing Pinball: the game boots to its title screen
2. Start the game (return)
3. Move with the joystick: left, right, up
4. Fire

## Screenshots

None are checked in yet: they are produced by playing the script with the emulator,

```sh
python3 tools/games/walkthrough.py play boing_pinball --shots tools/games/walkthroughs/boing_pinball/screenshots
```

(`title`, `started`, `playing`; add `--gif out.gif` with Pillow installed for an animation).

## Replay

```sh
python3 tools/games/walkthrough.py replay boing_pinball        # asserts the `expect` lines
python3 -m unittest tools.games.test_walkthrough_replay  # all games; skips without Hatari/TOS/PRG
```

## Status

**Scripted, not yet recorded.** The input script was generated from the controls documented in
`games.ini` and has not been checked against a running emulator in this repository's CI (which has no
emulator, TOS image or built games). Treat the `expect` lines as the first thing to confirm; replace the
generic script with one that actually plays the game's first level, then run `replay` and commit the
screenshots.
