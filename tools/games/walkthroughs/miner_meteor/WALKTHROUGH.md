# Miner Meteor: walkthrough

## Overview

Single-screen platformer: collect the keys, reach the exit before the air runs out. Falcon030 true colour. F1 on the title: demo of level 1.

Machine: **falcon**, program `MINER.PRG` (game id `miner_meteor` in `atari_st_games/games.ini`).

## Controls

- Cursor left/right, A/D or joystick: walk
- Space, cursor up or fire: jump (Space / fire: start, back)
- F1: demo, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. Miner Meteor: the game boots to its title screen
2. Start the game (space)
3. Move with the joystick: left, right, up
4. Fire

## Screenshots

None are checked in yet: they are produced by playing the script with the emulator,

```sh
python3 tools/games/walkthrough.py play miner_meteor --shots tools/games/walkthroughs/miner_meteor/screenshots
```

(`title`, `started`, `playing`; add `--gif out.gif` with Pillow installed for an animation).

## Replay

```sh
python3 tools/games/walkthrough.py replay miner_meteor        # asserts the `expect` lines
python3 -m unittest tools.games.test_walkthrough_replay  # all games; skips without Hatari/TOS/PRG
```

## Status

**Scripted, not yet recorded.** The input script was generated from the controls documented in
`games.ini` and has not been checked against a running emulator in this repository's CI (which has no
emulator, TOS image or built games). Treat the `expect` lines as the first thing to confirm; replace the
generic script with one that actually plays the game's first level, then run `replay` and commit the
screenshots.
