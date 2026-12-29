# Frank the Frog: walkthrough

## Overview

Help Frank across the road and the river, riding logs and lily-pad rafts, to reach the four ponds. The original's generated heavy-metal track on the YM2149.

Machine: **st**, program `FROG.PRG` (game id `frank_the_frog` in `atari_st_games/games.ini`).

## Controls

- Cursor keys or joystick: hop
- Space / Return / fire: start
- M: music on/off, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with Frank
2. Fire starts level 1: road below, river above
3. Hop forward and sideways towards the road

## Screenshots

**title**: The title screen with Frank

![title](screenshots/title.png)

**started**: Fire starts level 1: road below, river above

![started](screenshots/started.png)

**playing**: Hop forward and sideways towards the road

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay frank_the_frog --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_frank_the_frog   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
