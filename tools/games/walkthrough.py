#!/usr/bin/env python3
"""Game walkthroughs: replayable, captioned input scripts for the Atari ports.

    python3 tools/games/walkthrough.py check                  # validate every walkthrough
    python3 tools/games/walkthrough.py play uranus_lander     # run it on the Hatari agent API
    python3 tools/games/walkthrough.py play uranus_lander --shots DIR [--gif out.gif]
    python3 tools/games/walkthrough.py replay uranus_lander   # play and assert the `expect` lines
    python3 tools/games/walkthrough.py scaffold [--ini games.ini]   # (re)generate missing files
    python3 tools/games/walkthrough.py record dbtest          # play, save shots, rewrite WALKTHROUGH.md
    python3 tools/games/walkthrough.py index                  # write walkthroughs/INDEX.md

A walkthrough is a directory ``walkthroughs/<game id>/`` with ``WALKTHROUGH.md``,
``walkthrough.inputs`` and ``screenshots/``.  The inputs file is line oriented
(``#`` starts a comment):

    caption <text>              shown while this part plays (DevBench "Watch walkthrough")
    run <frames>                emulate exactly that many frames (deterministic), then pause
    key <name> [frames]         held for exactly N frames (default 2), released, 1 more frame run;
                                leaves the emulator paused.  names as in agent-api.md
    keydown <name> / keyup <name>
    type <text>                 ASCII text
    joy <dirs> [frames]         up,down,left,right,fire,none; held for N frames (default 10),
                                released, 1 more frame run; leaves the emulator paused
    mouse <x> <y>               absolute;  ``mouse rel <dx> <dy>`` relative
    click [left|right] [<x> <y>]
    shot <name>                 take a screenshot (kept in memory; saved with --shots)
    expect running              the emulator answers and is not stopped in the debugger
    expect console "<text>"     the program's console output contains text (needs --conout 2)
    expect screen_not_blank     the current screen has more than one colour
    expect screen_differs <shot> <shot>   two earlier shots are not identical
    expect mem <addr> <1|2|4> <==|!=|<|>> <value>

``--reset`` (play, replay, record) cold-resets the emulator, leaves it paused (no frame runs until
the script asks) and reseeds its random jitter, so that where a run starts does not depend on
how fast the host is.  In-game screenshots can still differ slightly between runs.

Only the standard library; PNG shots are decoded with zlib for the screen checks.
Emulator runs belong in a subprocess with a timeout (``replay_subprocess``): a wedged
emulator must not hang the caller.
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "walkthroughs")
SAMPLES = os.path.join(HERE, "samples")      # sample projects (not games: not in games.ids)
MAX_FRAMES = 200000
EXIT_DEADLINE = 124                          # a replay child that reached its --deadline
KILL_GRACE = 10                              # seconds after that before the parent kills it
SAMPLE_EMULATOR = "the deterministic fake agent (tools/devbench/testkit.py) running dbtest"
GAME_EMULATOR = "Hatari built from this repository, EmuTOS 1.4, geekychris/atari_st_games"


class ParseError(ValueError):
    def __init__(self, line, msg):
        super().__init__("line %d: %s" % (line, msg))
        self.line, self.msg = line, msg


class ExpectFailed(AssertionError):
    pass


class Step:
    def __init__(self, line, op, **kw):
        self.line, self.op, self.kw = line, op, kw

    def __repr__(self):
        return "Step(%d, %s, %r)" % (self.line, self.op, self.kw)


DIRS = {"up", "down", "left", "right", "fire", "none"}
KEY = re.compile(r"^(?:[a-z0-9_+\-]+|0x[0-9a-f]{1,2}|.)$", re.I)
OPS = {"==", "!=", "<", ">"}


def _int(tok, line, what, lo=0, hi=None):
    try:
        v = int(tok, 0)
    except ValueError:
        raise ParseError(line, "%s: a number, got %r" % (what, tok))
    if v < lo or (hi is not None and v > hi):
        raise ParseError(line, "%s out of range (%d..%s)" % (what, lo, hi if hi is not None else "..."))
    return v


def parse(text):
    """Text of a walkthrough.inputs -> [Step].  Raises ParseError with the line number."""
    steps = []
    for n, raw in enumerate(text.splitlines(), 1):
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        op, _, rest = s.partition(" ")
        op = op.lower()
        rest = rest.strip()
        if op == "caption":
            if not rest:
                raise ParseError(n, "caption needs text")
            steps.append(Step(n, "caption", text=rest))
            continue
        try:
            t = shlex.split(rest, comments=True)
        except ValueError as e:
            raise ParseError(n, str(e))
        if op == "run":
            if len(t) != 1:
                raise ParseError(n, "run <frames>")
            steps.append(Step(n, "run", frames=_int(t[0], n, "frames", 1, MAX_FRAMES)))
        elif op in ("key", "keydown", "keyup"):
            if not t or len(t) > (2 if op == "key" else 1) or not KEY.match(t[0]):
                raise ParseError(n, "%s <key>%s" % (op, " [frames]" if op == "key" else ""))
            kw = {"key": t[0]}
            if op == "key":
                kw["frames"] = _int(t[1], n, "frames", 1, 1000) if len(t) > 1 else 2
            steps.append(Step(n, op, **kw))
        elif op == "type":
            if not rest:
                raise ParseError(n, "type <text>")
            steps.append(Step(n, "type", text=rest.replace("\\n", "\n").replace("\\t", "\t")))
        elif op == "joy":
            if not t or len(t) > 2:
                raise ParseError(n, "joy <dir,dir,...> [frames]")
            dirs = t[0].lower().split(",")
            bad = [d for d in dirs if d not in DIRS]
            if bad:
                raise ParseError(n, "unknown direction %s (up down left right fire none)" % ",".join(bad))
            steps.append(Step(n, "joy", dirs=",".join(dirs), frames=_int(t[1], n, "frames", 1, 100000) if len(t) > 1 else 10))
        elif op == "mouse":
            if t[:1] == ["rel"] and len(t) == 3:
                steps.append(Step(n, "mouse", dx=_int(t[1], n, "dx", -2000, 2000), dy=_int(t[2], n, "dy", -2000, 2000)))
            elif len(t) == 2:
                steps.append(Step(n, "mouse", x=_int(t[0], n, "x", 0, 2000), y=_int(t[1], n, "y", 0, 2000)))
            else:
                raise ParseError(n, "mouse <x> <y> | mouse rel <dx> <dy>")
        elif op == "click":
            btn = "left"
            if t and t[0] in ("left", "right"):
                btn, t = t[0], t[1:]
            if len(t) not in (0, 2):
                raise ParseError(n, "click [left|right] [<x> <y>]")
            kw = {"button": btn}
            if t:
                kw.update(x=_int(t[0], n, "x", 0, 2000), y=_int(t[1], n, "y", 0, 2000))
            steps.append(Step(n, "click", **kw))
        elif op == "shot":
            if len(t) != 1 or not re.fullmatch(r"[A-Za-z0-9_\-]{1,40}", t[0]):
                raise ParseError(n, "shot <name> (letters, digits, _ and -)")
            steps.append(Step(n, "shot", name=t[0]))
        elif op == "expect":
            steps.append(_parse_expect(n, t))
        else:
            raise ParseError(n, "unknown directive %r" % op)
    return steps


def _parse_expect(n, t):
    if not t:
        raise ParseError(n, "expect <what>")
    k = t[0]
    if k == "running" and len(t) == 1:
        return Step(n, "expect", kind="running")
    if k == "console" and len(t) == 2:
        return Step(n, "expect", kind="console", text=t[1])
    if k == "screen_not_blank" and len(t) == 1:
        return Step(n, "expect", kind="screen_not_blank")
    if k == "screen_differs" and len(t) == 3:
        return Step(n, "expect", kind="screen_differs", a=t[1], b=t[2])
    if k == "mem" and len(t) == 5:
        if t[3] not in OPS:
            raise ParseError(n, "operator: one of == != < >")
        if t[2] not in ("1", "2", "4"):
            raise ParseError(n, "size: 1, 2 or 4")
        return Step(n, "expect", kind="mem", addr=_int(t[1], n, "address", 0, 0xFFFFFFFF),
                    size=_int(t[2], n, "size", 1, 4), cmp=t[3], value=_int(t[4], n, "value", 0, 0xFFFFFFFF))
    raise ParseError(n, "unknown or malformed expect %r" % " ".join(t))


def validate(steps):
    """Cross-checks parse() cannot do: shots named before use, at least one caption."""
    shots, problems = set(), []
    if not any(s.op == "caption" for s in steps):
        problems.append("no caption line")
    for s in steps:
        if s.op == "shot":
            shots.add(s.kw["name"])
        if s.op == "expect" and s.kw["kind"] == "screen_differs":
            for nm in (s.kw["a"], s.kw["b"]):
                if nm not in shots:
                    problems.append("line %d: shot %r is not taken before this line" % (s.line, nm))
    return problems


# -- PNG screen checks ------------------------------------------------------------
def png_pixels(data):
    """Raw scanlines (filters undone) of a non-interlaced 8-bit PNG: (width, height, channels, rows)."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    pos, idat, hdr = 8, b"", None
    while pos + 8 <= len(data):
        n, typ = struct.unpack(">L4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        pos += 12 + n
        if typ == b"IHDR":
            hdr = struct.unpack(">LLBBBBB", body)
        elif typ == b"IDAT":
            idat += body
        elif typ == b"IEND":
            break
    if not hdr:
        raise ValueError("PNG without IHDR")
    w, h, depth, ctype, _, _, interlace = hdr
    ch = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(ctype)
    if depth != 8 or interlace or ch is None:
        raise ValueError("unsupported PNG (need 8-bit, non-interlaced)")
    raw = zlib.decompress(idat)
    stride, rows, prev = w * ch, [], bytearray(w * ch)
    for y in range(h):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = line[i - ch] if i >= ch else 0
            b = prev[i]
            c = prev[i - ch] if i >= ch else 0
            if f == 1:
                line[i] = (line[i] + a) & 255
            elif f == 2:
                line[i] = (line[i] + b) & 255
            elif f == 3:
                line[i] = (line[i] + ((a + b) >> 1)) & 255
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(bytes(line))
        prev = line
    return w, h, ch, rows


def colour_count(png):
    w, h, ch, rows = png_pixels(png)
    seen = set()
    for r in rows:
        for x in range(0, len(r), ch):
            seen.add(r[x:x + ch])
            if len(seen) > 1:
                return len(seen)
    return len(seen)


def make_png(w, h, pixel):
    """Tiny PNG writer for tests/fakes: pixel(x, y) -> (r, g, b)."""
    raw = b"".join(b"\0" + b"".join(bytes(pixel(x, y)) for x in range(w)) for y in range(h))

    def chunk(t, d):
        c = struct.pack(">L", len(d)) + t + d
        return c + struct.pack(">L", zlib.crc32(t + d) & 0xFFFFFFFF)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">LLBBBBB", w, h, 8, 2, 0, 0, 0)) + \
        chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")


