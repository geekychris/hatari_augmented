#!/usr/bin/env python3
"""The DevBench debugger: a DebugSession over Hatari's agent API.

Run / pause / step (into, over, out, line) / run to cursor, line, address and
conditional breakpoints, write / read / read-write watchpoints, watch
expressions, registers with change tracking, call stack, memory, and reverse
step through deterministic emulator snapshots.  Everything talks to Hatari only
through the documented agent API (/debug/*, /cpu/*, /mem, /state/*, /emu/run),
so it runs unchanged against the scripted fake in testkit.py.

How things map onto Hatari (which has no data-access breakpoints):

* breakpoint at an address / source line   native address breakpoint (+ a host-evaluated
                                           condition when the condition is not expressible natively)
* write watchpoint                         native conditional breakpoint "value changed"
* read / read-write watchpoint             host single-stepping with effective addresses decoded
                                           by m68k_dis: bounded, and slow (documented)
* step over / out                          a one-shot conditional breakpoint at the return address
                                           with the stack pointer checked (so recursion works)
* reverse step                             /state/save before every forward action, /state/load back

Stdlib only.
"""
import os
import re
import shutil
import tempfile
import threading
import time

import callstack
import expr
import m68k_dis

NAMES = ["d%d" % i for i in range(8)] + ["a%d" % i for i in range(8)]
MAX_STEPS = 20000
MAX_AUTO_RESUMES = 100000
IO_START = 0xFF0000


class DebugError(Exception):
    def __init__(self, msg, status=409):
        super().__init__(msg)
        self.status = status


def hx(v):
    return int(v, 0) if isinstance(v, str) else int(v)


def parse_addr(v, symbols=None):
    if isinstance(v, int):
        return v
    v = str(v).strip()
    if symbols and v in symbols:
        return symbols[v]
    try:
        return int(v[1:], 16) if v.startswith("$") else int(v, 0)
    except ValueError:
        raise DebugError("bad address or unknown symbol %r" % v, 400)


class Breakpoint:
    def __init__(self, bid, addrs, cond=None, host_cond=None, once=False, label="", file=None, line=None):
        self.id, self.addrs, self.cond, self.host_cond, self.once = bid, list(addrs), cond, host_cond, once
        self.label, self.file, self.line = label, file, line
        self.native = []            # Hatari breakpoint indexes
        self.hits = 0
        self.enabled = True

    def json(self):
        return {"id": self.id, "addrs": ["0x%x" % a for a in self.addrs], "cond": self.cond, "host_only": bool(self.host_cond),
                "once": self.once, "label": self.label, "file": self.file, "line": self.line, "hits": self.hits}


class Watch:
    def __init__(self, wid, addr, size, mode, cond=None):
        self.id, self.addr, self.size, self.mode, self.cond = wid, addr, size, mode, cond
        self.native = None
        self.last = None
        self.hits = 0

    def json(self):
        return {"id": self.id, "addr": "0x%x" % self.addr, "size": self.size, "mode": self.mode, "cond": self.cond,
                "hits": self.hits, "method": "native (value change)" if self.mode == "w" else "host single-step (slow)"}


def accesses(ins, regs):
    """[(address, size, 'r'|'w')] of the memory an instruction touches (explicit operands and
    the stack pushes/pops of calls, returns, link and unlk); register-indirect modes use ``regs``."""
    out = []
    n = {"b": 1, "w": 2, "l": 4}.get(ins.sz, 4)
    sp = regs.get("a7", 0)
    for op, a in zip(ins.ops, ins.acc):
        if a in ("-", "a") or op.kind in ("dn", "an", "imm", "q", "sr", "ccr", "usp", "tgt"):
            continue
        if op.kind == "list":
            continue
        addr = ea_address(op, n, regs)
        if addr is None:
            continue
        size = n
        if a in ("r", "m"):
            out.append((addr, size, "r"))
        if a in ("w", "m"):
            out.append((addr, size, "w"))
    if ins.mnem == "movem":
        mem_op = next((o for o in ins.ops if o.kind not in ("list",)), None)
        lst = next((o for o in ins.ops if o.kind == "list"), None)
        if mem_op is not None and lst is not None and mem_op.kind not in ("dn", "an"):
            regs_n = sum(1 for _ in _list_regs(lst.text))
            base = ea_address(mem_op, n, regs)
            if base is not None:
                kind = "r" if ins.ops[0] is mem_op else "w"
                if mem_op.kind == "pre":
                    base -= n * regs_n
                out = [(base, n * regs_n, kind)]
    if ins.flow in ("jsr", "bsr") or ins.mnem == "link":
        out.append((sp - 4, 4, "w"))
    elif ins.flow in ("rts",) and ins.mnem in ("rts",):
        out.append((sp, 4, "r"))
    elif ins.mnem == "unlk":
        out.append((regs.get("a%d" % ins.ops[0].reg, 0), 4, "r"))
    return [(a & 0xFFFFFF, s, k) for a, s, k in out]


