#!/usr/bin/env python3
"""A small two-pass 68000 assembler for exactly the syntax ``m68k_dis`` prints.

    assemble(text, org=0) -> (bytes, labels)
    encode_insn(text, addr, labels=None) -> bytes     (one instruction)

Directives: ``org``, ``label:``, ``name = expr``, ``dc.b/dc.w/dc.l``.  Operand
forms and sizes are explicit (``bra.s``/``bra.w``, ``$1234.w``/``$00001234.l``),
so instruction sizes never depend on label values and two passes are enough.
Expressions: numbers ($hex, 0xhex, decimal), labels, +, -.  Raises
``AsmError`` on anything it does not understand.  Stdlib only.
"""
import re
import threading

from m68k_dis import CONDS, SIZE_BYTES, sx


class AsmError(ValueError):
    pass


_tl = threading.local()


def _range(ok, msg):
    """Range errors are ignored in the sizing pass: sizes never depend on values."""
    if not ok and not getattr(_tl, "lenient", False):
        raise AsmError(msg)


class _Zero(dict):
    """Pass-1 symbols: unknown names are 0."""

    def __contains__(self, k):
        return True

    def __getitem__(self, k):
        return dict.get(self, k, 0)


SZ = {"b": 0, "w": 1, "l": 2}
IDENT = r"[A-Za-z_.][A-Za-z0-9_.$]*"


def split_ops(s):
    out, depth, cur = [], 0, ""
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def expr(s, labels, pc=None):
    """Evaluate number/label +- ... ; unknown labels give 0 when labels is None (pass 1)."""
    s = s.strip().replace(" ", "")
    if not s:
        raise AsmError("empty expression")
    total, sign = 0, 1
    for m in re.finditer(r"([+-]?)(\$[0-9A-Fa-f]+|0[xX][0-9A-Fa-f]+|\d+|%[01]+|\*|" + IDENT + ")", s):
        if m.group(1) == "-":
            sign = -1
        elif m.group(1) == "+":
            sign = 1
        t = m.group(2)
        if t[0] == "$":
            v = int(t[1:], 16)
        elif t[:2].lower() == "0x":
            v = int(t, 16)
        elif t[0] == "%":
            v = int(t[1:], 2)
        elif t[0].isdigit():
            v = int(t)
        elif t == "*":
            v = pc or 0
        else:
            if labels is None:
                v = 0
            elif t in labels:
                v = labels[t]
            else:
                raise AsmError("undefined symbol " + t)
        total += sign * v
        sign = 1
    if re.sub(r"([+-]?)(\$[0-9A-Fa-f]+|0[xX][0-9A-Fa-f]+|\d+|%[01]+|\*|" + IDENT + ")", "", s):
        raise AsmError("bad expression: " + s)
    return total


def parse_reglist(s):
    mask = 0
    for part in s.split("/"):
        m = re.fullmatch(r"([da])([0-7])(?:-([da])([0-7]))?", part)
        if not m:
            raise AsmError("bad register list " + s)
        a = int(m.group(2)) + (8 if m.group(1) == "a" else 0)
        b = a if not m.group(3) else int(m.group(4)) + (8 if m.group(3) == "a" else 0)
        if b < a:
            raise AsmError("bad register range")
        for i in range(a, b + 1):
            mask |= 1 << i
    return mask


class EA:
    def __init__(self, kind, reg=0, val=0, idx=0, size=None):
        self.kind, self.reg, self.val, self.idx, self.size = kind, reg, val, idx, size


def idx_word(t, disp):
    m = re.fullmatch(r"([da])([0-7])\.([wl])", t)
    if not m:
        raise AsmError("index register needs .w or .l: " + t)
    _range(-128 <= disp <= 127, "index displacement out of range")
    return (0x8000 if m.group(1) == "a" else 0) | int(m.group(2)) << 12 | (0x800 if m.group(3) == "l" else 0) | (disp & 0xFF)


