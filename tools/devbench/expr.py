#!/usr/bin/env python3
"""Watch / condition expressions for the DevBench debugger.  No eval: a small
recursive-descent parser over C-like syntax.

    ast = parse("d0 == 3 && byte(count) > 2")
    value(ast, Ctx(regs, read_mem, symbols))
    to_native(text, symbols) -> Hatari condition string, or None when it needs the host

Atoms: numbers (123, 0x7f, $7f), symbols, registers d0-d7 a0-a7 sp pc sr usp,
flags (fx fn fz fv fc), byte(e) word(e) long(e), unary * (long deref), ( ).
Operators, high to low: unary - ~ ! *   * / %   + -   << >>   < <= > >=   == !=   &   ^   |   &&   ||
Stdlib only.
"""
import re


class ExprError(ValueError):
    pass


TOKEN = re.compile(r"\s*(?:(0[xX][0-9A-Fa-f]+|\$[0-9A-Fa-f]+|\d+)|([A-Za-z_.][A-Za-z0-9_.$]*)|(<<|>>|<=|>=|==|!=|&&|\|\||[-+*/%&|^~!<>(),]))")
REGS = {"d%d" % i for i in range(8)} | {"a%d" % i for i in range(8)} | {"sp", "pc", "sr", "usp"}
FLAGS = {"fx": 4, "fn": 3, "fz": 2, "fv": 1, "fc": 0}
FUNCS = {"byte": 1, "word": 2, "long": 4}
BIN = [["||"], ["&&"], ["|"], ["^"], ["&"], ["==", "!="], ["<", "<=", ">", ">="], ["<<", ">>"], ["+", "-"], ["*", "/", "%"]]


def tokenize(s):
    out, pos = [], 0
    s = s.rstrip()
    while pos < len(s):
        m = TOKEN.match(s, pos)
        if not m or m.end() == pos:
            raise ExprError("unexpected %r at %d" % (s[pos:pos + 1].strip() or s[pos:], pos))
        pos = m.end()
        if m.group(1):
            t = m.group(1)
            out.append(("num", int(t[1:], 16) if t[0] == "$" else int(t, 0)))
        elif m.group(2):
            out.append(("id", m.group(2)))
        else:
            out.append(("op", m.group(3)))
    return out


class Parser:
    def __init__(self, toks):
        self.t, self.i = toks, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None)

    def take(self):
        tok = self.peek()
        self.i += 1
        return tok

    def expect(self, op):
        if self.take() != ("op", op):
            raise ExprError("expected %r" % op)

    def level(self, n):
        if n == len(BIN):
            return self.unary()
        left = self.level(n + 1)
        while self.peek()[0] == "op" and self.peek()[1] in BIN[n]:
            op = self.take()[1]
            left = ("bin", op, left, self.level(n + 1))
        return left

    def unary(self):
        k, v = self.peek()
        if k == "op" and v in ("-", "~", "!", "*", "+"):
            self.take()
            return ("un", v, self.unary())
        return self.atom()

    def atom(self):
        k, v = self.take()
        if k == "num":
            return ("num", v)
        if k == "op" and v == "(":
            e = self.level(0)
            self.expect(")")
            return e
        if k == "id":
            if v in FUNCS and self.peek() == ("op", "("):
                self.take()
                e = self.level(0)
                self.expect(")")
                return ("mem", FUNCS[v], e)
            return ("id", v)
        raise ExprError("unexpected end of expression" if k is None else "unexpected %r" % (v,))


def parse(text):
    if not text or not text.strip():
        raise ExprError("empty expression")
    p = Parser(tokenize(text))
    e = p.level(0)
    if p.i != len(p.t):
        raise ExprError("unexpected %r" % (p.peek()[1],))
    return e


