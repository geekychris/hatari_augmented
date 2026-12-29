# Sky Knights: walkthrough

## Overview

Aerial jousting on winged mounts, one or two players. Strike from above, grab the pods before they hatch.

Machine: **ste**, program `SKYKNGHT.PRG` (game id `sky_knights` in `atari_st_games/games.ini`).

## Controls

- P1: cursor keys / A,D move, up / W / Space flap
- P2: joystick, up or fire flaps
- F1 / F2: 1 or 2 players, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen: F1 for one player, F2 for two
2. F1 starts a one player game
3. Flap and steer with the keyboard

## Screenshots

**title**: The title screen: F1 for one player, F2 for two

![title](screenshots/title.png)

**started**: F1 starts a one player game

![started](screenshots/started.png)

**playing**: Flap and steer with the keyboard

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay sky_knights --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_sky_knights   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
