# Miner Meteor: walkthrough

## Overview

Single-screen platformer: collect the keys, reach the exit before the air runs out. Falcon030 true colour. F1 on the title: demo of level 1.

Machine: **falcon**, program `MINER.PRG` (game id `miner_meteor` in `atari_st_games/games.ini`).

## Controls

- Cursor left/right, A/D or joystick: walk
- Space, cursor up or fire: jump (Space / fire: start, back)
- F1: demo, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with the keys
2. Space starts level 1: four keys and the exit gate
3. Walk and jump towards the keys

## Screenshots

**title**: The title screen with the keys

![title](screenshots/title.png)

**started**: Space starts level 1: four keys and the exit gate

![started](screenshots/started.png)

**playing**: Walk and jump towards the keys

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay miner_meteor --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_miner_meteor   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
