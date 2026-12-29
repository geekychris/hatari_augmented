# Orbital Patrol: walkthrough

## Overview

Side-scrolling planet defence: protect the humans from abductors. Original MOD music on the STE's DMA sound.

Machine: **ste**, program `OPATROL.PRG` (game id `orbital_patrol` in `atari_st_games/games.ini`).

## Controls

- Cursor keys, WASD or joystick: fly
- Space, Alt, Shift or fire: shoot
- Z: smart bomb, H or X: hyperspace, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with the controls and high score
2. Fire starts wave 1 above the planet surface
3. Fly and fire along the landscape

## Screenshots

**title**: The title screen with the controls and high score

![title](screenshots/title.png)

**started**: Fire starts wave 1 above the planet surface

![started](screenshots/started.png)

**playing**: Fly and fire along the landscape

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay orbital_patrol --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_orbital_patrol   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
