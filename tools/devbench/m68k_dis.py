#!/usr/bin/env python3
"""A 68000 integer-instruction disassembler producing structured instructions.

    decode(buf, off, pc) -> Insn

Covers the whole 68000 integer instruction set.  Everything else (68020+
extension forms, FPU, MMU, line-A/F, illegal encodings, truncated input) is
returned as a one-word (or one-byte) ``dc.w`` / ``dc.b`` data item, so the
caller can always walk a buffer.  The text is Motorola syntax in the exact
dialect ``m68k_asm`` accepts, so ``decode -> render -> assemble`` round-trips.

Stdlib only.
"""

CONDS = ["t", "f", "hi", "ls", "cc", "cs", "ne", "eq", "vc", "vs", "pl", "mi", "ge", "lt", "gt", "le"]
SIZES = {0: "b", 1: "w", 2: "l"}
SIZE_BYTES = {"b": 1, "w": 2, "l": 4}

# effective-address classes (sets of operand kinds)
ALL = {"dn", "an", "ind", "post", "pre", "disp", "idx", "absw", "absl", "pcd", "pcx", "imm"}
DATA = ALL - {"an"}
MEM = ALL - {"dn", "an"}
CTRL = {"ind", "disp", "idx", "absw", "absl", "pcd", "pcx"}
ALT = {"dn", "an", "ind", "post", "pre", "disp", "idx", "absw", "absl"}
DATA_ALT = ALT - {"an"}
MEM_ALT = ALT - {"dn", "an"}
CTRL_ALT = CTRL - {"pcd", "pcx"}