# -- the player -------------------------------------------------------------------
class HttpApi:
    """api(method, path, params) -> (status, content type, bytes) against the agent API."""

    def __init__(self, port, timeout=120):
        self.port, self.timeout = port, timeout

    def __call__(self, method, path, params=None):
        data = urllib.parse.urlencode(params).encode() if params and method != "GET" else None
        if params and method == "GET":
            path += "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=data, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return r.status, r.headers.get("Content-Type", ""), r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Content-Type", ""), e.read()


class Player:
    def __init__(self, api, shots_dir=None, on_event=None, stop=None, check_expects=True, console_since=0):
        self.api, self.shots_dir, self.on_event = api, shots_dir, on_event or (lambda *a: None)
        self.stop = stop or (lambda: False)
        self.check_expects = check_expects
        self.console_since = console_since      # `expect console` ignores what was printed before
        self.shots = {}
        self.log = []

    def call(self, method, path, params=None):
        status, _, body = self.api(method, path, params)
        if status >= 400:
            try:
                msg = json.loads(body).get("error", "")
            except ValueError:
                msg = body[:80]
            raise RuntimeError("agent %s %s -> %d %s" % (method, path, status, msg))
        return body

    def run(self, frames):
        self.call("POST", "/emu/run", {"frames": frames, "pause": 1})

    def hold(self, path, press, release, frames):
        """Input held for exactly `frames` emulated frames (works on a paused emulator)."""
        self.call("POST", path, press)
        try:
            self.run(frames)
        finally:
            self.call("POST", path, release)
        self.run(1)                             # let the program see the release

    def play(self, steps):
        captions = [s for s in steps if s.op == "caption"]
        ci = 0
        for i, s in enumerate(steps):
            if self.stop():
                self.on_event("stopped", i, len(steps), None)
                return False
            if s.op == "caption":
                ci += 1
                self.on_event("caption", i, len(steps), {"text": s.kw["text"], "n": ci, "of": len(captions)})
            else:
                self.on_event("step", i, len(steps), s)
            self.do(s)
        self.on_event("done", len(steps), len(steps), None)
        return True

    def do(self, s):
        k = s.kw
        if s.op == "caption":
            return
        if s.op == "run":
            self.run(k["frames"])
        elif s.op == "key":
            self.hold("/input/key", {"key": k["key"], "action": "down"},
                      {"key": k["key"], "action": "up"}, k["frames"])
        elif s.op in ("keydown", "keyup"):
            self.call("POST", "/input/key", {"key": k["key"], "action": s.op[3:]})
        elif s.op == "type":
            self.call("POST", "/input/type", {"text": k["text"]})
        elif s.op == "joy":
            self.hold("/input/joystick", {"port": 1, "dirs": k["dirs"], "frames": 0},
                      {"port": 1, "dirs": "none", "frames": 0}, k["frames"])
        elif s.op == "mouse":
            self.call("POST", "/input/mouse", {a: k[a] for a in ("x", "y", "dx", "dy") if a in k})
        elif s.op == "click":
            p = {"button": k["button"], "action": "click"}
            p.update({a: k[a] for a in ("x", "y") if a in k})
            self.call("POST", "/input/click", p)
        elif s.op == "shot":
            png = self.call("GET", "/screen")
            self.shots[k["name"]] = png
            if self.shots_dir:
                os.makedirs(self.shots_dir, exist_ok=True)
                with open(os.path.join(self.shots_dir, k["name"] + ".png"), "wb") as f:
                    f.write(png)
        elif s.op == "expect" and self.check_expects:
            self.expect(s)

    def fail(self, s, msg):
        raise ExpectFailed("line %d: %s" % (s.line, msg))

    def expect(self, s):
        k = s.kw
        kind = k["kind"]
        if kind == "running":
            st = json.loads(self.call("GET", "/status"))
            if st.get("state") == "stopped":
                self.fail(s, "the CPU is stopped in the debugger")
        elif kind == "console":
            text = json.loads(self.call("GET", "/console", {"since": self.console_since})).get("text", "")
            if k["text"] not in text:
                self.fail(s, "console does not contain %r" % k["text"])
        elif kind == "screen_not_blank":
            png = self.call("GET", "/screen")
            try:
                if colour_count(png) < 2:
                    self.fail(s, "the screen is blank (one colour)")
            except (ValueError, zlib.error) as e:
                self.fail(s, "cannot check the screen: %s" % e)
        elif kind == "screen_differs":
            a, b = self.shots.get(k["a"]), self.shots.get(k["b"])
            if a is None or b is None:
                self.fail(s, "shot not taken yet")
            if hashlib.sha1(a).digest() == hashlib.sha1(b).digest():
                self.fail(s, "screens %s and %s are identical" % (k["a"], k["b"]))
        elif kind == "mem":
            d = json.loads(self.call("GET", "/mem", {"addr": "0x%x" % k["addr"], "len": k["size"]}))
            v = int(d["hex"], 16)
            ok = {"==": v == k["value"], "!=": v != k["value"], "<": v < k["value"], ">": v > k["value"]}[k["cmp"]]
            if not ok:
                self.fail(s, "mem[$%x].%d = $%x, expected %s $%x" % (k["addr"], k["size"], v, k["cmp"], k["value"]))


