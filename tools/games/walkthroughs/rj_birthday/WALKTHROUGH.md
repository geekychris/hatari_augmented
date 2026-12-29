# RJ's Birthday Bash: walkthrough

## Overview

Run RJ Mical's 70th birthday party across six rooms. Original party music, Happy Birthday and arcade voices on DMA sound.

Machine: **ste**, program `RJBDAY.PRG` (game id `rj_birthday` in `atari_st_games/games.ini`).

## Controls

- Cursor keys or joystick: move, Space / fire: act
- Title: H help, E guests, Q quit
- Esc: leave the party

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen
2. Fire starts the party in the foyer
3. Walk around and catch what falls

## Screenshots

**title**: The title screen

![title](screenshots/title.png)

**started**: Fire starts the party in the foyer

![started](screenshots/started.png)

**playing**: Walk around and catch what falls

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay rj_birthday --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_rj_birthday   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
