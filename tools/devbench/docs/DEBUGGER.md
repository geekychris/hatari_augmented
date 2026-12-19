# The DevBench debugger

`/debug` (REST: `/api/debug/*`, MCP: `dbg_*`) is a source-level debugger for
the Atari ST kit, ported from the c64_dev DevBench design. It is entirely host
side (stdlib Python plus static web files): it talks to Hatari only through the
existing [agent API](../../../doc/agent-api.md) (`/debug/*`, `/cpu/*`, `/mem`,
`/state/*`, `/emu/run`, `/debug/cmd info ...`). The emulator is not modified.

Start the DevBench (`tools/devbench/run.sh`), Play a game from the arcade (or
start Hatari with a program), open **Debug**, press **Attach**.

## What it does

| | |
|---|---|
| Run / Pause | `F5` / `F6`. While running the page polls; breakpoint hits appear by themselves. |
| Step into / over / out | `F11` / `F10` / `Shift+F11`. Over and out set a one-shot conditional breakpoint at the return address **with an `a7` test**, so recursion returns to the right frame. |
| Line | steps over one source line (calls run to completion); `line_into` (REST/MCP) enters calls. Needs debug info; otherwise it steps one instruction. |
| Run to cursor | click a source line or a disassembly row, then *Run to cursor*. |
| Run N frames | `POST /api/debug/run {"frames": N}`: exactly N emulated frames, deterministic. |
| Source view | C and asm from the debug info (below); click the gutter for a breakpoint; the current line is highlighted; a file chooser lists every file in the line table. Source files are served only from the program's project directory, and only source-like extensions. |
| Registers | d0–d7, a0–a7, pc, sr, usp, flags; registers changed since the previous stop are red. |
| Call stack | a6 link chain, then a scan of the stack for return addresses (below). Best effort, marked `(guess)` when it is a guess. |
| Memory | hex + ASCII + nearest symbol; the I/O area (`$ff0000`+) needs *allow I/O area* because reads there have side effects (agent-api.md). Writing memory or registers is available over REST/MCP. |
| Watch expressions | `d0 + 1`, `word(counter)`, `*a7`, `fz`, `byte(p) & 0x80`… C-like, evaluated by a small parser (no `eval`); symbols come from the PRG. Values that changed since the last stop are highlighted. |
| Breakpoints | at `file:line`, address or symbol, optional condition, optional `once`. |
| Watchpoints | **write**: a native conditional breakpoint `(addr).w ! (addr).w` (fast). **read** and **read/write**: host single-stepping with the effective addresses decoded by `m68k_dis` — Hatari has no data-access breakpoints. That is slow (one HTTP round trip per instruction) and bounded (`bound`, default 5000 instructions); use it for short searches. |
| Hardware | Shifter (palette swatches, resolution, video base, sync), MFP (enables, pending, timers with rates, vector), Blitter, STE DMA sound, Falcon Videl, YM2149, Crossbar, IKBD/ACIA. Registers are read only from `hwinspect.SAFE_READS` (no side effects); YM/Crossbar/IKBD/ACIA/video show Hatari's own `info <topic>` text, since their registers can't be read safely. |
| Reverse | see below. |

## Conditions

`cond` is C-like (`d0 == 3 && word(counter) > 2`). Simple conditions — comparisons
(`==`, `!=`, `<`, `>`) of registers, numbers, symbols and `byte/word/long` of a
constant address, joined by `&&` — are translated to Hatari's own condition
syntax and evaluated natively. Anything else (`<=`, `>=`, `||`, arithmetic,
register-indirect memory, flags) is evaluated **on the host**: the native
breakpoint stops, the host evaluates the condition, and a false result
resumes automatically (slower for hot addresses). The breakpoint list marks
these `(host)`.

## Debug info

Looked for next to the PRG, in this order:

