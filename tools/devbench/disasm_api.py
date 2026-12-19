#!/usr/bin/env python3
"""The DevBench's disassembler service: images (a PRG, or live memory read through
the agent API), annotations on disk, execution coverage, export.  Used by
devbench.py's /api/disasm/* routes and the MCP server.  Stdlib only."""
import json
import os
import re
import threading
import urllib.parse

import disasm
import prg as prgmod

PRG_DEFAULT_BASE = 0x10000          # where an uploaded PRG is assumed to be loaded
MAX_MEM = 4 * 1024 * 1024
IO_START = 0xFF0000


class DisasmError(Exception):
    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


def state_dir():
    d = os.environ.get("DEVBENCH_STATE") or os.path.join(os.path.expanduser("~"), ".st-devbench")
    os.makedirs(d, exist_ok=True)
    return d


def safe_name(s):
    return re.sub(r"[^A-Za-z0-9_.-]", "_", s)[:60] or "image"


def parse_num(v):
    v = str(v).strip()
    if v.startswith("$"):
        return int(v[1:], 16)
    return int(v, 0)


class DisasmService:
    def __init__(self, bench, directory=None):
        self.bench = bench
        self.dir = directory
        self.lock = threading.Lock()
        self.upload = None          # (name, bytes)
        self.trace = {}             # key -> set of executed addresses
        self._cache = None

    def sdir(self):
        return self.dir or state_dir()

    # -- images ------------------------------------------------------------
    def set_upload(self, name, data):
        try:
            prgmod.parse(data)
        except prgmod.PrgError as e:
            raise DisasmError("not a usable PRG: %s" % e)
        self.upload = (safe_name(name), bytes(data))

    def _prg_source(self):
        b = self.bench
        if self.upload:
            name, data = self.upload
        else:
            if not b.playing:
                raise DisasmError("no program: upload a PRG (POST /api/disasm/upload) or run a game; "
                                  "or use src=mem", 404)
            _, g, _ = b.find(b.playing)
            path = os.path.join(g.build_dir, g.program)
            with open(path, "rb") as f:
                data = f.read()
            name = g.id
        try:
            p = prgmod.parse(data)
        except prgmod.PrgError as e:
            raise DisasmError("bad PRG: %s" % e)
        base = PRG_DEFAULT_BASE
        if not self.upload:
            try:
                m = re.search(r"\$([0-9a-fA-F]+) \(hex\)", b.debug_cmd("e TEXT"))
                if m:
                    base = int(m.group(1), 16)
            except (OSError, RuntimeError):
                pass
        img = p.image
        syms, entries = {}, [base]
        for s in p.symbols:
            a = p.symbol_address(s, base)
            if a is not None and base <= a < base + len(img) and s.segment in ("text", "data") \
                    and not s.name.startswith((".", "L")) :
                syms.setdefault(a, s.name)
                if s.segment == "text":
                    entries.append(a)
        return {"key": safe_name(name), "mem": img, "base": base, "symbols": syms, "entries": entries,
                "relocs": [base + r for r in p.relocs]}

    def _mem_source(self, q):
        addr = parse_num(q.get("base", "0"))
        length = parse_num(q.get("len", "0x80000"))
        if length <= 0 or length > MAX_MEM:
            raise DisasmError("len: 1..%d" % MAX_MEM)
        if addr & 1:
            raise DisasmError("base must be even")
        if addr < IO_START <= addr + length:
            raise DisasmError("range reaches the I/O area ($ff0000+): reads there have side effects", 400)
        status, _, out = self.bench.agent("GET", "/mem?addr=0x%x&len=%d&format=bin" % (addr, length))
        if status != 200:
            raise DisasmError("memory read failed (%d)" % status, 409)
        return {"key": "mem-%x" % addr, "mem": out, "base": addr, "symbols": {}, "entries": [], "relocs": []}

    def model(self, q):
        src = q.get("src") or ("prg" if (self.upload or self.bench.playing) else "mem")
        if src == "prg":
            s = self._prg_source()
        elif src == "mem":
            try:
                s = self._mem_source(q)
            except OSError as e:
                raise DisasmError("Hatari isn't answering on port %d (%s)" % (self.bench.port, getattr(e, "reason", e)), 502)
        else:
            raise DisasmError("src: prg or mem")
        path = os.path.join(self.sdir(), s["key"] + ".disasm.json")
        ann = disasm.Annotations(path)
        h = disasm.sha1(s["mem"])
        tr = self.trace.setdefault(s["key"], set())
        mt = os.path.getmtime(path) if os.path.exists(path) else 0
        ck = (s["key"], h, s["base"], mt, len(tr))
        with self.lock:
            if self._cache and self._cache[0] == ck:
                d = self._cache[1]
            else:
                try:
                    a = ann.load()
                except (OSError, ValueError, disasm.AnnotationError) as e:
                    raise DisasmError("annotation file %s unreadable: %s" % (path, e), 500)
                d = disasm.Disassembly(s["mem"], s["base"], s["symbols"], a, tr, s["entries"])
                self._cache = (ck, d)
        return d, ann, s, h

    # -- operations ----------------------------------------------------------
    def range(self, q):
        d, ann, s, h = self.model(q)
        start = parse_num(q["addr"]) if q.get("addr") else d.base
        count = max(1, min(int(q.get("count", 64)), 2000))
        warn = ann.check_image(h)
        return {"ok": True, "source": s["key"], "base": d.base, "end": d.end, "size": len(d.mem),
                "rows": d.rows(start, count), "warning": warn, "read_only": ann.read_only(),
                "sha1": h, "dynamic_sites": len(d.dyn)}

    def xrefs(self, q):
        d, _, s, _ = self.model(q)
        if not q.get("addr"):
            raise DisasmError("addr is required")
        addr = parse_num(q["addr"])
        if not d.base <= addr < d.end:
            raise DisasmError("address outside the image ($%x-$%x)" % (d.base, d.end), 404)
        r = d.xrefs(addr)
        r.update(ok=True, source=s["key"], name=d.names.get(r["addr"]))
        return r

    def annotate(self, q, body):
        d, ann, s, h = self.model(q)
        try:
            if "label" in body:
                ann.set_label(parse_num(body["addr"]), body["label"] or "")
            if "comment" in body:
                ann.set_comment(parse_num(body["addr"]), body["comment"] or "")
            if "region" in body:
                r = body["region"]
                ann.set_region(parse_num(r["start"]), parse_num(r["end"]), r["kind"])
            if not any(k in body for k in ("label", "comment", "region")):
                raise DisasmError('body: {"addr", "label"?, "comment"?} or {"region": {"start","end","kind"}}')
            ann.stamp(h, d.base)
        except disasm.ReadOnly as e:
            raise DisasmError(str(e), 409)
        except (disasm.AnnotationError, KeyError, ValueError, TypeError) as e:
            raise DisasmError(str(e) if not isinstance(e, KeyError) else "missing %s" % e)
        return {"ok": True, "source": s["key"]}

    def export(self, q):
        d, _, s, _ = self.model(q)
        stats = {}
        text = d.export_asm(stats)
        return text, stats

    def coverage(self, q, body):
        d, ann, s, _ = self.model(q)
        action = body.get("action", "status")
        tr = self.trace.setdefault(s["key"], set())
        if action == "start":
            self.bench.debug_cmd("profile on")
        elif action == "capture":
            before = len(tr)
            tr |= {a for a in disasm.parse_profile_addresses(self.bench.debug_cmd("profile addresses"))
                   if d.base <= a < d.end}
            self._cache = None
            return {"ok": True, "source": s["key"], "added": len(tr) - before, "trace_addresses": len(tr)}
        elif action == "clear":
            tr.clear()
            self._cache = None
        elif action != "status":
            raise DisasmError("action: start, capture, clear or status")
        d = self.model(q)[0]
        c = d.coverage()
        c.update(ok=True, source=s["key"])
        return c