class Ctx:
    """regs: dict name -> int (d0-d7 a0-a7 pc sr usp, sp optional); read(addr, size) -> int;
    symbols: dict name -> address."""

    def __init__(self, regs, read, symbols=None):
        self.regs, self.read, self.symbols = regs, read, symbols or {}


def value(ast, ctx):
    k = ast[0]
    if k == "num":
        return ast[1]
    if k == "id":
        n = ast[1]
        ln = n.lower()
        if ln in REGS:
            if ln == "sp":
                return ctx.regs.get("sp", ctx.regs.get("a7", 0))
            return ctx.regs[ln]
        if ln in FLAGS:
            return (ctx.regs["sr"] >> FLAGS[ln]) & 1
        if n in ctx.symbols:
            return ctx.symbols[n]
        raise ExprError("unknown symbol %r" % n)
    if k == "mem":
        return ctx.read(value(ast[2], ctx) & 0xFFFFFFFF, ast[1])
    if k == "un":
        v = value(ast[2], ctx)
        return {"-": -v, "+": v, "~": ~v, "!": int(not v), "*": None}[ast[1]] if ast[1] != "*" else \
            ctx.read(v & 0xFFFFFFFF, 4)
    op = ast[1]
    if op == "&&":
        return int(bool(value(ast[2], ctx)) and bool(value(ast[3], ctx)))
    if op == "||":
        return int(bool(value(ast[2], ctx)) or bool(value(ast[3], ctx)))
    a, b = value(ast[2], ctx), value(ast[3], ctx)
    if op in ("/", "%") and b == 0:
        raise ExprError("division by zero")
    return {"+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b,
            "/": lambda: int(a / b) if abs(a) < 2 ** 52 else a // b, "%": lambda: a - b * int(a / b),
            "<<": lambda: a << b if 0 <= b < 64 else 0, ">>": lambda: a >> b if 0 <= b < 64 else 0,
            "&": lambda: a & b, "|": lambda: a | b, "^": lambda: a ^ b,
            "==": lambda: int(a == b), "!=": lambda: int(a != b), "<": lambda: int(a < b),
            "<=": lambda: int(a <= b), ">": lambda: int(a > b), ">=": lambda: int(a >= b)}[op]()


def evaluate(text, ctx):
    return value(parse(text), ctx)


SZ = {1: "b", 2: "w", 4: "l"}


def _native_value(ast, symbols):
    k = ast[0]
    if k == "num":
        return "$%x" % (ast[1] & 0xFFFFFFFF)
    if k == "id":
        ln = ast[1].lower()
        if ln in REGS:
            return "a7" if ln == "sp" else ln
        if ast[1] in symbols:
            return "$%x" % symbols[ast[1]]
        return None
    if k == "mem" and ast[2][0] in ("num", "id"):
        a = _native_value(ast[2], symbols)
        if a and ast[2][0] == "num" or a and a.startswith("$"):
            return "(%s).%s" % (a, SZ[ast[1]])
    return None


def to_native(text, symbols=None):
    """Hatari conditional-breakpoint syntax for a simple condition (comparisons
    of registers, numbers, symbols and byte/word/long of a constant address,
    joined by &&), or None when only the host can evaluate it."""
    symbols = symbols or {}
    try:
        ast = parse(text)
    except ExprError:
        return None
    parts = []

    def conj(a):
        if a[0] == "bin" and a[1] == "&&":
            return conj(a[2]) and conj(a[3])
        if a[0] == "bin" and a[1] in ("==", "!=", "<", ">"):
            l, r = _native_value(a[2], symbols), _native_value(a[3], symbols)
            if l is None or r is None:
                return False
            parts.append("%s%s%s" % (l, {"==": "=", "!=": "!"}.get(a[1], a[1]), r))
            return True
        return False
    return " && ".join(parts) if conj(ast) else None


def native_changed(addr, size):
    """Hatari's 'value changed' condition for a watchpoint."""
    return "($%x).%s ! ($%x).%s" % (addr, SZ[size], addr, SZ[size])
