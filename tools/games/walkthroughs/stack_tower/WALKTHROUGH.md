# Stack Tower: walkthrough

## Overview

The falling-block puzzle wrapped round a tower: no side walls, rings clear only when the back is full too. Three modes, MOD music. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `STACKTWR.PRG` (game id `stack_tower` in `atari_st_games/games.ini`).

## Controls

- Left / right: turn the tower, up / X: rotate, Z: rotate back
- Down: soft drop, Space / fire: hard drop, C: hold, G: ghost
- P: pause, Help / H: rules, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. Stack Tower: the game boots to its title screen
2. Start the game (space)
3. Move with the joystick: left, right, up
4. Fire

## Screenshots

None are checked in yet: they are produced by playing the script with the emulator,

```sh
python3 tools/games/walkthrough.py play stack_tower --shots tools/games/walkthroughs/stack_tower/screenshots
```

(`title`, `started`, `playing`; add `--gif out.gif` with Pillow installed for an animation).

## Replay

```sh
python3 tools/games/walkthrough.py replay stack_tower        # asserts the `expect` lines
python3 -m unittest tools.games.test_walkthrough_replay  # all games; skips without Hatari/TOS/PRG
```

## Status

**Scripted, not yet recorded.** The input script was generated from the controls documented in
`games.ini` and has not been checked against a running emulator in this repository's CI (which has no
emulator, TOS image or built games). Treat the `expect` lines as the first thing to confirm; replace the
generic script with one that actually plays the game's first level, then run `replay` and commit the
screenshots.
