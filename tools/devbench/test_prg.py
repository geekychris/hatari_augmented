#!/usr/bin/env python3
"""Tests for the PRG parser on hand-built programs (stdlib only)."""
import os
import struct
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import prg  # noqa: E402


def sym(name, typ, val):
    raw = name.encode()
    if len(raw) <= 8:
        return struct.pack(">8sHL", raw, typ, val)
    return struct.pack(">8sHL", raw[:8], typ | prg.T_LONGNAME, val) + raw[8:22].ljust(14, b"\0")


def build(text=b"\x4e\x75", data=b"", bss=0, syms=(), relocs=(), absflag=0):
    st = b"".join(syms)
    reloc = b""
    if relocs:
        reloc = struct.pack(">L", relocs[0])
        for a, b in zip(relocs, relocs[1:]):
            d = b - a
            while d > 254:
                reloc += b"\x01"
                d -= 254
            reloc += bytes([d])
        reloc += b"\0"
    else:
        reloc = struct.pack(">L", 0)
    hdr = struct.pack(">HLLLLLLH", 0x601A, len(text), len(data), bss, len(st), 0, 0, absflag)
    return hdr + text + data + st + reloc


class PrgTest(unittest.TestCase):
    def test_header_and_segments(self):
        p = prg.parse(build(b"\x4e\x71\x4e\x75", b"abcd", 16))
        self.assertEqual((p.text, p.data, p.bss_size), (b"\x4e\x71\x4e\x75", b"abcd", 16))
        self.assertEqual(p.image, b"\x4e\x71\x4e\x75abcd")

    def test_symbols_short_and_long(self):
        long_name = "a_rather_long_symbol"
        p = prg.parse(build(b"\0" * 8, b"\0" * 4, 4, [
            sym("_main", prg.T_DEFINED | prg.T_GLOBAL | prg.T_TEXT, 2),
            sym(long_name, prg.T_DEFINED | prg.T_DATA, 4),
            sym("buf", prg.T_DEFINED | prg.T_BSS, 0)]))
        self.assertEqual([s.name for s in p.symbols], ["_main", long_name, "buf"])
        self.assertEqual([s.segment for s in p.symbols], ["text", "data", "bss"])
        base = 0x20000
        self.assertEqual([p.symbol_address(s, base) for s in p.symbols],
                         [base + 2, base + 8 + 4, base + 12 + 0])

    def test_relocs(self):
        text = b"\0" * 1200
        offs = [4, 100, 700, 1100]
        p = prg.parse(build(text, b"", 0, [], offs))
        self.assertEqual(p.relocs, offs)
        self.assertTrue(p.is_relocated_long(100))
        self.assertFalse(p.is_relocated_long(101))

    def test_no_relocs(self):
        self.assertEqual(prg.parse(build()).relocs, [])

    def test_errors(self):
        good = build(b"\0" * 16, b"", 0, [sym("x", prg.T_TEXT, 0)], [4])
        bad = [b"", b"\x60\x1a", b"\x00" * 28, good[:30], good[:28 + 16 + 5], good[:-1],
               good[:-5] + struct.pack(">L", 4) + b"\x03\x00", good[:4] + b"\xff\xff\xff\xff" + good[8:]]
        for b in bad:
            with self.assertRaises(prg.PrgError, msg=b[:12].hex()):
                prg.parse(b)

    def test_truncated_long_name(self):
        s = struct.pack(">8sHL", b"abcdefgh", prg.T_TEXT | prg.T_LONGNAME, 0)
        hdr = struct.pack(">HLLLLLLH", 0x601A, 2, 0, 0, len(s), 0, 0, 0)
        with self.assertRaises(prg.PrgError):
            prg.parse(hdr + b"\x4e\x75" + s)

    def test_reloc_outside_image(self):
        with self.assertRaises(prg.PrgError):
            prg.parse(build(b"\0" * 8, b"", 0, [], [6]))


if __name__ == "__main__":
    unittest.main()
