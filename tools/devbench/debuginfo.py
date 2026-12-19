#!/usr/bin/env python3
"""Source-level debug info for the DevBench debugger: address <-> file:line,
function ranges, and path-confined source access.  Stdlib only.

Backends, in order:  ``<prg>.lines.json`` (version 1 line table, offsets from the
load base), an ELF next to the PRG read with ``<cross>objdump --dwarf=decodedline``
and ``<cross>nm`` (built with ``EXTRA_CFLAGS=-g``), or none (disassembly plus
the nearest symbol only).
"""
import bisect
import json
import os
import re
import shutil
import subprocess

SOURCE_EXT = (".c", ".h", ".s", ".S", ".asm", ".i", ".inc", ".cpp", ".cc", ".hpp", ".mac")
MAX_SOURCE = 1 << 20


class DebugInfoError(ValueError):
    pass


class DebugInfo:
    """lines: [(offset, file, line)] sorted by offset; funcs: [(name, start, end, file, line)].
    Offsets are relative to the text start; ``base`` is where text is loaded."""

    def __init__(self, lines=(), funcs=(), roots=(), base=0, kind="none"):
        self.kind = kind
        self.base = base
        self.lines = sorted(set(lines))
        self._offs = [l[0] for l in self.lines]
        self.funcs = sorted(funcs, key=lambda f: f[1])
        self._fstart = [f[1] for f in self.funcs]
        self.roots = [os.path.realpath(r) for r in roots]

    @property
    def available(self):
        return bool(self.lines)

    def set_base(self, base):
        self.base = base

    def lookup(self, addr):
        """(file, line) of the line-table row covering addr, or None."""
        off = addr - self.base
        i = bisect.bisect_right(self._offs, off) - 1
        if i < 0:
            return None
        _, f, l = self.lines[i]
        fn = self.function(addr)
        if self.funcs and fn is None:
            return None             # between functions / outside the program
        return (f, l)

    def addrs_for(self, file, line):
        """Addresses where a line starts (is_stmt rows), lowest per function entry kept first."""
        want = os.path.basename(file)
        return [self.base + o for o, f, l in self.lines if l == line and (f == file or os.path.basename(f) == want)]

    def function(self, addr):
        """(name, start_off, end_off, file, line) containing addr, else None."""
        off = addr - self.base
        i = bisect.bisect_right(self._fstart, off) - 1
        if i >= 0 and self.funcs[i][1] <= off < self.funcs[i][2]:
            f = self.funcs[i]
            return (f[0], f[1], f[2], f[3], f[4])
        return None

    def function_by_name(self, name):
        for f in self.funcs:
            if f[0] == name:
                return (f[0], self.base + f[1], self.base + f[2])
        return None

    def files(self):
        return sorted({f for _, f, _ in self.lines})

    def line_starts(self, file):
        return sorted({l for _, f, l in self.lines if f == file or os.path.basename(f) == os.path.basename(file)})

    def is_line_start(self, addr):
        return (addr - self.base) in set(self._offs)

    # -- source access, confined to the roots ---------------------------------
    def resolve(self, name):
        if not name or "\0" in name:
            raise DebugInfoError("bad source path")
        if os.path.splitext(name)[1] not in SOURCE_EXT:
            raise DebugInfoError("not a source file type: %s" % os.path.basename(name))
        cands = [name] if os.path.isabs(name) else [os.path.join(r, name) for r in self.roots]
        cands += [os.path.join(r, os.path.basename(name)) for r in self.roots]
        for c in cands:
            real = os.path.realpath(c)
            if any(real == r or real.startswith(r + os.sep) for r in self.roots) and os.path.isfile(real):
                return real
        raise DebugInfoError("source %s not found under the project directories" % os.path.basename(name))

    def source(self, name):
        path = self.resolve(name)
        if os.path.getsize(path) > MAX_SOURCE:
            raise DebugInfoError("source file too large")
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read().splitlines()


