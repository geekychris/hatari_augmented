#!/usr/bin/env python3
"""Tests for the watch-expression parser (stdlib only)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import expr  # noqa: E402

MEM = {0x1000: 0x12, 0x1001: 0x34, 0x1002: 0x56, 0x1003: 0x78}


def rd(addr, size):
    return int.from_bytes(bytes(MEM.get(addr + i, 0) for i in range(size)), "big")


REGS = {"d0": 3, "d1": 0xFFFFFFFF, "a7": 0x2000, "a6": 0x1ff0, "pc": 0x10000, "sr": 0x2704, "usp": 0}
for i in range(8):
    REGS.setdefault("d%d" % i, 0)
    REGS.setdefault("a%d" % i, 0)
CTX = expr.Ctx(REGS, rd, {"count": 0x1000, "tbl": 0x1002})


def ev(s):
    return expr.evaluate(s, CTX)


class Eval(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual((ev("10"), ev("0x10"), ev("$10"), ev("$FF")), (10, 16, 16, 255))

    def test_registers_flags_symbols(self):
        self.assertEqual(ev("d0 + 1"), 4)
        self.assertEqual(ev("sp"), 0x2000)
        self.assertEqual((ev("fz"), ev("fn"), ev("fc")), (1, 0, 0))
        self.assertEqual(ev("count"), 0x1000)

    def test_memory(self):
        self.assertEqual(ev("byte(count)"), 0x12)
        self.assertEqual(ev("word(count)"), 0x1234)
        self.assertEqual(ev("long(count)"), 0x12345678)
        self.assertEqual(ev("*count"), 0x12345678)
        self.assertEqual(ev("word(tbl)"), 0x5678)
        self.assertEqual(ev("byte(count + 1)"), 0x34)

    def test_precedence(self):
        self.assertEqual(ev("1 + 2 * 3"), 7)
        self.assertEqual(ev("(1 + 2) * 3"), 9)
        self.assertEqual(ev("1 << 2 + 1"), 8)
        self.assertEqual(ev("1 | 2 & 3"), 3)
        self.assertEqual(ev("1 == 1 && 2 < 3 || 0"), 1)
        self.assertEqual(ev("-3 + 5"), 2)
        self.assertEqual(ev("!0 + ~0"), 0)
        self.assertEqual(ev("7 % 4 / 2"), 1)
        self.assertEqual(ev("2 < 3 == 1"), 1)

    def test_errors(self):
        for bad in ("", "1 +", "(1", "1 2", "foo", "1 / 0", "5 % 0", "@", "byte(1", "d9 + 1", "1 ) 2"):
            with self.assertRaises(expr.ExprError, msg=bad):
                ev(bad)

    def test_no_python_evaluation(self):
        for bad in ("__import__('os')", "().__class__", "1 if 1 else 2", "[1]", "lambda: 1", "a.b", "d0; 1"):
            with self.assertRaises(expr.ExprError, msg=bad):
                ev(bad)


class Native(unittest.TestCase):
    def test_simple_conditions(self):
        self.assertEqual(expr.to_native("d0 == 3"), "d0=$3")
        self.assertEqual(expr.to_native("d0 != 3 && pc > 0x1000"), "d0!$3 && pc>$1000")
        self.assertEqual(expr.to_native("word(0xff8240) == 0x777"), "($ff8240).w=$777")
        self.assertEqual(expr.to_native("sp < count", {"count": 0x1000}), "a7<$1000")

    def test_host_only(self):
        for host in ("d0 <= 3", "d0 + 1 == 4", "d0 == 1 || d1 == 2", "byte(a0) == 1", "fz", "word(unknown) == 1", "((", "d0 & 1"):
            self.assertIsNone(expr.to_native(host), host)

    def test_changed(self):
        self.assertEqual(expr.native_changed(0xFF8240, 2), "($ff8240).w ! ($ff8240).w")


if __name__ == "__main__":
    unittest.main()
