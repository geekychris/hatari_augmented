# Pea Shooter Blast: walkthrough

## Overview

Side-scrolling tank action over three levels. Original MOD music on the STE's DMA sound.

Machine: **ste**, program `PEASHOOT.PRG` (game id `pea_shooter_blast` in `atari_st_games/games.ini`).

## Controls

- A/D, cursor keys or joystick: move
- W, up or joystick up: jump
- Space, Alt or fire: shoot (one shot per press), Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with the controls
2. Fire starts level 1
3. Drive right, jump and shoot

## Screenshots

**title**: The title screen with the controls

![title](screenshots/title.png)

**started**: Fire starts level 1

![started](screenshots/started.png)

**playing**: Drive right, jump and shoot

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay pea_shooter_blast --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_pea_shooter_blast   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
