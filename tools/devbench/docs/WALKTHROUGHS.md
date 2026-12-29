# Game walkthroughs

Every game in `atari_st_games/games.ini` has a directory
[`tools/games/walkthroughs/<game id>/`](../../games/walkthroughs/INDEX.md) with

* `WALKTHROUGH.md` — overview, controls, the captions in order, screenshots, how to replay, **status**;
* `walkthrough.inputs` — the replayable, captioned input script (grammar below);
* `screenshots/` — images taken by playing the script.

The DevBench arcade shows **Watch walkthrough** on a game that has one: it
starts the game, plays the script on the live emulator and shows the current
caption in a bar at the bottom of the page (**Stop walkthrough** ends it).

Design follows c64_dev's walkthroughs (WALKTHROUGH.md + inputs script + replay test);
the input vocabulary is the ST's: keys, joystick port 1, mouse, frame-exact `run`.

## The recorded sample: `dbtest`

Per-game walkthroughs are **out of scope for RETROKIT-14** and live in RETROKIT-26. What this
ticket delivers is the tooling plus **one really recorded and replayed walkthrough**, on the
bundled debug-test program (`tools/devbench/testprog/dbtest.s`) in
`tools/games/samples/dbtest/` (kept apart from `walkthroughs/`, which is the per-game set).

It was recorded and is replayed against the repo's deterministic **fake agent**
(`tools/devbench/testkit.py`: a scripted 68000 behind the agent API; its `/screen` is a PNG
rendered from machine state), *not* on Hatari. That is stated in its `WALKTHROUGH.md`.

```sh
python3 tools/devbench/testkit.py                         # serve the fake agent, prints its port
python3 tools/games/walkthrough.py record dbtest --port N # play, save screenshots, rewrite WALKTHROUGH.md
python3 tools/games/walkthrough.py replay dbtest --port N # assert the expect lines (needs a fresh agent)
```

`record` needs a freshly started agent too, because the script assumes the program has not run yet.
`tools/games/test_walkthrough_sample.py` runs in CI: replay in a subprocess with a timeout (passes),
a failing `expect` (exit 1, names the line), an unresponsive server (killed, rc -9) and
"the committed screenshots and markdown equal a fresh record". The DevBench list shows `dbtest`
as a sample (`sample: true`, not playable: there is no ST program to launch for it).
The sample has no real-Hatari variant (no ST PRG exists for it); real-Hatari replay is `test_walkthrough_replay.WalkthroughReplay`, one test per game. Which games can be recorded where: `tools/games/walkthroughs/COVERAGE.md`.

## Status: the games

All 38 games are recorded on Hatari and replayed in Jenkins pr-check; see
[`COVERAGE.md`](../../games/walkthroughs/COVERAGE.md) for what a replay does and does not check, the pinned
inputs and how to re-record. `scaffold` still writes a generic, "not yet recorded" walkthrough for a new game.

## `walkthrough.inputs`

Line oriented, `#` starts a comment, errors name the line. Emulation is
deterministic: `run N` runs exactly N frames and pauses. `play`, `replay` and `record` take `--reset`,
which pauses, fast-forwards and cold-resets the emulator first (`/emu/reset` with `pause=1&seed=1`: it needs
a Hatari built from this repository). No frame runs until the script asks, so host speed does not decide how
far the boot has got, and `expect console` only sees what was printed after the reset.

This does not make runs pixel-identical. Recording all 38 games twice on one host, title shots matched, and
10 of the 114 shots, all taken after the first key press, differed (ace_pilot, canyon_rescue, emberkeep,
miner_meteor, planet_chomp, rotoball, void_trader, warden_keep). The cause is not established; the `expect`
lines passed both times. Do not write `expect` lines that need exact pixels or an exact in-game position.

```
caption <text>            shown while this part plays
run <frames>              emulate exactly that many frames
key <name> [frames]       held exactly N frames (default 2), released, 1 more frame (names: agent-api.md)
keydown <name> / keyup <name>
type <text>               ASCII; \n is Return
joy <dirs> [frames]       up,down,left,right,fire,none held N frames (default 10), released, 1 more; port 1
mouse <x> <y>  |  mouse rel <dx> <dy>
click [left|right] [<x> <y>]
shot <name>               screenshot (saved with --shots)
expect running | console "<text>" | screen_not_blank | screen_differs <shot> <shot>
expect mem <addr> <1|2|4> <==|!=|<|>> <value>
```

`key` and `joy` leave the emulator paused. `type`, `mouse` and `click` need emulated time the player does
not give them: do not use them in a recorded game walkthrough. A slow game may miss a short press; hold the
key that starts it for about 25 frames.

`expect` lines are checked by `replay` (and the replay tests), ignored by the
DevBench's "Watch" so a viewer is not interrupted. `screen_*` decode the screenshot PNG
with `zlib` (stdlib): "not blank" means more than one colour. `console` needs the program's
output on the TOS console (`--conout 2`) or through NatFeats (`--natfeats on`, what the games use).

Where it lives: the loader looks in `<game dir>/walkthrough/` first (so a walkthrough
can move into the game's own repository with no code change) and then in
`tools/games/walkthroughs/<id>/`. They are kept here because only this repository
could be changed.

## Tests

* `tools/games/test_walkthrough.py` (CI): grammar with line-numbered errors; the player's
  agent API calls, in order, against a fake agent; expectations pass and fail; every
  directory has the required sections, working image links and a parsable inputs file
  with a caption; `games.ids` matches the directories, and — when `games.ini` is
  reachable (`ATARI_GAMES_DIR`) — every game id has a walkthrough.
* `tools/games/test_walkthrough_sample.py` (CI): the sample, see above.
* `tools/devbench/test_walkthrough_api.py` (CI): `/api/walkthrough/*` with the fake agent.
* `tools/games/test_walkthrough_replay.py` (CI, `ci/walkthroughs.sh`): one test per game id; each replay
  runs in a **subprocess with a timeout** (a wedged emulator cannot hang the run). Without Hatari, TOS,
  the games checkout or the built PRG a test skips with the reason, or fails with
  `REQUIRE_WALKTHROUGH=1` (as in CI). `WALKTHROUGH_SHARD=i/n` runs every n-th game; `HATARI`,
  `AGENT_ROMS`, `AGENT_PORT` and `AGENT_LOG` say what to run and where.
* `tools/devbench/ui/test_walkthrough_ui.py` — the button and caption bar in Chromium
  (Playwright; skips without it).

MCP: `walkthrough_list`, `walkthrough_play`, `walkthrough_status`, `walkthrough_stop`.
