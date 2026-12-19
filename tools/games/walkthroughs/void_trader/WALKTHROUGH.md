# Void Trader: walkthrough

## Overview

Space combat and trading in filled 3D. Earn 5000 credits to win. Falcon030 true colour.

Machine: **falcon**, program `VTRADER.PRG` (game id `void_trader` in `atari_st_games/games.ini`).

## Controls

- W/S pitch, A/D yaw, Q/E roll, R/F thrust
- Space: fire / start, Tab: dock, U: undock
- Docked: W/S select, B buy, N sell, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. Void Trader: the game boots to its title screen
2. Start the game (space)
3. Move with the joystick: left, right, up
4. Fire

## Screenshots

None are checked in yet: they are produced by playing the script with the emulator,

```sh
python3 tools/games/walkthrough.py play void_trader --shots tools/games/walkthroughs/void_trader/screenshots
```

(`title`, `started`, `playing`; add `--gif out.gif` with Pillow installed for an animation).

## Replay

```sh
python3 tools/games/walkthrough.py replay void_trader        # asserts the `expect` lines
python3 -m unittest tools.games.test_walkthrough_replay  # all games; skips without Hatari/TOS/PRG
```

## Status

**Scripted, not yet recorded.** The input script was generated from the controls documented in
`games.ini` and has not been checked against a running emulator in this repository's CI (which has no
emulator, TOS image or built games). Treat the `expect` lines as the first thing to confirm; replace the
generic script with one that actually plays the game's first level, then run `replay` and commit the
screenshots.