def reset(api):
    """Cold-reset the emulator, paused and fast-forwarding, for a reproducible run.  Returns the
    console offset to pass as Player(console_since=...)."""
    pl = Player(api)
    pl.call("POST", "/emu/pause")
    pl.call("POST", "/emu/fastforward", {"on": 1})
    st = json.loads(pl.call("POST", "/emu/reset", {"type": "cold", "pause": 1, "seed": 1}))
    if st.get("state") != "paused":
        # a free-running emulator would make the run depend on how fast this host is
        raise RuntimeError("the emulator is %s after the reset: this Hatari ignores /emu/reset pause=1"
                           % st.get("state"))
    return json.loads(pl.call("GET", "/console", {"since": 0})).get("next", 0)


# -- files ---------------------------------------------------------------------------
REQUIRED_SECTIONS = ["Overview", "Controls", "Walkthrough", "Screenshots", "Replay", "Status"]


def locate(game_id, game_dir=None):
    """Directory holding the game's walkthrough: <game dir>/walkthrough (it can live with the game)
    or tools/games/walkthroughs/<id>."""
    cands = ([os.path.join(game_dir, "walkthrough")] if game_dir else []) + [os.path.join(ROOT, game_id),
                                                                              os.path.join(SAMPLES, game_id)]
    for c in cands:
        if os.path.exists(os.path.join(c, "walkthrough.inputs")):
            return c
    return None


