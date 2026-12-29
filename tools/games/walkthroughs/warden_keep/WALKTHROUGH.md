# Warden Keep: walkthrough

## Overview

Isometric room adventure: push the barrels and collect the three jewels. Falcon030 true colour.

Machine: **falcon**, program `WARDEN.PRG` (game id `warden_keep` in `atari_st_games/games.ini`).

## Controls

- Cursor keys, WASD, IJKL, keypad 8/4/6/2 or joystick: step one
- tile (held keys repeat)
- Space, Return, Enter or fire: start / back; Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with the keys
2. Space begins in the isometric keep
3. Step from tile to tile towards the jewels

## Screenshots

**title**: The title screen with the keys

![title](screenshots/title.png)

**started**: Space begins in the isometric keep

![started](screenshots/started.png)

**playing**: Step from tile to tile towards the jewels

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay warden_keep --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_warden_keep   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