def from_json(data, roots=(), base=0):
    """Version 1 line table: {"version":1, "lines":[[off,"file.c",12],...],
    "functions":[{"name","start","end","file","line"}]}."""
    d = json.loads(data) if isinstance(data, (str, bytes)) else data
    if not isinstance(d, dict) or d.get("version") != 1:
        raise DebugInfoError("unsupported line table (need version 1)")
    try:
        lines = [(int(o), str(f), int(l)) for o, f, l in d["lines"]]
        funcs = [(str(x["name"]), int(x["start"]), int(x["end"]), str(x.get("file", "")), int(x.get("line", 0)))
                 for x in d.get("functions", [])]
    except (KeyError, TypeError, ValueError) as e:
        raise DebugInfoError("bad line table: %s" % e)
    return DebugInfo(lines, funcs, roots, base, "json")


DECODED = re.compile(r"^(\S+\.[A-Za-z]+)\s+(\d+)\s+(0x[0-9a-fA-F]+)\b")
NM = re.compile(r"^([0-9a-fA-F]+)\s+([TtWw])\s+(\S+)$")


def parse_decodedline(text, text_start=0):
    """Rows of ``objdump --dwarf=decodedline``: file, line, address."""
    out = []
    for line in text.splitlines():
        m = DECODED.match(line.strip())
        if m:
            out.append((int(m.group(3), 16) - text_start, m.group(1), int(m.group(2))))
    return out


def parse_nm(text, text_start=0):
    """Functions from ``nm -n``: each runs to the next text symbol (the last needs an end)."""
    syms = []
    for line in text.splitlines():
        m = NM.match(line.strip())
        if m:
            syms.append((int(m.group(1), 16) - text_start, m.group(3)))
    syms.sort()
    return syms


def parse_addr2line(text):
    """Output of ``addr2line -f -a``: [(addr, function, file, line)]."""
    out, rows = [], [l for l in text.splitlines() if l.strip()]
    for i in range(0, len(rows) - 2, 3):
        try:
            addr = int(rows[i], 16)
        except ValueError:
            continue
        m = re.match(r"(.*):(\d+|\?)", rows[i + 2])
        if m and m.group(2) not in ("?", "0") and m.group(1) != "??":
            out.append((addr, rows[i + 1], m.group(1), int(m.group(2))))
    return out


def from_elf(elf, text_size, cross="m68k-atari-mintelf-", roots=(), base=0):
    """Line table from an ELF (needs the cross binutils on PATH)."""
    objdump, nm = shutil.which(cross + "objdump"), shutil.which(cross + "nm")
    if not objdump or not nm:
        raise DebugInfoError("%sobjdump/nm not found" % cross)
    dl = subprocess.run([objdump, "--dwarf=decodedline", elf], capture_output=True, text=True, timeout=60).stdout
    n = subprocess.run([nm, "-n", elf], capture_output=True, text=True, timeout=60).stdout
    rows = parse_decodedline(dl)
    syms = parse_nm(n)
    if not rows or not syms:
        raise DebugInfoError("no DWARF line info in %s (build with EXTRA_CFLAGS=-g)" % os.path.basename(elf))
    start = syms[0][0]
    funcs = []
    for i, (a, name) in enumerate(syms):
        end = syms[i + 1][0] if i + 1 < len(syms) else a + 2
        f = next(((r[1], r[2]) for r in rows if a <= r[0] < end), ("", 0))
        funcs.append((name, a - start, end - start, f[0], f[1]))
    return DebugInfo([(o - start, f, l) for o, f, l in rows], funcs, roots, base, "elf")


def load(prg_path, roots=(), base=0, cross="m68k-atari-mintelf-"):
    """DebugInfo for a PRG on disk; never raises: an unavailable result says why."""
    stem = os.path.splitext(prg_path)[0]
    roots = list(roots) or [os.path.dirname(os.path.dirname(prg_path))]
    info = None
    try:
        if os.path.exists(stem + ".lines.json"):
            with open(stem + ".lines.json", "rb") as f:
                info = from_json(f.read(), roots, base)
        elif os.path.exists(stem + ".elf"):
            info = from_elf(stem + ".elf", 0, cross, roots, base)
    except (DebugInfoError, OSError, ValueError, subprocess.SubprocessError) as e:
        info = DebugInfo(roots=roots, base=base)
        info.reason = str(e)
        return info
    if info is None:
        info = DebugInfo(roots=roots, base=base)
        info.reason = "no %s.lines.json or %s.elf (build with EXTRA_CFLAGS=-g)" % (os.path.basename(stem), os.path.basename(stem))
    return info


DebugInfo.reason = ""