def load(game_id, game_dir=None):
    d = locate(game_id, game_dir)
    if d is None:
        raise FileNotFoundError("no walkthrough for %s" % game_id)
    with open(os.path.join(d, "walkthrough.inputs"), encoding="utf-8") as f:
        steps = parse(f.read())
    return d, steps


def captions(steps):
    return [s.kw["text"] for s in steps if s.op == "caption"]


def markdown_sections(text):
    return re.findall(r"^## (.+?)\s*$", text, re.M)


def check_dir(d, strict_images=True):
    """Problems with one walkthrough directory (empty list: fine)."""
    problems = []
    md = os.path.join(d, "WALKTHROUGH.md")
    if not os.path.exists(md):
        return ["missing WALKTHROUGH.md"]
    with open(md, encoding="utf-8") as f:
        text = f.read()
    have = markdown_sections(text)
    problems += ["WALKTHROUGH.md lacks the section '%s'" % s for s in REQUIRED_SECTIONS if s not in have]
    for alt, target in re.findall(r"!\[([^\]]*)\]\(([^)]+)\)", text):
        if not target.startswith(("http://", "https://")) and not os.path.exists(os.path.join(d, target)):
            problems.append("image link %s does not exist" % target)
    try:
        with open(os.path.join(d, "walkthrough.inputs"), encoding="utf-8") as f:
            steps = parse(f.read())
        problems += validate(steps)
    except (OSError, ParseError) as e:
        problems.append("walkthrough.inputs: %s" % e)
    return problems


