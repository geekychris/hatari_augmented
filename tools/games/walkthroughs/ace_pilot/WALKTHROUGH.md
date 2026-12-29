# Ace Pilot: walkthrough

## Overview

3D wireframe biplane dogfights, Blue Danube MOD music. Split-screen two players. Falcon030 true colour.

Machine: **falcon**, program `ACEPILOT.PRG` (game id `ace_pilot` in `atari_st_games/games.ini`).

## Controls

- Cursor keys / WASD or joystick: fly, Space: shoot
- Q / E: throttle, P (title): display mode
- F1 / F2: 1 or 2 players, Esc: title / quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen
2. Space starts wave 1 over the wireframe ground
3. Bank and fire the guns

## Screenshots

**title**: The title screen

![title](screenshots/title.png)

**started**: Space starts wave 1 over the wireframe ground

![started](screenshots/started.png)

**playing**: Bank and fire the guns

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay ace_pilot --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_ace_pilot   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