def parse_ea(s, labels):
    s = s.strip()
    low = s.lower()
    m = re.fullmatch(r"([da])([0-7])", low)
    if m:
        return EA("dn" if m.group(1) == "d" else "an", int(m.group(2)))
    if low in ("sr", "ccr", "usp"):
        return EA(low)
    if s.startswith("#"):
        return EA("imm", val=expr(s[1:], labels))
    m = re.fullmatch(r"\(a([0-7])\)", low)
    if m:
        return EA("ind", int(m.group(1)))
    m = re.fullmatch(r"\(a([0-7])\)\+", low)
    if m:
        return EA("post", int(m.group(1)))
    m = re.fullmatch(r"-\(a([0-7])\)", low)
    if m:
        return EA("pre", int(m.group(1)))
    m = re.fullmatch(r"(.+)\((pc)\)", s, re.I)
    if m:
        return EA("pcd", val=expr(m.group(1), labels))
    m = re.fullmatch(r"(.+)\(pc,\s*([da][0-7]\.[wl])\)", s, re.I)
    if m:
        return EA("pcx", val=expr(m.group(1), labels), idx=m.group(2).lower())
    m = re.fullmatch(r"(.+)\(a([0-7]),\s*([da][0-7]\.[wl])\)", s, re.I)
    if m:
        return EA("idx", int(m.group(2)), expr(m.group(1), labels), m.group(3).lower())
    m = re.fullmatch(r"(.+)\(a([0-7])\)", s, re.I)
    if m:
        return EA("disp", int(m.group(2)), expr(m.group(1), labels))
    m = re.fullmatch(r"(.+)\.([wl])", s, re.I)
    if m:
        v = expr(m.group(1), labels)
        return EA("absw" if m.group(2).lower() == "w" else "absl", val=v)
    if re.fullmatch(r"[dDaA0-7/\-]+", s) and ("/" in s or "-" in s):
        return EA("list", val=parse_reglist(low))
    raise AsmError("cannot parse operand: " + s)


def ea_bits(e, pc_ext, size=None):
    """(mode<<3|reg, [extension words]) for an EA; pc_ext is the address of
    its first extension word (for pc-relative forms)."""
    k = e.kind
    if k == "dn":
        return e.reg, []
    if k == "an":
        return 8 | e.reg, []
    if k == "ind":
        return 0x10 | e.reg, []
    if k == "post":
        return 0x18 | e.reg, []
    if k == "pre":
        return 0x20 | e.reg, []
    if k == "disp":
        _range(-32768 <= e.val <= 32767, "displacement out of range")
        return 0x28 | e.reg, [e.val & 0xFFFF]
    if k == "idx":
        return 0x30 | e.reg, [idx_word(e.idx, e.val)]
    if k == "absw":
        v = e.val & 0xFFFFFFFF
        _range((v & 0xFFFFFF) == (sx(v, 16) & 0xFFFFFF) or -32768 <= e.val <= 32767,
               "absolute short out of range")
        return 0x38, [v & 0xFFFF]
    if k == "absl":
        v = e.val & 0xFFFFFFFF
        return 0x39, [v >> 16, v & 0xFFFF]
    if k == "pcd":
        d = sx(e.val - pc_ext, 32)
        _range(-32768 <= d <= 32767, "pc displacement out of range")
        return 0x3A, [d & 0xFFFF]
    if k == "pcx":
        return 0x3B, [idx_word(e.idx, sx(e.val - pc_ext, 32))]
    if k == "imm":
        n = SIZE_BYTES[size]
        v = e.val
        _range(-(1 << (8 * n - 1)) <= v < (1 << (8 * n)), "immediate out of range")
        v &= (1 << (8 * n)) - 1
        return 0x3C, [v] if n < 4 else [v >> 16, v & 0xFFFF]
    raise AsmError("not an effective address: " + k)


BCC = {"b" + c: i for i, c in enumerate(CONDS) if i > 1}
BCC["bra"], BCC["bsr"] = 0, 1
DBCC = {"db" + c: i for i, c in enumerate(CONDS)}
SCC = {"s" + c: i for i, c in enumerate(CONDS)}
BCC["bhs"], BCC["blo"], DBCC["dbra"], DBCC["dbt"] = 4, 5, 1, 0
IMM_OPS = {"ori": 0x0000, "andi": 0x0200, "subi": 0x0400, "addi": 0x0600, "eori": 0x0A00, "cmpi": 0x0C00}
UNARY = {"negx": 0x4000, "clr": 0x4200, "neg": 0x4400, "not": 0x4600, "tst": 0x4A00}
SHIFT = {"as": 0, "ls": 1, "rox": 2, "ro": 3}
FIXED = {"illegal": 0x4AFC, "reset": 0x4E70, "nop": 0x4E71, "rte": 0x4E73, "rts": 0x4E75,
         "trapv": 0x4E76, "rtr": 0x4E77}


def encode_insn(text, addr, labels=None):
    text = text.strip()
    m = re.fullmatch(r"([A-Za-z0-9]+)(?:\.([a-z]))?(?:\s+(.*))?", text)
    if not m:
        raise AsmError("cannot parse: " + text)
    mn, sz, rest = m.group(1).lower(), m.group(2), m.group(3) or ""
    raw = split_ops(rest)
    out = _encode(mn, sz, raw, addr, labels)
    return b"".join(w.to_bytes(2, "big") for w in out)