def _list_regs(text):
    for part in text.split("/"):
        m = re.fullmatch(r"([da])(\d)(?:-([da])(\d))?", part)
        if m:
            a = int(m.group(2)) + (8 if m.group(1) == "a" else 0)
            b = a if not m.group(3) else int(m.group(4)) + (8 if m.group(3) == "a" else 0)
            for i in range(a, b + 1):
                yield i


def ea_address(op, size, regs):
    k = op.kind
    if k in ("ind", "post"):
        return regs["a%d" % op.reg]
    if k == "pre":
        return regs["a%d" % op.reg] - size
    if k == "disp":
        return regs["a%d" % op.reg] + op.val
    if k == "idx":
        m = re.fullmatch(r"([da])(\d)\.([wl])", op.idx)
        r = regs["%s%s" % (m.group(1), m.group(2))] & 0xFFFFFFFF
        r = m68k_dis.sx(r, 16) if m.group(3) == "w" else m68k_dis.sx(r, 32)
        return regs["a%d" % op.reg] + op.val + r
    if k in ("absw", "absl", "pcd", "pcx"):
        return op.val           # pc-relative forms: the decoder already resolved the target
    return None


class DebugSession:
    def __init__(self, bench, info=None, snapshot_dir=None, snapshot_budget=512 << 20, max_snapshots=64,
                 code_range=None, extra_symbols=None):
        self.bench = bench
        self.info = info
        self.lock = threading.RLock()
        self.bps, self.watches, self.exprs = [], [], []
        self.next_id = 1
        self.prev_regs = {}
        self.ring = []
        self.budget, self.max_snaps = snapshot_budget, max_snapshots
        self._own_dir = snapshot_dir is None
        self.dir = snapshot_dir or tempfile.mkdtemp(prefix="devbench-snap-")
        self.snap_seq = 0
        self.code_range = code_range
        self._symbols = None
        self.extra_symbols = extra_symbols or {}
        self.last_stop = None
        self.async_running = False
        self.memcache = {}
        self.exact_reverse = None

    def close(self):
        self._clear_ring()
        if self._own_dir:
            shutil.rmtree(self.dir, ignore_errors=True)

    # -- agent plumbing ----------------------------------------------------------
    def call(self, method, path, params=None, ok=(200,), raw=False):
        import json
        import urllib.parse
        params = {k: v for k, v in (params or {}).items() if v is not None}
        body = None
        if method == "GET" or method == "DELETE":
            if params:
                path += "?" + urllib.parse.urlencode(params)
        else:
            body = urllib.parse.urlencode(params).encode()
        try:
            status, _, out = self.bench.agent(method, path, body, timeout=120)
        except OSError as e:
            raise DebugError("Hatari isn't answering on port %d (%s)" % (self.bench.port, getattr(e, "reason", e)), 502)
        if raw:
            if status not in ok:
                raise DebugError("agent %s %s failed (%d)" % (method, path, status))
            return out
        try:
            d = json.loads(out)
        except ValueError:
            raise DebugError("agent %s %s: bad reply" % (method, path), 502)
        if status not in ok:
            raise DebugError(d.get("error", "agent error %d" % status), 409 if status == 409 else 502 if status >= 500 else 400)
        return d

    def read(self, addr, n):
        """bytes or None (never raises); cached per stop."""
        addr &= 0xFFFFFFFF
        out = bytearray()
        a = addr
        end = addr + n
        while a < end:
            blk = a & ~0xFF
            if blk not in self.memcache:
                try:
                    self.memcache[blk] = self.call("GET", "/mem", {"addr": "0x%x" % blk, "len": 256, "format": "bin"}, raw=True)
                except DebugError:
                    return None
            data = self.memcache[blk]
            take = min(end, blk + 256) - a
            out += data[a - blk:a - blk + take]
            a += take
        return bytes(out)

    def read_int(self, addr, size):
        d = self.read(addr, size)
        if d is None or len(d) < size:
            raise expr.ExprError("cannot read memory at $%x" % addr)
        return int.from_bytes(d, "big")

    # -- state -------------------------------------------------------------------
    def status(self):
        return self.call("GET", "/status")

    def regs(self, stop=None):
        r = (stop or {}).get("regs") or self.call("GET", "/cpu/regs")
        out = {}
        for k in ["pc", "sr", "usp"] + NAMES:
            if k in r:
                out[k] = hx(r[k])
        out["sp"] = out["a7"]
        return out

    def symbols(self):
        if self._symbols is None:
            syms = {}
            try:
                for a, t, n in (self.bench.program_symbols() or []):
                    syms.setdefault(n, a)
            except (OSError, RuntimeError, AttributeError):
                pass
            if self.info:
                for f in self.info.funcs:
                    syms.setdefault(f[0], self.info.base + f[1])
            for n, a in self.extra_symbols.items():
                syms.setdefault(n, a)
            self._symbols = syms
        return self._symbols

    def nearest(self, addr):
        best = None
        for n, a in self.symbols().items():
            if a <= addr and (best is None or a > best[1]):
                best = (n, a)
        return None if best is None or addr - best[1] > 0x10000 else (best[0], addr - best[1])

    def _invalidate_cache(self):
        self.memcache = {}

    def where(self, pc):
        out = {"function": None, "file": None, "line": None}
        if self.info and self.info.available:
            loc = self.info.lookup(pc)
            fn = self.info.function(pc)
            if loc:
                out["file"], out["line"] = loc
            if fn:
                out["function"] = fn[0]
        if out["function"] is None:
            n = self.nearest(pc)
            if n:
                out["function"] = n[0] if n[1] == 0 else "%s+%d" % n
        return out

    def disasm(self, pc, count=8):
        data = self.read(pc, 6 * count + 6) or b""
        rows, off, a = [], 0, pc
        while len(rows) < count and off < len(data):
            ins = m68k_dis.decode(data, off, a)
            if ins is None:
                break
            rows.append({"addr": ins.addr, "bytes": ins.data.hex(), "text": ins.render(self._namer)})
            off += ins.size
            a += ins.size
        return rows

    def _namer(self, addr):
        n = self.nearest(addr)
        return None if n is None else (n[0] if n[1] == 0 else "%s+%d" % n)

    def view(self, stop=None):
        """The whole picture at a stop (or a short note when running)."""
        with self.lock:
            st = stop or self.status()
            state = st.get("state", "?")
            if state != "stopped":
                return {"ok": True, "state": state, "frame": st.get("frame"), "breakpoints": [b.json() for b in self.bps],
                        "watchpoints": [w.json() for w in self.watches], "snapshots": len(self.ring)}
            self._invalidate_cache()
            regs = self.regs(stop)
            changed = [k for k in NAMES + ["pc", "sr"] if self.prev_regs and self.prev_regs.get(k) != regs[k]]
            self.prev_regs = regs
            pc = regs["pc"]
            entry = bool(self.info and self.info.available and (self.info.function(pc) or (None,) * 5)[1:2] == (pc - self.info.base,))
            frames = self.callstack(regs, entry)
            self.last_stop = {"regs": regs, "stop": st.get("stop")}
            sym = dict(self.symbols())
            return {"ok": True, "state": "stopped", "frame": st.get("frame"), "pc": pc,
                    "stop": st.get("stop"), "regs": {k: regs[k] for k in ["pc", "sr", "usp"] + NAMES},
                    "flags": {f: bool(regs["sr"] >> b & 1) for f, b in (("x", 4), ("n", 3), ("z", 2), ("v", 1), ("c", 0))},
                    "changed": changed, "where": self.where(pc), "disasm": self.disasm(pc),
                    "callstack": frames, "watches": self.eval_exprs(regs, sym),
                    "breakpoints": [b.json() for b in self.bps], "watchpoints": [w.json() for w in self.watches],
                    "snapshots": len(self.ring), "debuginfo": bool(self.info and self.info.available),
                    "reason": (self.info.reason if self.info else "") if not (self.info and self.info.available) else ""}

    def callstack(self, regs, entry=False):
        lo, hi = self.code_range or (0, 0xFFFFFF)
        raw = callstack.walk(regs, self.read, (lo, hi), lambda a: (self.where(a)["function"]), entry=entry)
        out = []
        for f in raw:
            w = self.where(f["pc"] if f["how"] == "pc" else (f["call_site"] or f["pc"]))
            out.append({"pc": f["pc"], "sp": f["sp"], "how": f["how"], "function": w["function"], "file": w["file"],
                        "line": w["line"], "call_site": f["call_site"],
                        "confidence": "exact" if f["how"] == "pc" else "high" if f["how"] == "a6" else "guess"})
        return out

    # -- expressions -------------------------------------------------------------
    def eval_exprs(self, regs=None, sym=None):
        regs = regs or self.prev_regs
        ctx = expr.Ctx(regs, self.read_int, sym if sym is not None else self.symbols())
        out = []
        for e in self.exprs:
            try:
                v = expr.evaluate(e["text"], ctx)
                out.append({"id": e["id"], "expr": e["text"], "value": v, "hex": "0x%x" % (v & 0xFFFFFFFF),
                            "changed": e.get("last") is not None and e["last"] != v})
                e["last"] = v
            except expr.ExprError as ex:
                out.append({"id": e["id"], "expr": e["text"], "error": str(ex)})
        return out

    def add_expr(self, text):
        expr.parse(text)
        with self.lock:
            e = {"id": self.next_id, "text": text.strip(), "last": None}
            self.next_id += 1
            self.exprs.append(e)
            return e["id"]

    def del_expr(self, eid):
        with self.lock:
            self.exprs = [e for e in self.exprs if e["id"] != eid]

    def host_true(self, cond):
        ctx = expr.Ctx(self.regs(), self.read_int, self.symbols())
        try:
            return bool(expr.evaluate(cond, ctx))
        except expr.ExprError:
            return True         # a condition that cannot be evaluated stops (and says so in the view)

    # -- snapshots / reverse ------------------------------------------------------
    def _clear_ring(self):
        for s in self.ring:
            try:
                os.unlink(s["path"])
            except OSError:
                pass
        self.ring = []

    def invalidate(self):
        """The host changed the machine (poke, register write, input): earlier snapshots no longer lead here."""
        self._clear_ring()
        self._invalidate_cache()

    def _snapshot(self, regs):
        self.snap_seq += 1
        path = os.path.join(self.dir, "snap-%d.state" % self.snap_seq)
        try:
            self.call("POST", "/state/save", {"path": path})
        except DebugError:
            return
        size = os.path.getsize(path) if os.path.exists(path) else 0
        self.ring.append({"path": path, "pc": regs["pc"], "regs": dict(regs), "size": size})
        while len(self.ring) > self.max_snaps or (len(self.ring) > 1 and sum(s["size"] for s in self.ring) > self.budget):
            old = self.ring.pop(0)
            try:
                os.unlink(old["path"])
            except OSError:
                pass

    def reverse(self):
        with self.lock:
            if not self.ring:
                raise DebugError("nothing to go back to: no earlier stop was recorded (the history is cleared "
                                 "when memory, registers or input are changed from here)")
            snap = self.ring.pop()
            self.call("POST", "/state/load", {"path": snap["path"], "pause": 1})
            try:
                os.unlink(snap["path"])
            except OSError:
                pass
            self._invalidate_cache()
            regs = self.regs()
            self.exact_reverse = regs["pc"] == snap["pc"] and all(regs[k] == snap["regs"][k] for k in NAMES + ["sr"])
            self.prev_regs = {}
            v = self.view()
            v["reversed"] = True
            v["exact"] = self.exact_reverse
            if not self.exact_reverse:
                v["note"] = ("the emulator restored the snapshot but did not land exactly on the saved stop "
                             "(pc $%x, expected $%x)" % (regs["pc"], snap["pc"]))
            return v

    # -- running -----------------------------------------------------------------
    def _require_stopped(self):
        st = self.status()
        if st.get("state") != "stopped":
            raise DebugError("the CPU is %s: pause it first" % st.get("state"))
        return st

    def pause(self):
        with self.lock:
            st = self.status()
            if st.get("state") == "stopped":
                return self.view()
            return self.view(self.call("POST", "/debug/break", {"timeout_ms": 5000}))

    def attach(self):
        return self.view()

    def poll(self):
        """The page's heartbeat: a run started with resume(wait=False) may have hit a breakpoint
        since; host-evaluated conditions are applied here (a false one resumes again)."""
        with self.lock:
            st = self.status()
            if st.get("state") == "stopped" and self.async_running:
                self.async_running = False
                stop = self.call("POST", "/debug/wait", {"timeout_ms": 1000, "current": 1})
                self._invalidate_cache()
                verdict = self._classify(stop, None)
                if verdict is None:
                    self.call("POST", "/debug/continue", {"wait": 0})
                    self.async_running = True
                    return self.view({"state": "running"})
                stop = dict(stop)
                stop["stop"] = dict(stop.get("stop") or {}, **verdict)
                return self.view(stop)
            return self.view(st)

    def _before_forward(self):
        st = self._require_stopped()
        self._snapshot(self.regs())
        return st

    def resume(self, wait=False, timeout_ms=10000):
        with self.lock:
            self._before_forward()
            if not wait:
                self.call("POST", "/debug/continue", {"wait": 0})
                self.async_running = True
                return self.view({"state": "running"})
            return self._resume_loop(timeout_ms)

    def _resume_loop(self, timeout_ms=10000, temp=None, first=None):
        """Continue until a stop that is really ours; host conditions that are false resume again."""
        deadline = time.time() + timeout_ms / 1000.0 + 5
        for _ in range(MAX_AUTO_RESUMES):
            st = first or self.call("POST", "/debug/continue", {"wait": 1, "timeout_ms": timeout_ms})
            first = None
            if not st.get("stopped", st.get("state") == "stopped"):
                if time.time() > deadline:
                    return self.view({"state": "running"})
                continue
            self._invalidate_cache()
            verdict = self._classify(st, temp)
            if verdict is not None:
                st = dict(st)
                st["stop"] = dict(st.get("stop") or {}, **verdict)
                return self.view(st)
        raise DebugError("gave up after %d automatic resumes (conditions that never hold?)" % MAX_AUTO_RESUMES)

    def _classify(self, st, temp):
        """None to keep running, else extra stop information."""
        stop = st.get("stop") or {}
        if stop.get("reason") != "breakpoint":
            return {}
        regs = self.regs(st)
        pc = regs["pc"]
        self.prev_pc_for_watch = pc
        hit = []
        for b in self.bps:
            if b.enabled and pc in b.addrs:
                if b.host_cond and not self.host_true(b.host_cond):
                    continue
                b.hits += 1
                hit.append(b.id)
        wh = []
        for w in self.watches:
            if w.mode == "w":
                cur = self.read_int(w.addr, w.size)
                if w.last is not None and cur != w.last:
                    ctx_ok = True
                    if w.cond:
                        ctx_ok = self.host_true(w.cond)
                    if ctx_ok:
                        w.hits += 1
                        wh.append({"id": w.id, "addr": w.addr, "old": w.last, "new": cur})
                w.last = cur
        if temp and pc == temp:
            return {"kind": "temp"}
        if hit:
            return {"kind": "breakpoint", "breakpoints": hit}
        if wh:
            return {"kind": "watch", "watch": wh}
        return None

    def _native_add(self, params):
        d = self.call("POST", "/debug/breakpoints", params)
        return d.get("index")

    def _run_until(self, pc, sp_cond=None, timeout_ms=20000):
        """One-shot breakpoint at pc (with an a7 test), run to it, honouring user stops on the way."""
        cond = "pc=$%x" % pc + (" && " + sp_cond if sp_cond else "")
        idx = self.call("POST", "/debug/breakpoints", {"cond": cond, "options": "once"}).get("index")
        try:
            return self._resume_loop(timeout_ms, temp=pc)
        finally:
            try:
                self.call("DELETE", "/debug/breakpoints", {"index": idx})
            except DebugError:
                pass

    def step_into(self):
        with self.lock:
            self._before_forward()
            return self.view(self.call("POST", "/debug/step", {"count": 1}))

    def _insn(self, regs):
        data = self.read(regs["pc"], 12) or b""
        return m68k_dis.decode(data, 0, regs["pc"])

    def step_over(self):
        with self.lock:
            self._before_forward()
            return self._step_over_noundo()

    def _step_over_noundo(self):
        regs = self.regs()
        ins = self._insn(regs)
        if ins is not None and ins.valid and (ins.flow in ("jsr", "bsr") or ins.mnem == "trap"):
            return self._run_until(ins.end, "a7=$%x" % regs["a7"])
        return self.view(self.call("POST", "/debug/step", {"count": 1}))

    def step_out(self):
        with self.lock:
            st = self._require_stopped()
            regs = self.regs()
            entry = bool(self.info and self.info.available and self.info.function(regs["pc"]) and
                         self.info.function(regs["pc"])[1] == regs["pc"] - self.info.base)
            frames = self.callstack(regs, entry)
            if len(frames) < 2:
                raise DebugError("cannot tell where this function returns to (no a6 chain and no verified return address)")
            ret = frames[1]
            self._snapshot(regs)
            return self._run_until(ret["pc"], "a7>$%x" % (ret["sp"] - 1))

    def step_line(self, over=True):
        with self.lock:
            self._before_forward()
            regs = self.regs()
            start = self.where(regs["pc"])
            if not (self.info and self.info.available) or start["line"] is None:
                return self._step_over_noundo() if over else self.view(self.call("POST", "/debug/step", {"count": 1}))
            start_sp = regs["a7"]
            for n in range(MAX_STEPS):
                v = self._step_over_noundo() if over else self.view(self.call("POST", "/debug/step", {"count": 1}))
                if v.get("state") != "stopped":
                    return v
                if (v.get("stop") or {}).get("kind") in ("breakpoint", "watch"):
                    return v
                w = v["where"]
                if (w["file"], w["line"]) != (start["file"], start["line"]) or w["function"] != start["function"]:
                    if w["line"] is not None and (self.info.is_line_start(v["pc"]) or w["function"] != start["function"]):
                        v["steps"] = n + 1
                        return v
            raise DebugError("stepped %d instructions without leaving the line (a loop on one line? use run to cursor)" % MAX_STEPS)

    def run_to(self, target):
        with self.lock:
            self._before_forward()
            addr = self._resolve_target(target)
            return self._run_until(addr)

    def _resolve_target(self, target):
        if isinstance(target, dict) and "line" in target:
            if not (self.info and self.info.available):
                raise DebugError("no source-level debug info: use an address", 400)
            addrs = self.info.addrs_for(target.get("file", ""), int(target["line"]))
            if not addrs:
                raise DebugError("no code on %s:%s" % (target.get("file"), target["line"]), 404)
            return addrs[0]
        return parse_addr(target.get("addr") if isinstance(target, dict) else target, self.symbols())

    def run_frames(self, n):
        with self.lock:
            self._before_forward()
            d = self.call("POST", "/emu/run", {"frames": max(1, min(int(n), 5000)), "pause": 1})
            st = self.status()
            return self.view(st if st.get("state") == "stopped" else self.call("POST", "/debug/break", {"timeout_ms": 5000}))

    # -- breakpoints ----------------------------------------------------------------
    def add_breakpoint(self, spec):
        with self.lock:
            sym = self.symbols()
            label, f, ln = "", None, None
            if spec.get("line") is not None:
                if not (self.info and self.info.available):
                    raise DebugError("no source-level debug info for this program: use an address or symbol", 400)
                f, ln = spec.get("file") or "", int(spec["line"])
                addrs = self.info.addrs_for(f, ln)
                if not addrs:
                    raise DebugError("no code on %s:%d" % (f, ln), 404)
                addrs = addrs[:1] if len(addrs) > 1 and len({self.info.function(a)[0] if self.info.function(a) else 0 for a in addrs}) == 1 else addrs
                label = "%s:%d" % (os.path.basename(f), ln)
            elif spec.get("addr") is not None:
                addrs = [parse_addr(spec["addr"], sym)]
                label = str(spec["addr"])
            else:
                raise DebugError('breakpoint: {"file","line"} or {"addr"}', 400)
            cond = spec.get("cond")
            native = None
            host = None
            if cond:
                try:
                    expr.parse(cond)
                except expr.ExprError as e:
                    raise DebugError("condition: %s" % e, 400)
                native = expr.to_native(cond, sym)
                host = None if native else cond
            b = Breakpoint(self.next_id, addrs, cond, host, bool(spec.get("once")), label, f, ln)
            self.next_id += 1
            for a in addrs:
                params = {"cond": "pc=$%x && %s" % (a, native)} if native else {"addr": "$%x" % a}
                if spec.get("once") and not host:
                    params["options"] = "once"
                b.native.append(self._native_add(params))
            self.bps.append(b)
            return b.json()

    def del_breakpoint(self, bid):
        with self.lock:
            for b in list(self.bps):
                if b.id == bid:
                    for n in b.native:
                        try:
                            self.call("DELETE", "/debug/breakpoints", {"index": n})
                        except DebugError:
                            pass
                    self.bps.remove(b)
                    return True
            raise DebugError("no breakpoint %s" % bid, 404)

    def add_watch(self, addr, size=2, mode="w", cond=None):
        if size not in (1, 2, 4):
            raise DebugError("size: 1, 2 or 4", 400)
        if mode not in ("w", "r", "rw"):
            raise DebugError("mode: w, r or rw", 400)
        with self.lock:
            a = parse_addr(addr, self.symbols())
            if cond:
                try:
                    expr.parse(cond)
                except expr.ExprError as e:
                    raise DebugError("condition: %s" % e, 400)
            w = Watch(self.next_id, a, size, mode, cond)
            self.next_id += 1
            if mode == "w":
                w.last = self.read_int(a, size)
                w.native = self._native_add({"cond": expr.native_changed(a, size)})
            self.watches.append(w)
            return w.json()

    def del_watch(self, wid):
        with self.lock:
            for w in list(self.watches):
                if w.id == wid:
                    if w.native is not None:
                        try:
                            self.call("DELETE", "/debug/breakpoints", {"index": w.native})
                        except DebugError:
                            pass
                    self.watches.remove(w)
                    return True
            raise DebugError("no watchpoint %s" % wid, 404)

    def run_host_watch(self, bound=5000):
        """Single-step until a read/rw watchpoint's bytes are accessed (or ``bound`` instructions)."""
        with self.lock:
            ws = [w for w in self.watches if w.mode in ("r", "rw")]
            if not ws:
                raise DebugError("no read/read-write watchpoint set", 400)
            self._before_forward()
            for n in range(max(1, min(bound, 200000))):
                regs = self.regs()
                ins = self._insn(regs)
                acc = accesses(ins, regs) if ins is not None and ins.valid else []
                v = self.view(self.call("POST", "/debug/step", {"count": 1}))
                for w in ws:
                    for a, s, k in acc:
                        if a < w.addr + w.size and w.addr < a + s and (w.mode == "rw" or k == "r"):
                            if w.cond and not self.host_true(w.cond):
                                continue
                            w.hits += 1
                            v["stop"] = {"reason": "breakpoint", "kind": "watch",
                                         "watch": [{"id": w.id, "addr": w.addr, "access": k, "insn": ins.render()}]}
                            v["steps"] = n + 1
                            return v
                if (v.get("stop") or {}).get("kind") in ("breakpoint",):
                    return v
            v["note"] = "no access within %d instructions" % bound
            return v

    # -- memory / registers (these invalidate the reverse history) ---------------------
    def read_memory(self, addr, length, allow_io=False):
        if length < 1 or length > 4096:
            raise DebugError("len: 1..4096", 400)
        if not allow_io and addr + length > IO_START:
            raise DebugError("range reaches the I/O area ($ff0000+): reads there have side effects; "
                             "pass io=1 to read anyway", 400)
        d = self.read(addr, length)
        if d is None:
            raise DebugError("memory read failed", 502)
        rows = []
        for o in range(0, len(d), 16):
            chunk = d[o:o + 16]
            n = self.nearest(addr + o)
            rows.append({"addr": addr + o, "hex": chunk.hex(), "ascii": "".join(chr(b) if 32 <= b < 127 else "." for b in chunk),
                         "symbol": None if n is None else (n[0] if n[1] == 0 else "%s+%d" % n)})
        return {"ok": True, "addr": addr, "len": len(d), "rows": rows}

    def write_memory(self, addr, hexbytes):
        with self.lock:
            self.call("POST", "/mem", {"addr": "0x%x" % addr, "hex": hexbytes})
            self.invalidate()
            return {"ok": True}

    def set_regs(self, values):
        with self.lock:
            clean = {}
            for k, v in values.items():
                if k not in NAMES + ["pc", "sr"]:
                    raise DebugError("register %r" % k, 400)
                clean[k] = "0x%x" % parse_addr(v)
            self.call("POST", "/cpu/regs", clean)
            self.invalidate()
            self.prev_regs = {}
            return self.view()

    def source(self, file):
        if not self.info:
            raise DebugError("no debug info", 404)
        from debuginfo import DebugInfoError
        try:
            return {"ok": True, "file": file, "lines": self.info.source(file)}
        except DebugInfoError as e:
            raise DebugError(str(e), 404)
