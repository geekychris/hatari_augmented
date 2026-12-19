"""Test doubles for the debugger tests: a scripted 68000 (FakeCpu, which really
executes the instruction kinds the dbtest fixture uses, via m68k_dis) behind an
HTTP server that speaks the subset of Hatari's agent API the debugger needs
(FakeAgent).  Not a test module."""
import copy
import json
import os
import re
import socket
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import m68k_dis

M32 = 0xFFFFFFFF
MEMSIZE = 0x40000
FRAME_INSNS = 100
FLAG = {"c": 1, "v": 2, "z": 4, "n": 8, "x": 16}


def sx(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


class Unsupported(Exception):
    pass


class FakeCpu:
    def __init__(self, image, base, sp=0x20000):
        self.mem = bytearray(MEMSIZE)
        self.mem[base:base + len(image)] = image
        self.hw = {}
        self.d, self.a = [0] * 8, [0] * 8
        self.a[7] = sp
        self.pc, self.sr = base, 0x2700
        self.insns = 0
        self.reads, self.writes = [], []        # (addr, size) log of the last instruction

    # -- memory ---------------------------------------------------------------
    def rd(self, addr, size, log=True):
        addr &= 0xFFFFFF
        if log:
            self.reads.append((addr, size))
        if addr >= 0xFF0000:
            return int.from_bytes(bytes(self.hw.get(addr + i, 0) for i in range(size)), "big")
        if addr + size > MEMSIZE:
            return 0
        return int.from_bytes(self.mem[addr:addr + size], "big")

    def wr(self, addr, size, val, log=True):
        addr &= 0xFFFFFF
        if log:
            self.writes.append((addr, size))
        b = (val & ((1 << 8 * size) - 1)).to_bytes(size, "big")
        if addr >= 0xFF0000:
            for i, x in enumerate(b):
                self.hw[addr + i] = x
        elif addr + size <= MEMSIZE:
            self.mem[addr:addr + size] = b

    def read_bytes(self, addr, n):
        return bytes(self.rd(addr + i, 1, log=False) for i in range(n))

    def write_bytes(self, addr, data):
        for i, x in enumerate(data):
            self.wr(addr + i, 1, x, log=False)

    # -- state -----------------------------------------------------------------
    def snapshot(self):
        return copy.deepcopy((self.mem, self.hw, self.d, self.a, self.pc, self.sr, self.insns))

    def restore(self, snap):
        self.mem, self.hw, self.d, self.a, self.pc, self.sr, self.insns = copy.deepcopy(snap)

    def regs(self):
        r = {"pc": self.pc, "sr": self.sr}
        for i in range(8):
            r["d%d" % i] = self.d[i]
            r["a%d" % i] = self.a[i]
        r["usp"] = self.a[7]
        return r

    def set_flags(self, res, size, carry=0, overflow=0):
        bits = 8 * size
        res &= (1 << bits) - 1
        sr = self.sr & ~0x0F
        sr |= (res == 0) << 2 | (res >> (bits - 1)) << 3 | overflow << 1 | carry
        self.sr = sr

    def cond(self, name):
        f = lambda k: bool(self.sr & FLAG[k])
        n, v, z, c = f("n"), f("v"), f("z"), f("c")
        return {"t": True, "f": False, "hi": not c and not z, "ls": c or z, "cc": not c, "cs": c, "ne": not z,
                "eq": z, "vc": not v, "vs": v, "pl": not n, "mi": n, "ge": n == v, "lt": n != v,
                "gt": not z and n == v, "le": z or n != v}[name]

    # -- operands ----------------------------------------------------------------
    def ea_addr(self, op, size, advance=True):
        k = op.kind
        if k == "ind":
            return self.a[op.reg]
        if k == "post":
            a = self.a[op.reg]
            if advance:
                self.a[op.reg] = (a + (2 if op.reg == 7 and size == 1 else size)) & M32
            return a
        if k == "pre":
            if advance:
                self.a[op.reg] = (self.a[op.reg] - (2 if op.reg == 7 and size == 1 else size)) & M32
            return self.a[op.reg]
        if k == "disp":
            return (self.a[op.reg] + op.val) & M32
        if k == "idx":
            m = re.fullmatch(r"([da])(\d)\.([wl])", op.idx)
            r = (self.a if m.group(1) == "a" else self.d)[int(m.group(2))]
            r = sx(r, 16) if m.group(3) == "w" else sx(r, 32)
            return (self.a[op.reg] + op.val + r) & M32
        if k in ("absw", "absl", "pcd"):
            return op.val & M32
        raise Unsupported(k)

    def get(self, op, size):
        k = op.kind
        if k == "dn":
            return self.d[op.reg] & ((1 << 8 * size) - 1)
        if k == "an":
            return self.a[op.reg] & ((1 << 8 * size) - 1)
        if k == "imm":
            return op.val
        if k == "q":
            return op.val & ((1 << 8 * size) - 1)
        return self.rd(self.ea_addr(op, size), size)

    def put(self, op, size, val, addr=None):
        k = op.kind
        mask = (1 << 8 * size) - 1
        if k == "dn":
            self.d[op.reg] = (self.d[op.reg] & ~mask & M32) | (val & mask)
        elif k == "an":
            self.a[op.reg] = sx(val, 8 * size) & M32
        else:
            self.wr(self.ea_addr(op, size) if addr is None else addr, size, val)

    # -- execution ---------------------------------------------------------------
    def fetch(self):
        buf = bytes(self.mem[self.pc:self.pc + 12]) if self.pc < MEMSIZE - 12 else b"\0" * 12
        return m68k_dis.decode(buf, 0, self.pc)

    def step(self):
        ins = self.fetch()
        self.reads, self.writes = [], []
        if not ins.valid:
            raise Unsupported("invalid instruction at %x" % self.pc)
        sz = {"b": 1, "w": 2, "l": 4}.get(ins.sz, 4)
        m, ops = ins.mnem, ins.ops
        nxt = ins.end
        if m == "nop":
            pass
        elif m == "moveq":
            v = ops[0].val & M32
            self.d[ops[1].reg] = v
            self.set_flags(v, 4)
        elif m in ("move", "movea"):
            if ops[1].kind == "sr" or ops[0].kind in ("sr", "usp") or ops[1].kind == "usp":
                raise Unsupported(ins.text)
            v = self.get(ops[0], sz)
            if m == "movea" and sz == 2:
                v = sx(v, 16) & M32
                self.a[ops[1].reg] = v
            else:
                self.put(ops[1], sz, v)
                if ops[1].kind != "an":
                    self.set_flags(v, sz)
        elif m == "clr":
            self.put(ops[0], sz, 0)
            self.set_flags(0, sz)
        elif m in ("addq", "subq", "add", "sub", "cmp", "cmpi", "adda", "suba"):
            src = self.get(ops[0], sz)
            if m in ("addq", "subq"):
                src = ops[0].val
            dst_op = ops[-1]
            if m in ("adda", "suba"):
                src = sx(src, 8 * sz)
                cur = self.a[dst_op.reg]
                self.a[dst_op.reg] = (cur + src if m == "adda" else cur - src) & M32
            else:
                addr = None
                if dst_op.kind not in ("dn", "an"):
                    addr = self.ea_addr(dst_op, sz)
                cur = self.get(dst_op, sz) if addr is None else self.rd(addr, sz)
                mask = (1 << 8 * sz) - 1
                add = m in ("addq", "add")
                res = (cur + src if add else cur - src) & mask
                if dst_op.kind == "an":
                    delta = src if add else -src
                    self.a[dst_op.reg] = (self.a[dst_op.reg] + delta) & M32
                else:
                    carry = (cur + src > mask) if add else (cur < src)
                    sa, sb, sr_ = sx(cur, 8 * sz), sx(src, 8 * sz), sx(res, 8 * sz)
                    ov = (sa >= 0) == (sb >= 0 if add else sb < 0) and (sa >= 0) != (sr_ >= 0) if add else \
                        ((sa >= 0) != (sb >= 0) and (sa >= 0) != (sr_ >= 0))
                    self.set_flags(res, sz, int(carry), int(bool(ov)))
                    if m not in ("cmp", "cmpi"):
                        self.put(dst_op, sz, res, addr)
        elif m == "tst":
            self.set_flags(self.get(ops[0], sz), sz)
        elif m == "lea":
            self.a[ops[1].reg] = self.ea_addr(ops[0], 4) & M32
        elif m == "link":
            self.a[7] = (self.a[7] - 4) & M32
            self.wr(self.a[7], 4, self.a[ops[0].reg])
            self.a[ops[0].reg] = self.a[7]
            self.a[7] = (self.a[7] + sx(ops[1].val, 16)) & M32
        elif m == "unlk":
            self.a[7] = self.a[ops[0].reg]
            self.a[ops[0].reg] = self.rd(self.a[7], 4)
            self.a[7] = (self.a[7] + 4) & M32
        elif ins.flow in ("bsr", "jsr"):
            self.a[7] = (self.a[7] - 4) & M32
            self.wr(self.a[7], 4, nxt)
            if ins.target is None:
                nxt = self.ea_addr(ops[0], 4)
            else:
                nxt = ins.target
        elif ins.flow in ("bra", "jmp"):
            nxt = ins.target if ins.target is not None else self.ea_addr(ops[0], 4)
        elif ins.flow == "bcc":
            if self.cond(m[1:]):
                nxt = ins.target
        elif ins.flow == "dbcc":
            c = m[2:]
            if not self.cond("f" if c == "f" else c):
                n = (self.d[ops[0].reg] - 1) & 0xFFFF
                self.d[ops[0].reg] = (self.d[ops[0].reg] & ~0xFFFF & M32) | n
                if n != 0xFFFF:
                    nxt = ins.target
        elif ins.flow == "rts":
            nxt = self.rd(self.a[7], 4)
            self.a[7] = (self.a[7] + 4) & M32
        else:
            raise Unsupported(ins.text)
        self.pc = nxt & M32
        self.insns += 1
        return ins


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Bp:
    def __init__(self, index, expr, once=False, cond=None, addr=None):
        self.index, self.expr, self.once, self.cond, self.addr, self.hits, self.last = index, expr, once, cond, addr, 0, None


class FakeAgent:
    """An HTTP server speaking the agent API over a FakeCpu.  ``load_runs_frame``
    makes /state/load run one frame after restoring, as the real one does."""

    def __init__(self, cpu, symbols=None, info=None):
        self.cpu, self.symbols = cpu, symbols or {}
        self.info = info or {}
        self.state = "stopped"
        self.stop = {"reason": "user"}
        self.bps, self.next_index = [], 1
        self.snaps = {}
        self.dir = tempfile.mkdtemp(prefix="fakeagent-")
        self.frame = 0
        self.load_runs_frame = False
        self.log = []
        self.lock = threading.RLock()
        self.server = None

    # -- bp evaluation ---------------------------------------------------------
    def val(self, text):
        t = text.strip()
        m = re.fullmatch(r"\(\s*\$?([0-9a-fA-F]+)\s*\)\.([bwl])", t)
        if m:
            return self.cpu.rd(int(m.group(1), 16), {"b": 1, "w": 2, "l": 4}[m.group(2)], log=False)
        if t.startswith("$"):
            return int(t[1:], 16)
        if re.fullmatch(r"\d+", t):
            return int(t)
        r = self.cpu.regs()
        if t in r:
            return r[t]
        if t in self.symbols:
            return self.symbols[t]
        raise ValueError("bad value %r" % t)

    def cond_true(self, bp):
        for term in re.split(r"\s*&&\s*", bp.cond):
            m = re.fullmatch(r"(.+?)\s*([=!<>])\s*(.+)", term)
            if not m:
                raise ValueError("bad condition %r" % bp.cond)
            lhs, op, rhs = m.groups()
            a, b = self.val(lhs), self.val(rhs)
            if op == "!" and lhs.strip() == rhs.strip():            # value changed since last look
                ok = bp.last is not None and a != bp.last
                bp.last = a
            else:
                ok = {"=": a == b, "!": a != b, "<": a < b, ">": a > b}[op]
            if not ok:
                return False
        return True

    def hit(self):
        pc = self.cpu.pc
        for bp in list(self.bps):
            if (bp.addr is not None and bp.addr == pc) or (bp.addr is None and bp.cond):
                if bp.cond and not self.cond_true(bp):
                    continue
                if bp.addr is not None and bp.cond and not self.cond_true(bp):
                    continue
                bp.hits += 1
                if bp.once:
                    self.bps.remove(bp)
                return bp
        return None

    def prime(self, bp):
        if bp.cond:
            m = re.fullmatch(r"\s*(\(.+\)\.[bwl])\s*!\s*(\(.+\)\.[bwl])\s*", bp.cond)
            if m:
                bp.last = self.val(m.group(1))

    def run(self, limit):
        """Execute until a breakpoint hits; returns the hit or None after ``limit`` instructions."""
        for _ in range(limit):
            self.cpu.step()
            bp = self.hit()
            if bp:
                self.stop = {"reason": "breakpoint", "count": bp.index, "pc": "0x%06x" % self.cpu.pc}
                return bp
        return None

    # -- JSON ------------------------------------------------------------------
    def regs_json(self):
        out = {}
        for k, v in self.cpu.regs().items():
            out[k] = "0x%04x" % v if k == "sr" else "0x%08x" % v
        return out

    def stop_json(self):
        pc = self.cpu.pc
        ins = self.cpu.fetch()
        return {"ok": True, "stopped": True, "state": "stopped", "frame": self.frame, "pc": "0x%06x" % pc,
                "stop": self.stop, "regs": self.regs_json(),
                "disasm": [{"addr": "0x%06x" % pc, "text": "%08x %s" % (pc, ins.text)}]}

    # -- routes ---------------------------------------------------------------
    def handle(self, method, path, q, body):
        with self.lock:
            self.log.append((method, path, dict(q)))
            return self._route(method, path, q, body)

    def _route(self, method, path, q, body):
        cpu = self.cpu
        stopped = self.state == "stopped"
        if path == "/status":
            if self.state == "running":         # a run in progress advances while someone looks
                if self.run(2000):
                    self.state = "stopped"
            return 200, {"ok": True, "state": self.state, "frame": self.frame, "pc": "0x%06x" % cpu.pc,
                         "machine": "ste", "cpu": 0, "breakpoints": len(self.bps)}
        if path == "/cpu/regs" and method == "GET":
            return 200, dict(ok=True, **self.regs_json())
        if path == "/cpu/regs" and method == "POST":
            if self.state == "running":
                return 409, {"ok": False, "error": "not paused"}
            for k, v in q.items():
                n = int(v, 0)
                if k == "pc":
                    cpu.pc = n
                elif k == "sr":
                    cpu.sr = n
                elif re.fullmatch(r"d[0-7]", k):
                    cpu.d[int(k[1])] = n & M32
                elif re.fullmatch(r"a[0-7]", k):
                    cpu.a[int(k[1])] = n & M32
            return 200, {"ok": True}
        if path == "/mem" and method == "GET":
            a, n = int(q["addr"], 0), int(q.get("len", 256))
            data = cpu.read_bytes(a, n)
            if q.get("format") == "bin":
                return 200, data
            return 200, {"ok": True, "addr": "0x%06x" % a, "len": n, "hex": data.hex()}
        if path == "/mem" and method == "POST":
            hexs = q.get("hex") or body.decode().strip()
            cpu.write_bytes(int(q["addr"], 0), bytes.fromhex(re.sub(r"\s", "", hexs)))
            return 200, {"ok": True}
        if path == "/debug/break":
            if self.state == "running":
                self.run(2000)
            self.state = "stopped"
            self.stop = {"reason": "user"} if self.stop.get("reason") != "breakpoint" else self.stop
            return 200, self.stop_json()
        if path == "/debug/continue":
            if q.get("wait") in ("1", "true"):
                bp = self.run(100000)
                if bp is None:
                    self.state = "running"
                    return 200, {"ok": True, "stopped": False, "state": "running"}
                self.state = "stopped"
                return 200, self.stop_json()
            self.state = "running"
            return 200, {"ok": True, "state": "running"}
        if path == "/debug/wait":
            if self.state == "running":
                bp = self.run(100000)
                if bp is None:
                    return 200, {"ok": True, "stopped": False}
                self.state = "stopped"
            return 200, self.stop_json()
        if path == "/debug/step":
            if not stopped:
                return 409, {"ok": False, "error": "not stopped"}
            for _ in range(int(q.get("count", 1))):
                cpu.step()
            self.stop = {"reason": "step"}
            return 200, self.stop_json()
        if path == "/debug/next":
            if not stopped:
                return 409, {"ok": False, "error": "not stopped"}
            ins = cpu.fetch()
            if ins.flow in ("bsr", "jsr"):
                target_sp, ret = cpu.a[7], ins.end
                for _ in range(200000):
                    cpu.step()
                    if cpu.pc == ret and cpu.a[7] == target_sp:
                        break
                    bp = self.hit()
                    if bp:
                        self.stop = {"reason": "breakpoint", "count": bp.index}
                        return 200, self.stop_json()
            else:
                cpu.step()
            self.stop = {"reason": "step"}
            return 200, self.stop_json()
        if path == "/debug/breakpoints":
            if method == "GET":
                return 200, {"ok": True, "breakpoints": [
                    {"index": b.index, "expression": b.cond or "pc = $%x" % b.addr, "hits": b.hits, "once": b.once, "trace": False}
                    for b in self.bps]}
            if method == "POST":
                once = "once" in q.get("options", "")
                if "addr" in q:
                    a = q["addr"]
                    addr = self.symbols[a] if a in self.symbols else int(a.replace("$", "0x"), 0)
                    bp = Bp(self.next_index, a, once, None, addr)
                else:
                    bp = Bp(self.next_index, q["cond"], once, q["cond"])
                    m = re.search(r"pc\s*=\s*\$([0-9a-fA-F]+)", q["cond"])
                    try:
                        self.prime(bp)
                    except ValueError:
                        return 400, {"ok": False, "error": "bad condition"}
                self.next_index += 1
                self.bps.append(bp)
                return 200, {"ok": True, "index": bp.index}
            if method == "DELETE":
                if q.get("index") == "all":
                    self.bps.clear()
                else:
                    self.bps = [b for b in self.bps if b.index != int(q["index"])]
                return 200, {"ok": True}
        if path == "/debug/cmd":
            c = q.get("cmd", "")
            if c == "e TEXT":
                return 200, {"ok": True, "output": "= $%x (hex)" % 0x10000}
            m = re.fullmatch(r"info (\w+)", c)
            if m and m.group(1) in self.info:
                return 200, {"ok": True, "output": self.info[m.group(1)]}
            return 200, {"ok": True, "output": ""}
        if path == "/state/save":
            self.snaps[q["path"]] = (cpu.snapshot(), self.frame, self.state, dict(self.stop))
            with open(q["path"], "wb") as f:
                f.write(b"\0" * 1024)
            return 200, {"ok": True}
        if path == "/state/load":
            if q["path"] not in self.snaps:
                return 404, {"ok": False, "error": "no such snapshot"}
            snap, frame, state, stop = self.snaps[q["path"]]
            cpu.restore(snap)
            self.frame = frame
            self.stop = stop
            if self.load_runs_frame:
                for _ in range(FRAME_INSNS):
                    cpu.step()
            self.state = "stopped" if q.get("pause", "0") in ("1", "true") or state == "stopped" else state
            return 200, {"ok": True}
        if path == "/emu/run":
            n = int(q.get("frames", 1))
            if self.state == "stopped" and not q.get("pause"):
                pass
            bp = self.run(n * FRAME_INSNS)
            self.frame += n
            self.state = "stopped" if bp else ("paused" if q.get("pause", "1") != "0" else "running")
            return 200, {"ok": True, "state": self.state, "frame": self.frame}
        if path.startswith("/input/") or path in ("/emu/pause", "/emu/resume", "/config"):
            return 200, {"ok": True}
        if path == "/screen":
            return 200, self.screen_png()
        return 404, {"ok": False, "error": "no route " + path}

    def screen_png(self):
        """A 64x40 PNG derived from machine state: background = palette register 0 ($ffff8240,
        4 bits per channel), plus a bar whose width is the dbtest ``counter`` word.  Deterministic."""
        if "counter" not in self.symbols:
            return b"\x89PNG fake"
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "games"))
        import walkthrough as wt
        pal = self.cpu.rd(0xFFFF8240, 2, log=False) & 0x777
        bg = tuple(((pal >> sh) & 7) * 36 for sh in (8, 4, 0))
        bar = self.cpu.rd(self.symbols["counter"], 2, log=False)
        return wt.make_png(64, 40, lambda x, y: (255, 200, 0) if 16 <= y < 24 and x < 8 * bar else bg)

    # -- serving --------------------------------------------------------------------
    def start(self):
        agent = self

        class H(BaseHTTPRequestHandler):
            wbufsize = 1 << 16      # one send per reply: no Nagle/delayed-ACK stall

            def log_message(self, *a):
                pass

            def serve(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(n) if n else b""
                u = urllib.parse.urlsplit(self.path)
                q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
                if body and "x-www-form-urlencoded" in (self.headers.get("Content-Type") or ""):
                    q.update({k: v[0] for k, v in urllib.parse.parse_qs(body.decode()).items()})
                try:
                    code, out = agent.handle(self.command, u.path, q, body)
                except Unsupported as e:
                    code, out = 500, {"ok": False, "error": "fake cpu: %s" % e}
                ctype = "application/json"
                if isinstance(out, bytes):
                    ctype = "image/png" if out.startswith(b"\x89PNG") else "application/octet-stream"
                else:
                    out = json.dumps(out).encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

            do_GET = do_POST = do_DELETE = serve

        self.port = free_port()
        self.server = ThreadingHTTPServer(("127.0.0.1", self.port), H)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        return self.port

    def stop_server(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        for f in os.listdir(self.dir):
            try:
                os.unlink(os.path.join(self.dir, f))
            except OSError:
                pass


class ToyBench:
    """What debugger.DebugSession needs of devbench.Bench: agent(), port, program_symbols()."""

    def __init__(self, port, symbols=None):
        self.port, self.syms = port, symbols or {}

    def agent(self, method, path, body=None, ctype=None, timeout=60):
        import urllib.error
        import urllib.request
        req = urllib.request.Request("http://127.0.0.1:%d%s" % (self.port, path), data=body, method=method)
        if body is not None:
            req.add_header("Content-Type", ctype or "application/x-www-form-urlencoded")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, r.headers.get("Content-Type", ""), r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Content-Type", ""), e.read()

    def program_symbols(self):
        return [(a, "T", n) for n, a in self.syms.items()]


_CACHE = {}


def dbtest_rig(**kw):
    """-> (FakeAgent started, ToyBench, labels, DebugInfo, source lines) for the dbtest fixture."""
    import sys
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(here, "testprog"))
    import load
    if "dbtest" not in _CACHE:
        _CACHE["dbtest"] = load.load()
    img, labels, info, src = _CACHE["dbtest"]
    cpu = FakeCpu(img, load.BASE)
    cpu.a[7] = 0x20000
    agent = FakeAgent(cpu, symbols={k: v for k, v in labels.items()}, **kw)
    agent.start()
    return agent, ToyBench(agent.port, {k: v for k, v in labels.items() if k in ("main", "sum", "counter", "start")}), labels, info, src


def serve_dbtest(port=None):
    """Start the dbtest fake agent (no emulator needed) and return (agent, port)."""
    agent, _, _, _, _ = dbtest_rig()
    return agent, agent.port


if __name__ == "__main__":
    import sys
    import time
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "games"))
    _a, _p = serve_dbtest()
    print("fake dbtest agent on port %d (ctrl-c to stop)" % _p, flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