def _pack(opw, e, size, addr, nbefore=0):
    """Opcode word with EA bits ORed in, plus extension words."""
    bits, ext = ea_bits(e, addr + 2 + 2 * nbefore, size)
    return opw | bits, ext


def _encode(mn, sz, raw, addr, labels):
    P = lambda s: parse_ea(s, labels)
    n = len(raw)
    if mn in FIXED and n == 0 and sz is None:
        return [FIXED[mn]]
    if mn in ("dc",):
        raise AsmError("dc is handled by the assembler loop")
    if mn == "stop" and n == 1:
        e = P(raw[0])
        return [0x4E72] + ea_bits(e, addr, "w")[1]
    if mn == "trap" and n == 1:
        v = expr(raw[0].lstrip("#"), labels)
        if not 0 <= v <= 15:
            raise AsmError("trap vector")
        return [0x4E40 | v]
    if mn == "link" and n == 2:
        a, i = P(raw[0]), P(raw[1])
        return [0x4E50 | a.reg] + ea_bits(i, addr, "w")[1]
    if mn == "unlk":
        return [0x4E58 | P(raw[0]).reg]
    if mn == "swap":
        return [0x4840 | P(raw[0]).reg]
    if mn == "ext":
        return [0x4880 | (0x40 if sz == "l" else 0) | P(raw[0]).reg]
    if mn in ("jsr", "jmp", "pea") and n == 1:
        w, ext = _pack({"jsr": 0x4E80, "jmp": 0x4EC0, "pea": 0x4840}[mn], P(raw[0]), None, addr)
        return [w] + ext
    if mn == "lea" and n == 2:
        d = P(raw[1])
        w, ext = _pack(0x41C0 | d.reg << 9, P(raw[0]), None, addr)
        return [w] + ext
    if mn == "chk" and n == 2:
        w, ext = _pack(0x4180 | P(raw[1]).reg << 9, P(raw[0]), "w", addr)
        return [w] + ext
    if mn in ("nbcd", "tas") and n == 1:
        w, ext = _pack(0x4800 if mn == "nbcd" else 0x4AC0, P(raw[0]), "b", addr)
        return [w] + ext
    if mn in UNARY and n == 1 and sz in SZ:
        w, ext = _pack(UNARY[mn] | SZ[sz] << 6, P(raw[0]), sz, addr)
        return [w] + ext
    if mn == "moveq" and n == 2:
        v = expr(raw[0].lstrip("#"), labels)
        if not -128 <= v <= 255:
            raise AsmError("moveq range")
        return [0x7000 | P(raw[1]).reg << 9 | (v & 0xFF)]
    if mn in BCC and n == 1 and sz in ("s", "w"):
        t = expr(raw[0], labels)
        d = sx(t - (addr + 2), 32)
        cc = BCC[mn]
        if sz == "s":
            _range(d not in (0, -1) and -128 <= d <= 127, "short branch out of range")
            return [0x6000 | cc << 8 | (d & 0xFF)]
        _range(-32768 <= d <= 32767, "branch out of range")
        return [0x6000 | cc << 8, d & 0xFFFF]
    if mn in DBCC and n == 2:
        t = expr(raw[1], labels)
        d = sx(t - (addr + 2), 32)
        _range(-32768 <= d <= 32767, "dbcc out of range")
        return [0x50C8 | DBCC[mn] << 8 | P(raw[0]).reg, d & 0xFFFF]
    if mn in SCC and n == 1:
        w, ext = _pack(0x50C0 | SCC[mn] << 8, P(raw[0]), "b", addr)
        return [w] + ext
    if mn in ("addq", "subq") and n == 2 and sz in SZ:
        q = expr(raw[0].lstrip("#"), labels)
        if not 1 <= q <= 8:
            raise AsmError("quick range")
        w, ext = _pack(0x5000 | (q & 7) << 9 | (0x100 if mn == "subq" else 0) | SZ[sz] << 6, P(raw[1]), sz, addr)
        return [w] + ext
    if mn in IMM_OPS and n == 2:
        d = P(raw[1])
        i = P(raw[0])
        if d.kind in ("sr", "ccr") and mn in ("ori", "andi", "eori"):
            op = IMM_OPS[mn] | (0x3C if d.kind == "ccr" else 0x7C)
            return [op] + ea_bits(i, addr, "b" if d.kind == "ccr" else "w")[1] if d.kind == "sr" else \
                [op, expr(raw[0].lstrip("#"), labels) & 0xFF]
        if sz not in SZ:
            raise AsmError("size needed")
        iw = ea_bits(i, addr, sz)[1] if sz != "b" else [i.val & 0xFF]
        if sz == "b" and not -128 <= i.val <= 255:
            raise AsmError("immediate out of range")
        w, ext = _pack(IMM_OPS[mn] | SZ[sz] << 6, d, sz, addr, len(iw))
        return [w] + iw + ext
    if mn in ("btst", "bchg", "bclr", "bset") and n == 2:
        k = ["btst", "bchg", "bclr", "bset"].index(mn)
        s, d = P(raw[0]), P(raw[1])
        if s.kind == "dn":
            w, ext = _pack(0x0100 | s.reg << 9 | k << 6, d, "b", addr)
            return [w] + ext
        w, ext = _pack(0x0800 | k << 6, d, "b", addr, 1)
        _range(0 <= s.val <= 255, "bit number")
        return [w, s.val] + ext
    if mn == "movep" and n == 2 and sz in ("w", "l"):
        s, d = P(raw[0]), P(raw[1])
        if s.kind == "dn":
            return [0x0188 | s.reg << 9 | (0x40 if sz == "l" else 0) | d.reg, d.val & 0xFFFF]
        return [0x0108 | d.reg << 9 | (0x40 if sz == "l" else 0) | s.reg, s.val & 0xFFFF]
    if mn == "movem" and n == 2 and sz in ("w", "l"):
        a, b = P(raw[0]), P(raw[1])
        szb = 0x40 if sz == "l" else 0
        if b.kind == "list":
            mask = b.val
            w, ext = _pack(0x4C80 | szb, a, sz, addr, 1)
            return [w, mask] + ext
        mask = a.val if a.kind == "list" else 1 << (a.reg + (8 if a.kind == "an" else 0))
        if b.kind == "pre":
            mask = int("{:016b}".format(mask)[::-1], 2)
        w, ext = _pack(0x4880 | szb, b, sz, addr, 1)
        return [w, mask] + ext
    if mn == "exg" and n == 2:
        a, b = P(raw[0]), P(raw[1])
        if a.kind == b.kind == "dn":
            return [0xC140 | a.reg << 9 | b.reg]
        if a.kind == b.kind == "an":
            return [0xC148 | a.reg << 9 | b.reg]
        if a.kind == "dn" and b.kind == "an":
            return [0xC188 | a.reg << 9 | b.reg]
        raise AsmError("exg operands")
    if mn == "move" and n == 2:
        s, d = P(raw[0]), P(raw[1])
        if s.kind == "sr" and sz == "w":
            w, ext = _pack(0x40C0, d, "w", addr)
            return [w] + ext
        if d.kind == "ccr" and sz == "w":
            w, ext = _pack(0x44C0, s, "w", addr)
            return [w] + ext
        if d.kind == "sr" and sz == "w":
            w, ext = _pack(0x46C0, s, "w", addr)
            return [w] + ext
        if sz == "l" and s.kind == "usp":
            return [0x4E68 | d.reg]
        if sz == "l" and d.kind == "usp":
            return [0x4E60 | s.reg]
        if sz not in SZ:
            raise AsmError("size needed")
        sb, se = ea_bits(s, addr + 2, sz)
        db, de = ea_bits(d, addr + 2 + 2 * len(se), sz)
        top = {"b": 1, "w": 3, "l": 2}[sz]
        dst = (db & 7) << 9 | (db >> 3) << 6
        return [top << 12 | dst | sb] + se + de
    if mn == "movea" and n == 2 and sz in ("w", "l"):
        w, ext = _pack({"w": 0x3040, "l": 0x2040}[sz] | P(raw[1]).reg << 9, P(raw[0]), sz, addr)
        return [w] + ext
    # two-operand ALU forms
    alu = {"or": 0x8000, "and": 0xC000, "sub": 0x9000, "add": 0xD000, "cmp": 0xB000, "eor": 0xB000}
    if mn in alu and n == 2 and sz in SZ:
        s, d = P(raw[0]), P(raw[1])
        if mn == "eor":
            w, ext = _pack(0xB100 | s.reg << 9 | SZ[sz] << 6, d, sz, addr)
            return [w] + ext
        if d.kind == "dn" and not (mn in ("or", "and", "sub", "add") and s.kind == "dn" and False):
            w, ext = _pack(alu[mn] | d.reg << 9 | SZ[sz] << 6, s, sz, addr)
            return [w] + ext
        if s.kind == "dn" and mn != "cmp":
            w, ext = _pack(alu[mn] | s.reg << 9 | 0x100 | SZ[sz] << 6, d, sz, addr)
            return [w] + ext
        raise AsmError("operands for " + mn)
    if mn in ("adda", "suba", "cmpa") and n == 2 and sz in ("w", "l"):
        base = {"adda": 0xD0C0, "suba": 0x90C0, "cmpa": 0xB0C0}[mn] | (0x100 if sz == "l" else 0)
        w, ext = _pack(base | P(raw[1]).reg << 9, P(raw[0]), sz, addr)
        return [w] + ext
    if mn in ("mulu", "muls", "divu", "divs") and n == 2:
        base = {"mulu": 0xC0C0, "muls": 0xC1C0, "divu": 0x80C0, "divs": 0x81C0}[mn]
        w, ext = _pack(base | P(raw[1]).reg << 9, P(raw[0]), "w", addr)
        return [w] + ext
    if mn in ("abcd", "sbcd", "addx", "subx") and n == 2:
        a, b = P(raw[0]), P(raw[1])
        base = {"abcd": 0xC100, "sbcd": 0x8100, "addx": 0xD100, "subx": 0x9100}[mn]
        if mn in ("addx", "subx"):
            base |= SZ[sz] << 6
        rm = 8 if a.kind == "pre" else 0
        return [base | b.reg << 9 | rm | a.reg]
    if mn == "cmpm" and n == 2 and sz in SZ:
        a, b = P(raw[0]), P(raw[1])
        return [0xB108 | b.reg << 9 | SZ[sz] << 6 | a.reg]
    for pre, kind in (("as", 0), ("ls", 1), ("rox", 2), ("ro", 3)):
        if mn in (pre + "l", pre + "r"):
            left = 0x100 if mn.endswith("l") else 0
            if n == 1 and sz == "w":
                w, ext = _pack(0xE0C0 | kind << 9 | left, P(raw[0]), "w", addr)
                return [w] + ext
            if n == 2 and sz in SZ:
                c, d = P(raw[0]), P(raw[1])
                if c.kind == "dn":
                    return [0xE020 | c.reg << 9 | left | SZ[sz] << 6 | kind << 3 | d.reg]
                if not 1 <= c.val <= 8:
                    raise AsmError("shift count")
                return [0xE000 | (c.val & 7) << 9 | left | SZ[sz] << 6 | kind << 3 | d.reg]
    raise AsmError("cannot assemble: %s%s %s" % (mn, "." + sz if sz else "", ", ".join(raw)))


