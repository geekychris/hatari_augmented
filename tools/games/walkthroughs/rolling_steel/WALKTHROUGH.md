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

1. Rolling Steel: the game boots to its title screen
2. Start the game (space)
3. Move with the joystick: left, right, up
4. Fire

## Screenshots

None are checked in yet: they are produced by playing the script with the emulator,

```sh
python3 tools/games/walkthrough.py play rolling_steel --shots tools/games/walkthroughs/rolling_steel/screenshots
```

(`title`, `started`, `playing`; add `--gif out.gif` with Pillow installed for an animation).

## Replay

```sh
python3 tools/games/walkthrough.py replay rolling_steel        # asserts the `expect` lines
python3 -m unittest tools.games.test_walkthrough_replay  # all games; skips without Hatari/TOS/PRG
```

## Status

**Scripted, not yet recorded.** The input script was generated from the controls documented in
`games.ini` and has not been checked against a running emulator in this repository's CI (which has no
emulator, TOS image or built games). Treat the `expect` lines as the first thing to confirm; replace the
generic script with one that actually plays the game's first level, then run `replay` and commit the
screenshots.
