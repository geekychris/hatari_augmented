# Lunar Rider: walkthrough

## Overview

Moon buggy ride: jump craters, shoot rocks, reach the next zone. Scrolled with the STE blitter.

Machine: **ste**, program `LUNARRDR.PRG` (game id `lunar_rider` in `atari_st_games/games.ini`).

## Controls

- Left / right (or D): slow down / speed up
- Up, W, Space or joystick up: jump
- A or fire: shoot, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with the buggy and controls
2. Space starts zone 01: the buggy drives over the craters
3. Jump a crater and shoot

## Screenshots

**title**: The title screen with the buggy and controls

![title](screenshots/title.png)

**started**: Space starts zone 01: the buggy drives over the craters

![started](screenshots/started.png)

**playing**: Jump a crater and shoot

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay lunar_rider --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_lunar_rider   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
