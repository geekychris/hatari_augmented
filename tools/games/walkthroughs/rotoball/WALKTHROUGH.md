# Rotoball: walkthrough

## Overview

Split-screen futuristic ball sport against the computer: grab the ball and carry it over the goal line. 90-second matches. Falcon030 true colour.

Machine: **falcon**, program `ROTOBALL.PRG` (game id `rotoball` in `atari_st_games/games.ini`).

## Controls

- W/S or cursor up/down: forward / back
- A/D or cursor left/right: strafe; joystick works too
- Space: start / play again; Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The split screen kick-off with the title
2. Space starts the match: one view for each player
3. Drive and strafe after the ball

## Screenshots

**title**: The split screen kick-off with the title

![title](screenshots/title.png)

**started**: Space starts the match: one view for each player

![started](screenshots/started.png)

**playing**: Drive and strafe after the ball

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay rotoball --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_rotoball   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
