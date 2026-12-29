# Void Trader: walkthrough

## Overview

Space combat and trading in filled 3D. Earn 5000 credits to win. Falcon030 true colour.

Machine: **falcon**, program `VTRADER.PRG` (game id `void_trader` in `atari_st_games/games.ini`).

## Controls

- W/S pitch, A/D yaw, Q/E roll, R/F thrust
- Space: fire / start, Tab: dock, U: undock
- Docked: W/S select, B buy, N sell, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen: trade, fight and earn 5000 credits
2. Space launches into open space
3. Thrust, pitch and fire on the pirates

## Screenshots

**title**: The title screen: trade, fight and earn 5000 credits

![title](screenshots/title.png)

**started**: Space launches into open space

![started](screenshots/started.png)

**playing**: Thrust, pitch and fire on the pirates

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay void_trader --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_void_trader   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