# -- scaffolding from games.ini ---------------------------------------------------------
def read_ini(path):
    import configparser
    cp = configparser.ConfigParser(interpolation=None)
    with open(path, encoding="utf-8") as f:
        cp.read_file(f)
    out = []
    for sec in cp.sections():
        if sec == "launcher":
            continue
        g = cp[sec]
        out.append({"id": sec, "title": g.get("title", sec), "machine": g.get("machine", "st"),
                    "program": g.get("program", ""), "description": " ".join(g.get("description", "").split()),
                    "controls": [c.strip() for c in g.get("controls", "").splitlines() if c.strip()]})
    return out


def script_for(g):
    """A generic first walkthrough from the documented controls: boot, title, start, a little play."""
    c = " ".join(g["controls"]).lower()
    start = "return" if "return" in c and "start" in c and "space" not in c.split("start")[0][-40:] else "space"
    moves = ["left", "right"]
    if re.search(r"\b(up|w)\b", c):
        moves.append("up")
    lines = [
        "# %s: scripted from the documented controls (see WALKTHROUGH.md, Status)" % g["title"],
        "caption %s: the game boots to its title screen" % g["title"],
        "run 200", "shot title", "expect running", "expect screen_not_blank",
        "caption Start the game (%s)" % start,
        "key %s" % start, "run 120", "shot started",
        "caption Move with the joystick: %s" % ", ".join(moves),
    ]
    for m in moves:
        lines += ["joy %s 25" % m, "run 10"]
    lines += ["caption Fire", "joy fire 8", "run 60", "shot playing",
              "expect screen_not_blank", "expect screen_differs title playing", "expect running"]
    return "\n".join(lines) + "\n"


