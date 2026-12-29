# Spectral Keep: walkthrough

## Overview

Isometric flip-screen adventure: three keeps, 24 rooms. Carry the relics to the throne. Falcon030 true colour.

Machine: **falcon**, program `SPECKEEP.PRG` (game id `spectral_keep` in `atari_st_games/games.ini`).

## Controls

- Cursor keys / WASD or joystick: walk, Space: jump / start
- Title: up/down keep, C controls, M music. P: pause, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen: choose one of three keeps
2. Space enters The Gatehouse
3. Walk across the first room and jump

## Screenshots

**title**: The title screen: choose one of three keeps

![title](screenshots/title.png)

**started**: Space enters The Gatehouse

![started](screenshots/started.png)

**playing**: Walk across the first room and jump

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay spectral_keep --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_spectral_keep   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
