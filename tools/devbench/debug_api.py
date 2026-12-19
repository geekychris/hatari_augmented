#!/usr/bin/env python3
"""REST surface of the debugger: /api/debug/*.  ``DebugService`` owns the DebugSession of
a DevBench; ``route`` maps (method, path parts, query, JSON body) to (status, JSON).
Used by devbench.py and, through it, the debugger page and the MCP tools."""
import os
import re

import debuginfo
import debugger
import hwinspect


class DebugService:
    def __init__(self, bench):
        self.bench = bench
        self._s = None
        self._key = None
        self.info_override = None       # tests / the UI test inject a DebugInfo here
        self.symbols_extra = {}         # ... and extra symbols (name -> address)

    def session(self):
        b = self.bench
        key = (b.playing, id(self.info_override))
        if self._s is None or key != self._key:
            if self._s:
                self._s.close()
            info, code = self.info_override, None
            if info is None and b.playing:
                try:
                    _, g, _ = b.find(b.playing)
                    prg = os.path.join(g.build_dir, g.program)
                    base = 0
                    try:
                        m = re.search(r"\$([0-9a-fA-F]+) \(hex\)", b.debug_cmd("e TEXT"))
                        base = int(m.group(1), 16) if m else 0
                    except (OSError, RuntimeError):
                        pass
                    info = debuginfo.load(prg, [g.dir], base)
                except (KeyError, OSError):
                    info = None
            self._s = debugger.DebugSession(b, info, code_range=code, extra_symbols=self.symbols_extra)
            self._key = key
        return self._s


def num(v, symbols=None):
    if v is None or v == "":
        raise debugger.DebugError("missing address", 400)
    return debugger.parse_addr(v, symbols)


def route(svc, method, parts, q, body):
    s = svc.session()
    name = parts[0] if parts else ""
    if name == "state" and method == "GET":
        return 200, s.poll()
    if name == "attach" and method == "POST":
        return 200, s.attach()
    if name == "pause" and method == "POST":
        return 200, s.pause()
    if name == "resume" and method == "POST":
        return 200, s.resume(wait=bool(body.get("wait")), timeout_ms=int(body.get("timeout_ms", 10000)))
    if name == "reverse" and method == "POST":
        return 200, s.reverse()
    if name == "step" and method == "POST":
        kind = body.get("kind", "over")
        fn = {"into": s.step_into, "over": s.step_over, "out": s.step_out,
              "line": lambda: s.step_line(over=True), "line_into": lambda: s.step_line(over=False)}.get(kind)
        if fn is None:
            raise debugger.DebugError("kind: into, over, out, line or line_into", 400)
        return 200, fn()
    if name == "run" and method == "POST":
        if "to" in body:
            return 200, s.run_to(body["to"])
        if "frames" in body:
            return 200, s.run_frames(int(body["frames"]))
        raise debugger.DebugError('body: {"to": {"file","line"}|{"addr"}} or {"frames": N}', 400)
    if name == "breakpoints":
        if method == "GET":
            return 200, {"ok": True, "breakpoints": [b.json() for b in s.bps]}
        if method == "POST":
            return 200, {"ok": True, "breakpoint": s.add_breakpoint(body)}
        if method == "DELETE":
            s.del_breakpoint(int(q.get("id", body.get("id", -1))))
            return 200, {"ok": True}
    if name == "watchpoints":
        if len(parts) == 2 and parts[1] == "run" and method == "POST":
            return 200, s.run_host_watch(int(body.get("bound", 5000)))
        if method == "GET":
            return 200, {"ok": True, "watchpoints": [w.json() for w in s.watches]}
        if method == "POST":
            return 200, {"ok": True, "watchpoint": s.add_watch(body.get("addr"), int(body.get("size", 2)),
                                                                body.get("mode", "w"), body.get("cond"))}
        if method == "DELETE":
            s.del_watch(int(q.get("id", body.get("id", -1))))
            return 200, {"ok": True}
    if name == "exprs":
        if method == "GET":
            return 200, {"ok": True, "watches": s.eval_exprs()}
        if method == "POST":
            try:
                return 200, {"ok": True, "id": s.add_expr(body.get("expr", ""))}
            except ValueError as e:
                raise debugger.DebugError(str(e), 400)
        if method == "DELETE":
            s.del_expr(int(q.get("id", body.get("id", -1))))
            return 200, {"ok": True}
    if name == "memory":
        if method == "GET":
            return 200, s.read_memory(num(q.get("addr"), s.symbols()), int(q.get("len", 256)), allow_io=q.get("io") == "1")
        if method == "POST":
            h = re.sub(r"\s", "", str(body.get("hex", "")))
            if not re.fullmatch(r"(?:[0-9a-fA-F]{2})+", h):
                raise debugger.DebugError("hex: an even number of hex digits", 400)
            return 200, s.write_memory(num(body.get("addr"), s.symbols()), h)
    if name == "regs" and method == "POST":
        return 200, s.set_regs(body)
    if name == "source" and method == "GET":
        return 200, s.source(q.get("file", ""))
    if name == "files" and method == "GET":
        info = s.info
        return 200, {"ok": True, "files": info.files() if info and info.available else [],
                     "debuginfo": bool(info and info.available), "reason": (info.reason if info else "no program")}
    if name == "symbols" and method == "GET":
        find = q.get("find", "")
        syms = sorted((n, a) for n, a in s.symbols().items() if find in n)[:500]
        return 200, {"ok": True, "symbols": [{"name": n, "addr": a} for n, a in syms]}
    if name == "hw" and method == "GET":
        panel = q.get("panel", "")
        try:
            return 200, dict(ok=True, **hwinspect.inspect(
                panel, lambda a, n: s.read(a, n) or bytes(n), s.bench.debug_cmd, ste=q.get("machine", "ste") != "st"))
        except KeyError:
            raise debugger.DebugError("panel: one of %s" % ", ".join(hwinspect.PANELS_ALL), 400)
    if name == "panels" and method == "GET":
        return 200, {"ok": True, "panels": hwinspect.PANELS_ALL}
    return 404, {"ok": False, "error": "not found"}