def sx(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


class Op:
    """One operand.  ``kind`` is one of the EA kinds above plus: sr ccr usp
    list (val=register mask text) tgt (branch target) q (quick immediate)."""
    __slots__ = ("kind", "reg", "val", "idx", "size", "text")

    def __init__(self, kind, reg=0, val=0, idx=None, size=None, text=None):
        self.kind, self.reg, self.val, self.idx, self.size, self.text = kind, reg, val, idx, size, text

    def render(self, namer=None):
        k = self.kind
        name = None
        if namer and k in ("absw", "absl", "pcd", "pcx", "tgt"):
            name = namer(self.val & 0xFFFFFFFF if k != "absw" else self.val & 0xFFFFFFFF)
        if self.text and k in ("idx", "pcx"):
            return self.text            # 68020 full-format / scaled index (no assembler support)
        if k == "dn":
            return "d%d" % self.reg
        if k == "an":
            return "a%d" % self.reg
        if k == "ind":
            return "(a%d)" % self.reg
        if k == "post":
            return "(a%d)+" % self.reg
        if k == "pre":
            return "-(a%d)" % self.reg
        if k == "disp":
            return "%d(a%d)" % (self.val, self.reg)
        if k == "idx":
            return "%d(a%d,%s)" % (self.val, self.reg, self.idx)
        if k == "absw":
            v = self.val & 0xFFFFFFFF
            return (name or ("$%04x" % v if v < 0x8000 else "$%08x" % v)) + ".w"
        if k == "absl":
            return (name or "$%08x" % self.val) + ".l"
        if k == "pcd":
            return (name or "$%08x" % self.val) + "(pc)"
        if k == "pcx":
            return "%s(pc,%s)" % (name or "$%08x" % self.val, self.idx)
        if k == "tgt":
            return name or "$%08x" % self.val
        if k == "imm":
            return "#$%0*x" % (SIZE_BYTES[self.size] * 2, self.val)
        if k == "q":
            return "#%d" % self.val
        if k == "sr":
            return "sr"
        if k == "ccr":
            return "ccr"
        if k == "usp":
            return "usp"
        if k == "list":
            return self.text
        raise ValueError(k)

    def __repr__(self):
        return "Op(%s)" % self.render()


def reglist(mask, predec):
    """Register mask -> 'd0-d3/a0'.  In the pre-decrement form bit 0 is a7."""
    regs = []
    for i in range(16):
        bit = (15 - i) if predec else i
        if mask >> bit & 1:
            regs.append(i)
    out = []
    i = 0
    while i < len(regs):
        j = i
        while j + 1 < len(regs) and regs[j + 1] == regs[j] + 1 and (regs[j + 1] != 8):
            j += 1
        nm = lambda r: ("d%d" % r) if r < 8 else ("a%d" % (r - 8))
        out.append(nm(regs[i]) if i == j else "%s-%s" % (nm(regs[i]), nm(regs[j])))
        i = j + 1
    return "/".join(out)


class Insn:
    __slots__ = ("addr", "size", "data", "mnem", "sz", "ops", "flow", "target", "refs", "valid", "acc", "v020")

    def __init__(self, addr, data, mnem, sz=None, ops=(), flow=None, target=None, refs=(), valid=True):
        self.addr, self.data, self.mnem, self.sz = addr, bytes(data), mnem, sz
        self.size = len(self.data)
        self.ops, self.flow, self.target, self.refs, self.valid = list(ops), flow, target, list(refs), valid
        self.v020 = False       # needs a 68020+ (the in-tree assembler cannot encode it)
        self.acc = ""           # access letter per operand: r w m (rmw) a (address only) - (none)

    @property
    def end(self):
        return self.addr + self.size

    def render(self, namer=None):
        """Motorola text.  ``namer(addr) -> str|None`` names absolute
        addresses and branch targets; None gives hex."""
        if not self.valid:
            if self.size == 1:
                return "dc.b $%02x" % self.data[0]
            return "dc.w $%04x" % (self.data[0] << 8 | self.data[1])
        m = self.mnem + ("." + self.sz if self.sz else "")
        if not self.ops:
            return m
        return m + " " + ",".join(o.render(namer) for o in self.ops)

    text = property(lambda self: self.render())

    def __repr__(self):
        return "Insn(%08x %s)" % (self.addr, self.render())


def _data(addr, buf, off):
    n = 2 if off + 2 <= len(buf) else 1
    return Insn(addr, buf[off:off + n], "dc.w" if n == 2 else "dc.b", valid=False)


class _Rd:
    """Extension-word reader over buf; ``ok`` turns False when it runs dry."""

    def __init__(self, buf, off, pc):
        self.buf, self.start, self.pos, self.pc, self.ok = buf, off, off + 2, pc, True
        self.v020 = False

    def word(self):
        if self.pos + 2 > len(self.buf):
            self.ok = False
            return 0
        v = self.buf[self.pos] << 8 | self.buf[self.pos + 1]
        self.pos += 2
        return v

    def long(self):
        hi = self.word()
        return hi << 16 | self.word()

    def addr(self):
        """Address of the next extension word."""
        return self.pc + (self.pos - self.start)


def _index(w):
    """Brief extension word -> index text, or None for the 68020 full format
    or a scaled index (decoded by ``_ea020``)."""
    if w & 0x700:
        return None
    return "%s%d.%s" % ("a" if w & 0x8000 else "d", w >> 12 & 7, "l" if w & 0x800 else "w")


def _ea020(rd, w, base, pcaddr):
    """68020+ indexed EA: scaled brief word or full format (base/outer
    displacement, memory indirect, suppressed base/index).  Returns an
    ``idx``/``pcx`` Op whose ``text`` is the Motorola rendering, or None for a
    reserved encoding.  ``pcaddr`` is the address of the extension word for
    pc-relative modes.  The in-tree assembler does not encode these, so the
    export falls back to dc.w for them."""
    rd.v020 = True
    xn = "%s%d.%s" % ("a" if w & 0x8000 else "d", w >> 12 & 7, "l" if w & 0x800 else "w")
    scale = 1 << (w >> 9 & 3)
    if scale > 1:
        xn += "*%d" % scale
    kind = "pcx" if pcaddr is not None else "idx"
    if not w & 0x100:                                   # brief word, scaled index
        d8 = sx(w, 8)
        if pcaddr is not None:
            return Op(kind, 0, (pcaddr + d8) & 0xFFFFFFFF, xn, text="$%08x(pc,%s)" % ((pcaddr + d8) & 0xFFFFFFFF, xn))
        return Op(kind, 0, d8, xn, text="%d(%s,%s)" % (d8, base, xn))
    bs, is_ = bool(w & 0x80), bool(w & 0x40)
    bdsz, iis = w >> 4 & 3, w & 7
    if w & 8 or bdsz == 0 or (is_ and iis > 3) or (not is_ and iis == 4):
        return None
    bd = 0
    if bdsz == 2:
        bd = sx(rd.word(), 16)
    elif bdsz == 3:
        bd = sx(rd.long(), 32)
    od = None
    if iis & 3 == 2:
        od = sx(rd.word(), 16)
    elif iis & 3 == 3:
        od = sx(rd.long(), 32)
    if not rd.ok:
        return None
    inner = []
    if bdsz > 1:
        inner.append("$%x" % bd if bd >= 0 else "-$%x" % -bd)
    if bs:
        if pcaddr is not None:
            inner.append("zpc")
    else:
        inner.append(base)
    ix = None if is_ else xn
    if iis == 0:
        text = "(%s)" % ",".join(inner + ([ix] if ix else []))
    else:
        postindexed = ix is not None and iis >= 5
        pre = inner + ([ix] if ix and not postindexed else [])
        text = "([%s]" % ",".join(pre)
        if postindexed:
            text += "," + ix
        if od is not None:
            text += ",$%x" % od if od >= 0 else ",-$%x" % -od
        text += ")"
    return Op(kind, 0, bd & 0xFFFFFFFF, xn, text=text)


def _ea(rd, mode, reg, size, allowed):
    if mode == 0:
        op = Op("dn", reg)
    elif mode == 1:
        op = Op("an", reg)
    elif mode == 2:
        op = Op("ind", reg)
    elif mode == 3:
        op = Op("post", reg)
    elif mode == 4:
        op = Op("pre", reg)
    elif mode == 5:
        op = Op("disp", reg, sx(rd.word(), 16))
    elif mode == 6:
        w = rd.word()
        ix = _index(w)
        if ix is None:
            op = _ea020(rd, w, "a%d" % reg, None)
            if op is None:
                return None
            op.reg = reg
        else:
            op = Op("idx", reg, sx(w, 8), ix)
    elif reg == 0:
        op = Op("absw", 0, sx(rd.word(), 16))
    elif reg == 1:
        op = Op("absl", 0, rd.long())
    elif reg == 2:
        a = rd.addr()
        op = Op("pcd", 0, (a + sx(rd.word(), 16)) & 0xFFFFFFFF)
    elif reg == 3:
        a = rd.addr()
        w = rd.word()
        ix = _index(w)
        if ix is None:
            op = _ea020(rd, w, "pc", a)
            if op is None:
                return None
        else:
            op = Op("pcx", 0, (a + sx(w, 8)) & 0xFFFFFFFF, ix)
    elif reg == 4:
        if size == "l":
            op = Op("imm", 0, rd.long(), size="l")
        elif size == "w":
            op = Op("imm", 0, rd.word(), size="w")
        else:
            v = rd.word()
            if v > 0xFF:            # not canonical: the assembler would write 0 here
                return None
            op = Op("imm", 0, v, size="b")
    else:
        return None
    if op.kind not in allowed or not rd.ok:
        return None
    return op


def _ea_at(rd, w, size, allowed):
    return _ea(rd, w >> 3 & 7, w & 7, size, allowed)


def _refs(ops, acc, size):
    """Static memory references of the operands; acc is a string of access
    letters per operand: r read, w write, m read-modify-write, a address only
    (lea/pea/jmp/jsr), - none."""
    out = []
    n = SIZE_BYTES.get(size, 4) if size else 4
    for op, a in zip(ops, acc):
        if a == "-" or op.kind in ("dn", "an", "imm", "q", "sr", "ccr", "usp", "list", "tgt"):
            continue
        kind = {"r": "read", "w": "write", "m": "rmw", "a": "ref"}[a]
        if op.kind in ("absw", "absl", "pcd", "pcx"):
            out.append((kind, op.val & 0xFFFFFFFF, n))
        else:
            out.append(("dyn" if a != "a" else "dynref", None, n))
    return out


def decode(buf, off, pc):
    """Decode one instruction at buf[off:] located at address pc."""
    if off + 2 > len(buf):
        return _data(pc, buf, off) if off < len(buf) else None
    w = buf[off] << 8 | buf[off + 1]
    rd = _Rd(buf, off, pc)
    r = _decode(w, rd, pc)
    if r is None or not rd.ok:
        return _data(pc, buf, off)
    mnem, sz, ops, acc, flow, target = r
    ins = Insn(pc, buf[off:rd.pos], mnem, sz, ops, flow, target, _refs(ops, acc, sz))
    ins.acc = acc
    ins.v020 = rd.v020 or mnem in ("extb", "rtd") or (mnem == "link" and sz == "l")
    return ins


def _decode(w, rd, pc):
    top = w >> 12
    reg = w >> 9 & 7
    mode = w >> 3 & 7
    ereg = w & 7
    sz = SIZES.get(w >> 6 & 3)

    def ea(size, allowed, m=mode, r=ereg):
        return _ea(rd, m, r, size, allowed)

    if top == 0:
        if w & 0x138 == 0x108:                          # movep
            opm = w >> 6 & 7
            if opm < 4:
                return None
            d = Op("disp", ereg, sx(rd.word(), 16))
            s = "w" if opm in (4, 6) else "l"
            if opm < 6:
                return ("movep", s, [d, Op("dn", reg)], "rw", None, None)
            return ("movep", s, [Op("dn", reg), d], "rw", None, None)
        if w & 0x100:                                   # dynamic bit ops
            name = ["btst", "bchg", "bclr", "bset"][w >> 6 & 3]
            allowed = DATA if name == "btst" else DATA_ALT
            d = ea("b", allowed)
            if d is None:
                return None
            return (name, None, [Op("dn", reg), d], "-r" if name == "btst" else "-m", None, None)
        sel = w >> 9 & 7
        if sel == 4:                                    # static bit ops
            name = ["btst", "bchg", "bclr", "bset"][w >> 6 & 3]
            n = rd.word()
            if n > 0xFF:
                return None
            d = ea("b", DATA - {"imm"} if name == "btst" else DATA_ALT)
            if d is None or (name == "btst" and d.kind == "imm"):
                return None
            return (name, None, [Op("q", val=n), d], "-r" if name == "btst" else "-m", None, None)
        names = {0: "ori", 1: "andi", 2: "subi", 3: "addi", 5: "eori", 6: "cmpi"}
        if sel not in names or sz is None:
            return None
        name = names[sel]
        if w & 0xF1BF == 0x003C and sel in (0, 1, 5):   # to ccr / sr
            if w & 0x40 == 0:
                v = rd.word()
                if v > 0xFF:
                    return None
                return (name, None, [Op("imm", val=v, size="b"), Op("ccr")], "--", None, None)
            if w & 0x40:
                return (name, None, [Op("imm", val=rd.word(), size="w"), Op("sr")], "--", None, None)
            return None
        iv = rd.long() if sz == "l" else rd.word()
        if sz == "b" and iv > 0xFF:
            return None
        imm = Op("imm", val=iv, size=sz)
        d = ea(sz, (DATA - {"imm"}) if name == "cmpi" else DATA_ALT)
        if d is None or d.kind == "imm":
            return None
        return (name, sz, [imm, d], "-r" if name == "cmpi" else "-m", None, None)

    if top in (1, 2, 3):                                # move / movea
        size = {1: "b", 3: "w", 2: "l"}[top]
        s = ea(size, ALL if size != "b" else DATA)
        if s is None:
            return None
        dm, dr = w >> 6 & 7, w >> 9 & 7
        if dm == 1:
            if size == "b":
                return None
            d = Op("an", dr)
            return ("movea", size, [s, d], "r-", None, None)
        d = _ea(rd, dm, dr, size, DATA_ALT)
        if d is None:
            return None
        return ("move", size, [s, d], "rw", None, None)

    if top == 4:
        return _decode4(w, rd, pc, reg, mode, ereg, sz, ea)

    if top == 5:
        if w >> 6 & 3 == 3:
            cc = w >> 8 & 15
            if mode == 1:
                disp = sx(rd.word(), 16)
                t = (rd.pc + 2 + disp) & 0xFFFFFFFF
                return ("db" + CONDS[cc], None, [Op("dn", ereg), Op("tgt", val=t)], "--",
                        "dbcc", t)
            d = ea("b", DATA_ALT)
            if d is None:
                return None
            return ("s" + CONDS[cc], None, [d], "w", None, None)
        if sz is None:
            return None
        d = ea(sz, ALT if sz != "b" else DATA_ALT)
        if d is None:
            return None
        n = reg or 8
        return ("subq" if w & 0x100 else "addq", sz, [Op("q", val=n), d], "-m", None, None)

    if top == 6:
        cc = w >> 8 & 15
        d8 = w & 0xFF
        if d8 == 0:
            t = (rd.pc + 2 + sx(rd.word(), 16)) & 0xFFFFFFFF
            s = "w"
        elif d8 == 0xFF:                                # 68020 long displacement
            t = (rd.pc + 2 + sx(rd.long(), 32)) & 0xFFFFFFFF
            s = "l"
            rd.v020 = True
        else:
            t = (rd.pc + 2 + sx(d8, 8)) & 0xFFFFFFFF
            s = "s"
        if cc == 0:
            return ("bra", s, [Op("tgt", val=t)], "-", "bra", t)
        if cc == 1:
            return ("bsr", s, [Op("tgt", val=t)], "-", "bsr", t)
        return ("b" + CONDS[cc], s, [Op("tgt", val=t)], "-", "bcc", t)

    if top == 7:
        if w & 0x100:
            return None
        return ("moveq", None, [Op("q", val=sx(w, 8)), Op("dn", reg)], "--", None, None)

    if top in (8, 0xC):
        and_ = top == 0xC
        opm = w >> 6 & 7
        if opm == 3 or opm == 7:
            if opm == 3:
                name = "mulu" if and_ else "divu"
            else:
                name = "muls" if and_ else "divs"
            s = ea("w", DATA)
            if s is None:
                return None
            return (name, "w", [s, Op("dn", reg)], "r-", None, None)
        if opm == 4 and w & 0x30 == 0 and mode < 2:       # sbcd/abcd
            name = "abcd" if and_ else "sbcd"
            if mode == 0:
                return (name, None, [Op("dn", ereg), Op("dn", reg)], "--", None, None)
            return (name, None, [Op("pre", ereg), Op("pre", reg)], "--", None, None)
        if and_ and opm in (5, 6) and w & 0x30 == 0 and mode < 2:   # exg
            if opm == 5 and mode == 0:
                return ("exg", None, [Op("dn", reg), Op("dn", ereg)], "--", None, None)
            if opm == 5 and mode == 1:
                return ("exg", None, [Op("an", reg), Op("an", ereg)], "--", None, None)
            if opm == 6 and mode == 1:
                return ("exg", None, [Op("dn", reg), Op("an", ereg)], "--", None, None)
            return None
        name = "and" if and_ else "or"
        if opm < 3:
            s = ea(sz, DATA)
            if s is None:
                return None
            return (name, sz, [s, Op("dn", reg)], "r-", None, None)
        sz2 = SIZES.get(opm - 4)
        d = ea(sz2, MEM_ALT)
        if d is None:
            return None
        return (name, sz2, [Op("dn", reg), d], "-m", None, None)

    if top in (9, 0xB, 0xD):
        opm = w >> 6 & 7
        base = {9: "sub", 0xB: "cmp", 0xD: "add"}[top]
        if opm in (3, 7):
            size = "w" if opm == 3 else "l"
            s = ea(size, ALL)
            if s is None:
                return None
            return (base + "a", size, [s, Op("an", reg)], "r-", None, None)
        if top == 0xB:
            if opm < 3:
                s = ea(sz, ALL if sz != "b" else DATA)
                if s is None:
                    return None
                return ("cmp", sz, [s, Op("dn", reg)], "r-", None, None)
            sz2 = SIZES[opm - 4]
            if mode == 1:
                return ("cmpm", sz2, [Op("post", ereg), Op("post", reg)], "rr", None, None)
            d = ea(sz2, DATA_ALT)
            if d is None:
                return None
            return ("eor", sz2, [Op("dn", reg), d], "-m", None, None)
        if opm < 3:
            s = ea(sz, ALL if sz != "b" else DATA)
            if s is None:
                return None
            return (base, sz, [s, Op("dn", reg)], "r-", None, None)
        sz2 = SIZES[opm - 4]
        if w & 0x30 == 0 and mode < 2:                    # addx / subx
            if mode == 0:
                return (base + "x", sz2, [Op("dn", ereg), Op("dn", reg)], "--", None, None)
            return (base + "x", sz2, [Op("pre", ereg), Op("pre", reg)], "mm", None, None)
        d = ea(sz2, MEM_ALT)
        if d is None:
            return None
        return (base, sz2, [Op("dn", reg), d], "-m", None, None)

    if top == 0xE:
        kinds = ["as", "ls", "rox", "ro"]
        if w >> 6 & 3 == 3:                               # memory shift, one bit
            if w & 0x800:
                return None
            d = ea("w", MEM_ALT)
            if d is None:
                return None
            name = kinds[w >> 9 & 3] + ("l" if w & 0x100 else "r")
            return (name, "w", [d], "m", None, None)
        if sz is None:
            return None
        name = kinds[w >> 3 & 3] + ("l" if w & 0x100 else "r")
        cnt = Op("dn", reg) if w & 0x20 else Op("q", val=reg or 8)
        return (name, sz, [cnt, Op("dn", ereg)], "--", None, None)
    return None                                           # line A, line F


def _decode4(w, rd, pc, reg, mode, ereg, sz, ea):
    # fixed encodings first
    fixed = {0x4AFC: ("illegal", None, [], "", None, None),
             0x4E70: ("reset", None, [], "", None, None), 0x4E71: ("nop", None, [], "", None, None),
             0x4E73: ("rte", None, [], "", "rte", None), 0x4E75: ("rts", None, [], "", "rts", None),
             0x4E76: ("trapv", None, [], "", None, None), 0x4E77: ("rtr", None, [], "", "rts", None)}
    if w in fixed:
        return fixed[w]
    if w == 0x4E72:
        return ("stop", None, [Op("imm", val=rd.word(), size="w")], "-", None, None)
    if w & 0xFFF0 == 0x4E40:
        return ("trap", None, [Op("q", val=w & 15)], "-", "trap", None)
    if w & 0xFFF8 == 0x4E50:
        return ("link", None, [Op("an", ereg), Op("imm", val=rd.word(), size="w")], "--", None, None)
    if w & 0xFFF8 == 0x4E58:
        return ("unlk", None, [Op("an", ereg)], "-", None, None)
    if w & 0xFFF0 == 0x4E60:
        if w & 8:
            return ("move", "l", [Op("usp"), Op("an", ereg)], "--", None, None)
        return ("move", "l", [Op("an", ereg), Op("usp")], "--", None, None)
    if w & 0xFFC0 == 0x4E80 or w & 0xFFC0 == 0x4EC0:
        name = "jsr" if w & 0x40 == 0 else "jmp"
        d = ea(None, CTRL)
        if d is None:
            return None
        t = d.val & 0xFFFFFFFF if d.kind in ("absw", "absl", "pcd", "pcx") else None
        return (name, None, [d], "-", name, t)
    if w & 0xFFF8 == 0x4840:
        return ("swap", None, [Op("dn", ereg)], "-", None, None)
    if w & 0xFFC0 == 0x4840:
        d = ea(None, CTRL)
        return None if d is None else ("pea", None, [d], "a", None, None)
    if w & 0xFFB8 == 0x4880:
        return ("ext", "l" if w & 0x40 else "w", [Op("dn", ereg)], "-", None, None)
    if w & 0xFFF8 == 0x49C0:                                  # 68020
        return ("extb", "l", [Op("dn", ereg)], "-", None, None)
    if w & 0xFFF8 == 0x4808:
        return ("link", "l", [Op("an", ereg), Op("imm", val=rd.long(), size="l")], "--", None, None)
    if w == 0x4E74:
        return ("rtd", None, [Op("imm", val=rd.word(), size="w")], "-", "rts", None)
    if w & 0xFB80 == 0x4880:                                  # movem
        mask = rd.word()
        if mask == 0:
            return None
        to_reg = bool(w & 0x400)
        size = "l" if w & 0x40 else "w"
        if to_reg:
            d = ea(size, CTRL | {"post"})
            if d is None:
                return None
            return ("movem", size, [d, Op("list", text=reglist(mask, False))], "r-", None, None)
        d = ea(size, (CTRL_ALT | {"pre"}))
        if d is None:
            return None
        return ("movem", size, [Op("list", text=reglist(mask, d.kind == "pre")), d], "-w", None, None)
    if w & 0xFFC0 == 0x40C0:
        d = ea("w", DATA_ALT)
        return None if d is None else ("move", "w", [Op("sr"), d], "-w", None, None)
    if w & 0xFFC0 == 0x44C0:
        d = ea("w", DATA)
        return None if d is None else ("move", "w", [d, Op("ccr")], "r-", None, None)
    if w & 0xFFC0 == 0x46C0:
        d = ea("w", DATA)
        return None if d is None else ("move", "w", [d, Op("sr")], "r-", None, None)
    if w & 0xFFC0 == 0x4800:
        d = ea("b", DATA_ALT)
        return None if d is None else ("nbcd", None, [d], "m", None, None)
    if w & 0xFFC0 == 0x4AC0:
        d = ea("b", DATA_ALT)
        return None if d is None else ("tas", None, [d], "m", None, None)
    if w & 0x1C0 == 0x1C0:                                    # lea
        d = ea(None, CTRL)
        return None if d is None else ("lea", None, [d, Op("an", w >> 9 & 7)], "a-", None, None)
    if w & 0x1C0 == 0x180:                                    # chk
        d = ea("w", DATA)
        return None if d is None else ("chk", "w", [d, Op("dn", w >> 9 & 7)], "r-", None, None)
    names = {0x4000: "negx", 0x4200: "clr", 0x4400: "neg", 0x4600: "not", 0x4A00: "tst"}
    base = w & 0xFF00
    if base in names and sz is not None:
        d = ea(sz, DATA_ALT)
        if d is None:
            return None
        if base == 0x4A00:
            return ("tst", sz, [d], "r", None, None)
        return (names[base], sz, [d], "w" if base == 0x4200 else "m", None, None)
    return None