def markdown_for(g, steps):
    caps = captions(steps)
    ctl = "\n".join("- " + c for c in g["controls"]) or "- see the game's README"
    walk = "\n".join("%d. %s" % (i, c) for i, c in enumerate(caps, 1))
    return """# {title}: walkthrough

## Overview

{desc}

Machine: **{machine}**, program `{program}` (game id `{gid}` in `atari_st_games/games.ini`).

## Controls

{ctl}

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

{walk}

## Screenshots

None are checked in yet: they are produced by playing the script with the emulator,

```sh
python3 tools/games/walkthrough.py play {gid} --shots tools/games/walkthroughs/{gid}/screenshots
```

(`title`, `started`, `playing`; add `--gif out.gif` with Pillow installed for an animation).

## Replay

```sh
python3 tools/games/walkthrough.py replay {gid}        # asserts the `expect` lines
python3 -m unittest tools.games.test_walkthrough_replay  # all games; skips without Hatari/TOS/PRG
```

## Status

**Scripted, not yet recorded.** The input script was generated from the controls documented in
`games.ini` and has not been checked against a running emulator in this repository's CI (which has no
emulator, TOS image or built games). Treat the `expect` lines as the first thing to confirm; replace the
generic script with one that actually plays the game's first level, then run `replay` and commit the
screenshots.
""".format(title=g["title"], desc=g["description"] or "See the game's README.", machine=g["machine"], program=g["program"],
           gid=g["id"], ctl=ctl, walk=walk)


def scaffold(ini, root=ROOT, force=False):
    made = []
    games = read_ini(ini)
    os.makedirs(root, exist_ok=True)
    with open(os.path.join(root, "games.ids"), "w") as f:
        f.write("".join(g["id"] + "\n" for g in games))
    for g in games:
        d = os.path.join(root, g["id"])
        os.makedirs(os.path.join(d, "screenshots"), exist_ok=True)
        keep = os.path.join(d, "screenshots", ".gitkeep")
        if not os.listdir(os.path.join(d, "screenshots")):
            open(keep, "w").close()
        inp = os.path.join(d, "walkthrough.inputs")
        if force or not os.path.exists(inp):
            with open(inp, "w", encoding="utf-8") as f:
                f.write(script_for(g))
            made.append(inp)
        md = os.path.join(d, "WALKTHROUGH.md")
        if force or not os.path.exists(md):
            with open(inp, encoding="utf-8") as f:
                steps = parse(f.read())
            with open(md, "w", encoding="utf-8") as f:
                f.write(markdown_for(g, steps))
            made.append(md)
    write_index(root, games)
    return made


def write_index(root=ROOT, games=None):
    ids = [l.strip() for l in open(os.path.join(root, "games.ids"))] if games is None else [g["id"] for g in games]
    titles = {g["id"]: g["title"] for g in games} if games else {}
    if not titles:
        for gid in ids:
            try:
                with open(os.path.join(root, gid, "WALKTHROUGH.md"), encoding="utf-8") as f:
                    m = re.match(r"# (.+?): walkthrough", f.readline())
                titles[gid] = m.group(1) if m else gid
            except OSError:
                pass
    rows, recorded = [], 0
    for gid in ids:
        d = os.path.join(root, gid)
        shots = [f for f in os.listdir(os.path.join(d, "screenshots")) if f.endswith((".png", ".gif"))] \
            if os.path.isdir(os.path.join(d, "screenshots")) else []
        try:
            steps = parse(open(os.path.join(d, "walkthrough.inputs"), encoding="utf-8").read())
        except (OSError, ParseError):
            steps = []
        recorded += bool(shots)
        rows.append("| [%s](%s/WALKTHROUGH.md) | `%s` | %d | %s |" % (titles.get(gid, gid), gid, gid, len(captions(steps)),
                                                                    "%d screenshot(s)" % len(shots) if shots else "not recorded"))
    with open(os.path.join(root, "INDEX.md"), "w") as f:
        f.write("# Game walkthroughs\n\nGenerated by `tools/games/walkthrough.py index`; see "
                "[WALKTHROUGHS.md](../../devbench/docs/WALKTHROUGHS.md).\n\n%d of %d games recorded, see [COVERAGE.md](COVERAGE.md). "
                "The sample `../samples/dbtest/` (fake agent) is not a game.\n\n"
                "| Game | id | captions | recorded |\n|---|---|---|---|\n" % (recorded, len(ids))
                + "\n".join(rows) + "\n")


def make_gif(shots_dir, out):
    """Animated GIF of the shots in name order (needs Pillow; returns False without it)."""
    try:
        from PIL import Image
    except ImportError:
        return False
    names = sorted(f for f in os.listdir(shots_dir) if f.endswith(".png"))
    if not names:
        return False
    frames = [Image.open(os.path.join(shots_dir, n)).convert("P") for n in names]
    frames[0].save(out, save_all=True, append_images=frames[1:], duration=900, loop=0)
    return True


