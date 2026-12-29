# Emberkeep: walkthrough

## Overview

Top-down cavern explorer by lantern light: collect the runes, keep the lamp fuelled with oil, reach the exit portal. Falcon030 true colour. F1 on the title: demo of level 1.

Machine: **falcon**, program `EMBERKEE.PRG` (game id `emberkeep` in `atari_st_games/games.ini`).

## Controls

- Cursor keys / WASD or joystick: walk
- Space or fire: start / back to the title, F1: demo, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with the keys
2. Space begins: the lantern lights a small circle of the keep
3. Walk by lantern light

## Screenshots

**title**: The title screen with the keys

![title](screenshots/title.png)

**started**: Space begins: the lantern lights a small circle of the keep

![started](screenshots/started.png)

**playing**: Walk by lantern light

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay emberkeep --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_emberkeep   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