def _fix_ccr(words):
    return words


def assemble(text, org=0, labels=None, listing=None):
    """Assemble a listing; returns (bytes, labels).  ``listing``, if a list, receives
    (line number, address) for every line that emitted bytes."""
    lines = []
    for ln, raw in enumerate(text.splitlines(), 1):
        line = raw.split(";")[0].rstrip()
        if line.strip():
            lines.append((ln, line))
    syms = dict(labels or {})
    for final in (False, True):
        _tl.lenient = not final
        pc, out = org, bytearray()
        for ln, line in lines:
            try:
                s = line.strip()
                m = re.match(r"(" + IDENT + r"):\s*(.*)$", s)
                if m and not re.match(r"[dDaA][0-7]$", m.group(1)):
                    if not final:
                        syms[m.group(1)] = pc
                    s = m.group(2).strip()
                    if not s:
                        continue
                m = re.fullmatch(r"(" + IDENT + r")\s*=\s*(.+)", s)
                if m:
                    syms[m.group(1)] = expr(m.group(2), syms if final else _Zero(syms))
                    continue
                m = re.fullmatch(r"org\s+(.+)", s, re.I)
                if m:
                    pc = expr(m.group(1), syms if final else _Zero(syms))
                    continue
                m = re.fullmatch(r"dc\.([bwl])\s+(.+)", s, re.I)
                if m:
                    n = SIZE_BYTES[m.group(1).lower()]
                    for item in split_ops(m.group(2)):
                        v = expr(item, syms if final else _Zero(syms))
                        out += (v & ((1 << 8 * n) - 1)).to_bytes(n, "big")
                        pc += n
                    continue
                b = encode_insn(s, pc, syms if final else _Zero(syms))
                if final and listing is not None:
                    listing.append((ln, pc))
                out += b
                pc += len(b)
            except AsmError as e:
                raise AsmError("line %d: %s" % (ln, e))
    _tl.lenient = False
    return bytes(out), syms