# -- recording ------------------------------------------------------------------------------
def game_emulator():
    """The "Recorded on" text of a game: with the games checkout's commit, when git can tell."""
    d = os.environ.get("ATARI_GAMES_DIR") or os.path.join(HERE, "..", "..", "..", "atari_st_games")
    try:
        r = subprocess.run(["git", "-C", d, "rev-parse", "--short=12", "HEAD"],
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return GAME_EMULATOR
    rev = r.stdout.strip()
    return "%s at %s" % (GAME_EMULATOR, rev) if r.returncode == 0 and rev else GAME_EMULATOR


def record(game_id, port, emulator=None, root=None, cold_reset=False):
    """Play the script on the agent at ``port`` (expects checked), save the shots under
    <dir>/screenshots and rewrite WALKTHROUGH.md from the script.  Returns the shot names in order."""
    src, steps = load(game_id)
    d = src
    if root:
        d = os.path.join(root, game_id)
        os.makedirs(d, exist_ok=True)
    sample = os.path.dirname(src) == SAMPLES
    api = HttpApi(port)
    since = reset(api) if cold_reset else 0
    shots = os.path.join(d, "screenshots")
    for f in (os.listdir(shots) if os.path.isdir(shots) else []):
        if f.endswith((".png", ".gif")) or f == ".gitkeep":
            os.unlink(os.path.join(shots, f))
    Player(api, shots_dir=shots, console_since=since).play(steps)
    names = [s.kw["name"] for s in steps if s.op == "shot"]
    if sample:
        text = recorded_markdown(game_id, steps, names, emulator or SAMPLE_EMULATOR)
    else:
        with open(os.path.join(src, "WALKTHROUGH.md"), encoding="utf-8") as f:
            text = recorded_game_markdown(f.read(), game_id, steps, emulator or game_emulator())
    with open(os.path.join(d, "WALKTHROUGH.md"), "w", encoding="utf-8") as f:
        f.write(text)
    return names


def _captions_and_shots(steps):
    walk, images, cur = [], [], ""
    for s in steps:
        if s.op == "caption":
            cur = s.kw["text"]
            walk.append("%d. %s" % (len(walk) + 1, cur))
        elif s.op == "shot":
            images.append("**%s**: %s\n\n![%s](screenshots/%s.png)\n" % (s.kw["name"], cur, s.kw["name"], s.kw["name"]))
    return "\n".join(walk), "\n".join(images)


def recorded_game_markdown(old, gid, steps, emulator):
    """A game's page after recording: the title, Overview and Controls of ``old`` are kept."""
    head = old.split("## Walkthrough", 1)[0].rstrip()
    walk, shots = _captions_and_shots(steps)
    return """{head}

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order. In the DevBench arcade press
**Watch walkthrough** on this game to see them played; they appear in the caption bar.

{walk}

## Screenshots

{shots}
## Replay

```sh
python3 tools/games/walkthrough.py replay {gid} --reset      # on a running emulator with this game
python3 tools/games/test_walkthrough_replay.py WalkthroughReplay.test_{gid}   # starts Hatari itself
```

## Status

**Recorded on: {emu}.** `replay` checks the `expect` lines of the script (the game's own console
output and the screen); it does not compare the screenshots pixel by pixel.
""".format(head=head, walk=walk, shots=shots, gid=gid, emu=emulator)


def recorded_markdown(gid, steps, names, emulator):
    """The page of a bundled sample."""
    walk, shots = _captions_and_shots(steps)
    return """# {gid}: walkthrough

## Overview

Sample walkthrough of the bundled debug-test program `tools/devbench/testprog/dbtest.s`, the project the
debugger tests drive. It shows the walkthrough tooling end to end (record, replay, expect lines); it is not a game.

## Controls

None: the script only runs frames and reads memory.

## Walkthrough

The captions of [`walkthrough.inputs`](walkthrough.inputs), in order:

{walk}

## Screenshots

{shots}
## Replay

```sh
python3 tools/games/walkthrough.py replay {gid} --port <agent port>
python3 tools/devbench/testkit.py                 # serves the fake agent this was recorded on
python3 tools/games/test_walkthrough_sample.py    # replay in a subprocess, plus failure and timeout cases
```

## Status

**Recorded on: {emu}.** The screenshots are rendered by that fake from machine state (background = palette
register 0, bar = loop counter), so they show the tooling, not real Atari video. The per-game walkthroughs,
recorded on real Hatari, are in `tools/games/walkthroughs/`.
""".format(gid=gid, walk=walk, shots=shots, emu=emulator)


# -- subprocess runs ------------------------------------------------------------------------
def replay_subprocess(game_id, port=7777, timeout=300, extra=()):
    """Replay in a child process with a timeout: (returncode, output).  -9 on timeout.

    The child ends itself at the deadline (--deadline), because some sandboxes do not let the
    parent signal it.  Killing it, a little later, is only the backstop."""
    cmd = [sys.executable, os.path.abspath(__file__), "replay", game_id, "--port", str(port),
           "--deadline", str(timeout)] + list(extra)
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           timeout=timeout + KILL_GRACE)
        code, out = p.returncode, p.stdout
    except subprocess.TimeoutExpired as e:
        code, out = EXIT_DEADLINE, e.stdout or ""
        if isinstance(out, bytes):
            out = out.decode(errors="replace")
    if code == EXIT_DEADLINE:
        return -9, "timed out after %ds\n%s" % (timeout, out)
    return code, out


