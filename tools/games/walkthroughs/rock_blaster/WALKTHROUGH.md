# Rock Blaster: walkthrough

## Overview

Vector space shooter: blast the drifting rocks.

Machine: **ste**, program `ROCKBLST.PRG` (game id `rock_blaster` in `atari_st_games/games.ini`).

## Controls

- Cursor keys, A/Z, D/C or joystick: rotate
- Up, W or joystick up: thrust
- Space, Alt or fire: shoot, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with the key list
2. Fire starts level 1: the ship sits among the rocks
3. Turn, thrust and shoot

## Screenshots

**title**: The title screen with the key list

![title](screenshots/title.png)

**started**: Fire starts level 1: the ship sits among the rocks

![started](screenshots/started.png)

**playing**: Turn, thrust and shoot

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay rock_blaster --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_rock_blaster   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
