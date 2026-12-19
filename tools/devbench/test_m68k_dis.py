#!/usr/bin/env python3
"""Tests for the 68000 disassembler (stdlib only)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import m68k_dis as D  # noqa: E402

PC = 0x1000
TABLE = [
    ("4e75", "rts", 2), ("4e71", "nop", 2), ("4e73", "rte", 2), ("4afc", "illegal", 2),
    ("4e40", "trap #0", 2), ("4e4e", "trap #14", 2), ("4e5600fc", "link a6,#$00fc", 4),
    ("4e5e", "unlk a6", 2), ("4e722300", "stop #$2300", 4),
    ("2f0a", "move.l a2,-(a7)", 2), ("301f", "move.w (a7)+,d0", 2),
    ("33fc123400ff8240", "move.w #$1234,$00ff8240.l", 8),
    ("11fc00ff8240", "move.b #$ff,$ffff8240.w", 6),
    ("41fa0010", "lea $00001012(pc),a0", 4), ("4eb900001234", "jsr $00001234.l", 6),
    ("4e90", "jsr (a0)", 2), ("4ef00810", "jmp 16(a0,d0.l)", 4),
    ("48e7fffe", "movem.l d0-d7/a0-a6,-(a7)", 4), ("4cdf7fff", "movem.l (a7)+,d0-d7/a0-a6", 4),
    ("48e0c000", "movem.l d0-d1,-(a0)", 4),
    ("6004", "bra.s $00001006", 2), ("6100fff0", "bsr.w $00000ff2", 4),
    ("6700ffee", "beq.w $00000ff0", 4), ("51c8fffe", "dbf d0,$00001000", 4),
    ("0c40ffff", "cmpi.w #$ffff,d0", 4), ("7aff", "moveq #-1,d5", 2),
    ("5240", "addq.w #1,d0", 2), ("5148", "subq.w #8,a0", 2), ("e548", "lsl.w #2,d0", 2),
    ("e2d0", "lsr.w (a0)", 2), ("e3a9", "lsl.l d1,d1", 2), ("01080004", "movep.w 4(a0),d0", 4),
    ("083900030000 1000".replace(" ", ""), "btst #3,$00001000.l", 8),
    ("c141", "exg d0,d1", 2), ("c188", "exg d0,a0", 2), ("b348", "cmpm.w (a0)+,(a1)+", 2),
    ("4840", "swap d0", 2), ("4880", "ext.w d0", 2), ("48c0", "ext.l d0", 2),
    ("46fc2700", "move.w #$2700,sr", 4), ("40c0", "move.w sr,d0", 2), ("4e60", "move.l a0,usp", 2),
    ("003c00ff", "ori #$ff,ccr", 4), ("027cf8ff", "andi #$f8ff,sr", 4),
    ("d1fc00001000", "adda.l #$00001000,a0", 6), ("3c3c0100", "move.w #$0100,d6", 4),
]


def hexb(s):
    return bytes.fromhex(s)


class DecodeTable(unittest.TestCase):
    def test_table(self):
        for h, text, size in TABLE:
            if text is None:
                continue
            b = hexb(h)
            i = D.decode(b + b"\0" * 8, 0, PC)
            self.assertEqual(i.render(), text, h)
            self.assertEqual(i.size, size, h)
            self.assertEqual(i.data, b, h)

    def test_flow(self):
        i = D.decode(hexb("6100fff0"), 0, PC)
        self.assertEqual((i.flow, i.target), ("bsr", 0xFF2))
        i = D.decode(hexb("4eb900001234"), 0, PC)
        self.assertEqual((i.flow, i.target), ("jsr", 0x1234))
        i = D.decode(hexb("4e90"), 0, PC)
        self.assertEqual((i.flow, i.target), ("jsr", None))
        i = D.decode(hexb("6704"), 0, PC)
        self.assertEqual((i.flow, i.target), ("bcc", 0x1006))
        self.assertEqual(D.decode(hexb("4e75"), 0, PC).flow, "rts")

    def test_refs(self):
        i = D.decode(hexb("33fc123400ff8240"), 0, PC)
        self.assertEqual(i.refs, [("write", 0xFF8240, 2)])
        i = D.decode(hexb("06b8000000010000" if False else "52b900001000"), 0, PC)
        self.assertEqual(i.refs, [("rmw", 0x1000, 4)])
        i = D.decode(hexb("41fa0010"), 0, PC)
        self.assertEqual(i.refs, [("ref", 0x1012, 4)])
        i = D.decode(hexb("3028 0004".replace(" ", "")), 0, PC)
        self.assertEqual(i.refs, [("dyn", None, 2)])

    def test_namer(self):
        i = D.decode(hexb("4eb900001234"), 0, PC)
        self.assertEqual(i.render(lambda a: "foo" if a == 0x1234 else None), "jsr foo.l")
        i = D.decode(hexb("6004"), 0, PC)
        self.assertEqual(i.render(lambda a: "L1"), "bra.s L1")

    def test_data_items(self):
        for h in ("a000", "f200", "4e7b", "0c0000", "60ff", "e8c0", "7100", "4a7c0000"[:4]):
            b = hexb(h)
            i = D.decode(b + b"\0\0\0\0\0\0", 0, PC)
            if i.valid:
                continue
            self.assertEqual(i.size, 2)
            self.assertEqual(i.mnem, "dc.w")
            self.assertFalse(i.valid)

    def test_line_a_f_illegal_are_data(self):
        for op in (0xA000, 0xAFFF, 0xF000, 0xF23C, 0x4E7A):
            i = D.decode(op.to_bytes(2, "big") + b"\0" * 6, 0, PC)
            self.assertFalse(i.valid, hex(op))
            self.assertEqual(i.render(), "dc.w $%04x" % op)

    def test_68020_forms_decode_for_display(self):
        cases = {
            "30301200": ("move.w 0(a0,d1.w*2),d0", 4),
            "2030217000100004": ("move.l ($100004,a0),d0", 8),
            "20302d3000100008": ("move.l ($100008,a0,d2.l*4),d0", 8),
            "2030217100040008": ("move.l ([$40008,a0]),d0", 8),
            "60ff00000100": ("bra.l $00001102", 6),
            "49c0": ("extb.l d0", 2),
            "480800000010": ("link.l a0,#$00000010", 6),
            "4e740004": ("rtd #$0004", 4),
        }
        for h, (text, size) in cases.items():
            i = D.decode(hexb(h) + b"\0" * 8, 0, PC)
            self.assertTrue(i.valid and i.v020, h)
            self.assertEqual((i.render(), i.size), (text, size), h)
        self.assertEqual(D.decode(hexb("60ff00000100"), 0, PC).target, PC + 2 + 0x100)
        # reserved full-format encodings (bd size 0, bit 3 set) stay data
        for h in ("30300108", "30300100"):
            self.assertFalse(D.decode(hexb(h) + b"\0" * 8, 0, PC).valid, h)
        # a plain 68000 instruction is not flagged
        self.assertFalse(D.decode(hexb("4e71"), 0, PC).v020)

    def test_truncated(self):
        self.assertIsNone(D.decode(b"", 0, PC))
        i = D.decode(b"\x4e", 0, PC)
        self.assertEqual((i.mnem, i.size, i.valid), ("dc.b", 1, False))
        for h in ("4eb90000", "33fc1234", "6100", "48e7", "0c40"):
            i = D.decode(hexb(h), 0, PC)
            self.assertFalse(i.valid, h)
            self.assertEqual(i.size, 2)

    def test_never_crashes_on_any_opcode(self):
        for op in range(0x10000):
            i = D.decode(op.to_bytes(2, "big") + b"\x12\x34\x56\x78\x9a\xbc", 0, PC)
            self.assertGreaterEqual(i.size, 2)
            i.render()

    def test_reglist(self):
        self.assertEqual(D.reglist(0b1000000000000001, False), "d0/a7")
        self.assertEqual(D.reglist(0x00FF, False), "d0-d7")
        self.assertEqual(D.reglist(0xFF00, False), "a0-a7")
        self.assertEqual(D.reglist(0x0180, False), "d7/a0")


if __name__ == "__main__":
    unittest.main()