def end_at_deadline(seconds):
    """Exit this process with EXIT_DEADLINE after ``seconds``, even if it is blocked on I/O."""
    t = threading.Timer(seconds, os._exit, (EXIT_DEADLINE,))
    t.daemon = True
    t.start()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    for name in ("play", "replay"):
        p = sub.add_parser(name)
        p.add_argument("game")
        p.add_argument("--port", type=int, default=int(os.environ.get("AGENT_PORT", "7777")))
        p.add_argument("--shots")
        p.add_argument("--gif")
        p.add_argument("--reset", action="store_true", help="cold-reset the emulator first")
        p.add_argument("--deadline", type=float, help="exit %d after this many seconds" % EXIT_DEADLINE)
    sc = sub.add_parser("scaffold")
    sc.add_argument("--ini", default=os.path.join(os.environ.get("ATARI_GAMES_DIR", os.path.join(HERE, "..", "..", "..", "atari_st_games")), "games.ini"))
    sc.add_argument("--force", action="store_true")
    sub.add_parser("index")
    rc = sub.add_parser("record")
    rc.add_argument("game")
    rc.add_argument("--port", type=int, default=int(os.environ.get("AGENT_PORT", "7777")))
    rc.add_argument("--emulator", help="what it was recorded on, for WALKTHROUGH.md")
    rc.add_argument("--reset", action="store_true", help="cold-reset the emulator first")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        bad = 0
        for gid in sorted(os.listdir(ROOT)):
            if os.path.isdir(os.path.join(ROOT, gid)):
                for p in check_dir(os.path.join(ROOT, gid)):
                    print("%s: %s" % (gid, p))
                    bad += 1
        return 1 if bad else 0
    if a.cmd == "scaffold":
        for f in scaffold(a.ini, force=a.force):
            print("wrote", os.path.relpath(f))
        return 0
    if a.cmd == "index":
        write_index()
        return 0
    if a.cmd == "record":
        try:
            print("recorded:", " ".join(record(a.game, a.port, a.emulator, cold_reset=a.reset)))
        except (FileNotFoundError, ParseError, ExpectFailed, RuntimeError, OSError) as e:
            print("FAILED: %s" % e, file=sys.stderr)
            return 1
        return 0
    if a.deadline:
        end_at_deadline(a.deadline)
    try:
        d, steps = load(a.game)
    except (FileNotFoundError, ParseError) as e:
        print(e, file=sys.stderr)
        return 2

    def ev(kind, i, n, info):
        if kind == "caption":
            print("[%d/%d] %s" % (info["n"], info["of"], info["text"]), flush=True)
    api = HttpApi(a.port)
    try:
        since = reset(api) if a.reset else 0
        Player(api, shots_dir=a.shots, on_event=ev, check_expects=(a.cmd == "replay"),
               console_since=since).play(steps)
    except (ExpectFailed, RuntimeError, OSError) as e:
        print("FAILED: %s" % e, file=sys.stderr)
        return 1
    if a.gif and a.shots and not make_gif(a.shots, a.gif):
        print("no GIF written (Pillow missing or no shots)", file=sys.stderr)
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
