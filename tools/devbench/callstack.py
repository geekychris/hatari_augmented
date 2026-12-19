#!/usr/bin/env python3
"""Best-effort 68000 call stack: the a6 link chain, then a verified scan of the stack.

GCC code built with -fomit-frame-pointer has no a6 chain, so a return address
found on the stack is only accepted when the instruction just before it is a
jsr/bsr that ends exactly there.  Each frame says how it was found:
``a6`` (chain) or ``scan`` (verified guess).  Stdlib only.
"""
import m68k_dis

MAX_DEPTH = 64
SCAN_LONGS = 384


def call_site(read, ret, lo=0, hi=0xFFFFFFFF):
    """Address of the jsr/bsr that returns to ``ret``, or None."""
    if ret & 1 or not lo <= ret < hi:
        return None
    for k in (2, 4, 6):
        a = ret - k
        if a < lo:
            continue
        data = read(a, k)
        if data is None or len(data) < k:
            continue
        ins = m68k_dis.decode(bytes(data), 0, a)
        if ins and ins.valid and ins.size == k and ins.flow in ("jsr", "bsr"):
            return a
    return None


def walk(regs, read, code_range=(0, 0xFFFFFFFF), funcname=None, max_depth=MAX_DEPTH, entry=False):
    """regs: dict with pc, a6, a7; read(addr, n) -> bytes|None; code_range: where code lives;
    funcname(addr) -> name|None; entry=True when pc is the first instruction of a function
    (the return address is then at [a7])."""
    lo, hi = code_range
    name = funcname or (lambda a: None)
    pc, sp = regs["pc"], regs["a7"]
    frames = [{"pc": pc, "sp": sp, "how": "pc", "func": name(pc), "call_site": None, "verified": True}]
    seen = set()

    def long_at(a):
        d = read(a, 4)
        return None if d is None or len(d) < 4 else int.from_bytes(d, "big")

    last_sp = sp
    if entry:
        ret = long_at(sp)
        cs = call_site(read, ret, lo, hi) if ret is not None else None
        if cs is not None:
            frames.append({"pc": ret, "sp": sp + 4, "how": "scan", "func": name(ret), "call_site": cs, "verified": True})
            last_sp = sp + 4
            seen.add(sp)
    # the a6 chain
    fp = regs.get("a6", 0)
    while len(frames) < max_depth and fp and not fp & 1 and fp >= last_sp and fp not in seen:
        seen.add(fp)
        nxt, ret = long_at(fp), long_at(fp + 4)
        if nxt is None or ret is None:
            break
        cs = call_site(read, ret, lo, hi)
        if cs is None:
            break
        frames.append({"pc": ret, "sp": fp + 8, "how": "a6", "func": name(ret), "call_site": cs, "verified": True})
        last_sp = fp + 8
        if nxt <= fp:
            break
        fp = nxt
    # scan what is left of the stack for verified return addresses
    a = last_sp if len(frames) > 1 else sp
    n = 0
    while len(frames) < max_depth and n < SCAN_LONGS:
        v = long_at(a)
        if v is None:
            break
        if a not in seen:
            cs = call_site(read, v, lo, hi)
            if cs is not None and not any(f["pc"] == v and f["sp"] == a + 4 for f in frames):
                frames.append({"pc": v, "sp": a + 4, "how": "scan", "func": name(v), "call_site": cs, "verified": True})
        a += 2
        n += 1
    # the same return slot can be found by the chain and the scan: keep the first
    out, slots = [], set()
    for f in frames:
        key = (f["pc"], f["sp"])
        if key not in slots:
            slots.add(key)
            out.append(f)
    return out
