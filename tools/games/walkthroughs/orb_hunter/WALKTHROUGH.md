# Orb Hunter: walkthrough

## Overview

Cavern exploration: rooms, power-ups and bosses. Sound effects only, unless you add your own build/MUSIC.MOD.

Machine: **ste**, program `ORBHUNTR.PRG` (game id `orb_hunter` in `atari_st_games/games.ini`).

## Controls

- Cursor keys / WASD or joystick: move
- Up: jump / aim up, down: roll form
- Space / Alt / fire: shoot, Return: start, Esc: quit

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

1. The title screen with the controls
2. Fire starts the game in the first cavern
3. Run, jump and shoot through the caverns

## Screenshots

**title**: The title screen with the controls

![title](screenshots/title.png)

**started**: Fire starts the game in the first cavern

![started](screenshots/started.png)

**playing**: Run, jump and shoot through the caverns

![playing](screenshots/playing.png)

## Replay

```sh
python3 tools/games/walkthrough.py replay orb_hunter --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_orb_hunter   # starts Hatari itself
```

## Status

**Recorded on: Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games at 281551e98e81.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
