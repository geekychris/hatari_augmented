# Emberkeep: walkthrough

## Overview

Top-down cavern explorer by lantern light: collect the runes, keep the lamp fuelled with oil, reach the exit portal. Falcon030 true colour. F1 on the title: demo of level 1.

Machine: **falcon**, program `EMBERKEE.PRG` (game id `emberkeep` in `atari_st_games/games.ini`).

## Controls

- Cursor keys / WASD or joystick: walk
- Space or fire: start / back to the title, F1: demo, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. Emberkeep: the game boots to its title screen
2. Start the game (space)
3. Move with the joystick: left, right
4. Fire

## Screenshots

None are checked in yet: they are produced by playing the script with the emulator,

```sh
python3 tools/games/walkthrough.py play emberkeep --shots tools/games/walkthroughs/emberkeep/screenshots
```

(`title`, `started`, `playing`; add `--gif out.gif` with Pillow installed for an animation).

## Replay

```sh
python3 tools/games/walkthrough.py replay emberkeep        # asserts the `expect` lines
python3 -m unittest tools.games.test_walkthrough_replay  # all games; skips without Hatari/TOS/PRG
```

## Status

**Scripted, not yet recorded.** The input script was generated from the controls documented in
`games.ini` and has not been checked against a running emulator in this repository's CI (which has no
emulator, TOS image or built games). Treat the `expect` lines as the first thing to confirm; replace the
generic script with one that actually plays the game's first level, then run `replay` and commit the
screenshots.
