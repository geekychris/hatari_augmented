# Rolling Steel: walkthrough

## Overview

Roll a marble down six floating isometric courses against one clock. Needs an accelerated Falcon (68060).

Machine: **falcon**, program `ROLLSTL.PRG` (game id `rolling_steel` in `atari_st_games/games.ini`).

## Controls

- Cursor keys or joystick: push, Z / X: turn the view
- +/-: zoom, C + up/down: tilt, F: display mode (fast / depth buffer)
- P: pause, Esc: quit
- Title: up/down course, left/right players, C music, Space: start

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen lists the six courses
2. Space starts course 1, Warm-up, against the clock
3. Push the ball along the course

## Screenshots

**title**: The title screen lists the six courses

![title](screenshots/title.png)

**started**: Space starts course 1, Warm-up, against the clock

![started](screenshots/started.png)

**playing**: Push the ball along the course

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay rolling_steel --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_rolling_steel   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
