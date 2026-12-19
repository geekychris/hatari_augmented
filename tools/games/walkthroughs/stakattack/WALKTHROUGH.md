# StakAttack: walkthrough

## Overview

Falling-gem puzzle in a 12 x 19 well, with original MOD music.

Machine: **ste**, program `STAKATTK.PRG` (game id `stakattack` in `atari_st_games/games.ini`).

## Controls

- Cursor keys / WASD or joystick: move, up / W: rotate
- Down / S: soft drop, Space / fire: hard drop
- P: pause, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. StakAttack: the game boots to its title screen
2. Start the game (space)
3. Move with the joystick: left, right, up
4. Fire

## Screenshots

None are checked in yet: they are produced by playing the script with the emulator,

```sh
python3 tools/games/walkthrough.py play stakattack --shots tools/games/walkthroughs/stakattack/screenshots
```

(`title`, `started`, `playing`; add `--gif out.gif` with Pillow installed for an animation).

## Replay

```sh
python3 tools/games/walkthrough.py replay stakattack        # asserts the `expect` lines
python3 -m unittest tools.games.test_walkthrough_replay  # all games; skips without Hatari/TOS/PRG
```

## Status

**Scripted, not yet recorded.** The input script was generated from the controls documented in
`games.ini` and has not been checked against a running emulator in this repository's CI (which has no
emulator, TOS image or built games). Treat the `expect` lines as the first thing to confirm; replace the
generic script with one that actually plays the game's first level, then run `replay` and commit the
screenshots.