1. `<name>.lines.json` — `{"version":1,"lines":[[offset,"file.c",line],…],"functions":[{"name","start","end","file","line"}]}`, offsets from the start of text. Hand-made or generated; this is what the tests use (`testprog/`).
2. `<name>.elf` read with `m68k-atari-mintelf-objdump --dwarf=decodedline` and `nm` (the game built with `EXTRA_CFLAGS=-g`; the games' own Makefiles build without `-g`).
3. nothing: the page says so and the disassembly view (with the nearest symbol) is used. Everything else still works.

The load address comes from Hatari's `e TEXT`. **Unverified here:** the
toolchain could not be fetched in the environment this was written in, so the
ELF path (decodedline/nm parsing) is tested only against recorded text of the
documented formats, and `testprog/Makefile` has never been run. Report a
mismatch rather than working around it.

## Call stack

`callstack.py` follows the **a6 chain** (`link a6`), accepting a link only if the
return address is preceded by a `jsr`/`bsr` that ends exactly there (decoded with
`m68k_dis`). Without frame pointers (`-fomit-frame-pointer`, the games'
default) it **scans the stack** for words that pass the same test; those frames
are `guess` (they can miss frames or, rarely, include a stale return address).
At the first instruction of a function (symbol/line-table start) the return
address is read from `[a7]`.

## Reverse step

Before every forward action (step, run, run to…) the debugger saves a snapshot
with `/state/save` into a temporary ring (at most 64, and under a byte budget).
*Reverse* loads the newest one with `/state/load` and tells you whether the
CPU landed exactly on the saved stop (registers compared). The ring is **cleared**
when the host changes the machine from here (memory or register writes), so you
can never go "back" into a state that no longer leads to where you are. Not
supported: reverse-continue, going back across emulator input.

**Unverified:** the agent API documents that `/state/load` "takes one frame".
Without a built emulator here I could not check whether that frame moves the PC
off the saved stop. If it does, *Reverse* still restores the snapshot but reports
`exact: false` and what it landed on, instead of pretending. The planned fix, an
opt-in `exact=1` on `/state/load`, was **not** implemented because it cannot be
tested without Hatari; check `exact` first when you try it.

## REST and MCP

`GET state`, `POST attach|pause|resume|reverse`, `POST step {"kind": "into|over|out|line|line_into"}`,
`POST run {"to": {"file","line"}|{"addr"}}` or `{"frames": N}`,
`GET|POST|DELETE breakpoints|watchpoints|exprs`, `POST watchpoints/run`,
`GET|POST memory`, `POST regs`, `GET source|files|symbols|hw|panels` — all under
`/api/debug/`. Errors: 400 bad input, 404 unknown id/file/line, 409 CPU not
stopped, 502 Hatari not answering. MCP tools: `dbg_state`, `dbg_pause`,
`dbg_resume`, `dbg_step`, `dbg_run_to`, `dbg_run_frames`, `dbg_reverse`,
`dbg_breakpoint(s)`, `dbg_watchpoint`, `dbg_watch`, `dbg_memory`, `dbg_regs`,
`dbg_source`, `dbg_hw` (see [README](../README.md) for `mcp_server.py`).

## Tests

* stdlib (run by CI): `test_expr`, `test_debuginfo`, `test_callstack`, `test_debugger`, `test_hwinspect`, `test_debug_api`, `test_mcp`. They run the real debugger code against `testkit.FakeCpu` — a scripted 68000 that executes the instruction kinds of the `testprog/dbtest` fixture (nested and recursive calls, a global counter, a hardware poke, a loop) behind a fake agent API.
* `ui/test_debugger_ui.py` drives `/debug` in Chromium with Playwright against that same fixture (attach, line breakpoint with a condition, step into/over/out, call stack, line step, run to cursor, reverse, watch expression, write watchpoint, memory viewer with symbol, hardware inspector). It skips without Playwright or a Chromium and is not run in CI: `python3 -m venv v && v/bin/pip install playwright && v/bin/python tools/devbench/ui/test_debugger_ui.py` (`DEVBENCH_CHROMIUM=/path` to use an installed browser, `DEVBENCH_UI_SHOTS=dir` for screenshots). It has **not** been run against a real Hatari: a "live mode" is not implemented.
