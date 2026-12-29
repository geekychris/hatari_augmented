# Uranus Lander: walkthrough

## Overview

Land on the pads of Uranus without running out of fuel. YM2149 sound and music. Has an autopilot (see the README).

Machine: **st**, program `URANUS.PRG` (game id `uranus_lander` in `atari_st_games/games.ini`).

## Controls

- Cursor keys / A,D or joystick: rotate
- Space / W, fire or up: thrust
- M: music on/off, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with the top scores table
2. Fire starts level 1: the lander hangs above the landing pads
3. Rotate and give short bursts of thrust on the way down

## Screenshots

**title**: The title screen with the top scores table

![title](screenshots/title.png)

**started**: Fire starts level 1: the lander hangs above the landing pads

![started](screenshots/started.png)

**playing**: Rotate and give short bursts of thrust on the way down

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay uranus_lander --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_uranus_lander   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
