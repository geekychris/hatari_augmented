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

1. The title screen
2. Fire starts stage 1: the first piece falls into the well
3. Move the piece, rotate it and drop it

## Screenshots

**title**: The title screen

![title](screenshots/title.png)

**started**: Fire starts stage 1: the first piece falls into the well

![started](screenshots/started.png)

**playing**: Move the piece, rotate it and drop it

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay stakattack --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_stakattack   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
