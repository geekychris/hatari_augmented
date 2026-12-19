#!/usr/bin/env python3
"""Tests for the debug-info lookups (stdlib only)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import debuginfo  # noqa: E402

TABLE = {"version": 1, "lines": [[0, "dbtest.c", 10], [4, "dbtest.c", 11], [10, "dbtest.c", 11], [16, "dbtest.c", 20],
                                 [24, "dbtest.c", 21], [30, "util.h", 3]],
         "functions": [{"name": "main", "start": 0, "end": 16, "file": "dbtest.c", "line": 10},
                       {"name": "sum", "start": 16, "end": 32, "file": "dbtest.c", "line": 20}]}

DECODED = """File name                            Line number    Starting address    View    Stmt
dbtest.c                                    10               0x10000               x
dbtest.c                                    11               0x10004               x
dbtest.c                                    21               0x10018       1       x
"""
NM = "00010000 T main\n00010010 T sum\n00010020 t helper\n00010030 d data\n"
A2L = "0x00010004\nmain\n/src/dbtest.c:11\n0x00010018\nsum\n/src/dbtest.c:21 (discriminator 2)\n0x00010100\n??\n??:0\n"


class Lookup(unittest.TestCase):
    def setUp(self):
        self.di = debuginfo.from_json(TABLE, base=0x10000)

    def test_addr_to_line(self):
        self.assertEqual(self.di.lookup(0x10000), ("dbtest.c", 10))
        self.assertEqual(self.di.lookup(0x10006), ("dbtest.c", 11))
        self.assertEqual(self.di.lookup(0x10018), ("dbtest.c", 21))
        self.assertIsNone(self.di.lookup(0x9000))
        self.assertIsNone(self.di.lookup(0x10020))      # past the last function

    def test_line_to_addrs(self):
        self.assertEqual(self.di.addrs_for("dbtest.c", 11), [0x10004, 0x1000A])
        self.assertEqual(self.di.addrs_for("src/dbtest.c", 20), [0x10010])
        self.assertEqual(self.di.addrs_for("dbtest.c", 99), [])

    def test_functions(self):
        self.assertEqual(self.di.function(0x10012)[0], "sum")
        self.assertEqual(self.di.function_by_name("sum"), ("sum", 0x10010, 0x10020))
        self.assertIsNone(self.di.function_by_name("nope"))
        self.assertEqual(self.di.files(), ["dbtest.c", "util.h"])
        self.assertEqual(self.di.line_starts("dbtest.c"), [10, 11, 20, 21])

    def test_load_base_relocation(self):
        self.di.set_base(0x30000)
        self.assertEqual(self.di.lookup(0x30004), ("dbtest.c", 11))
        self.assertIsNone(self.di.lookup(0x10004))
        self.assertEqual(self.di.addrs_for("dbtest.c", 10), [0x30000])

    def test_bad_tables(self):
        for bad in ({"version": 2}, {"version": 1, "lines": [[1]]}, [], {"version": 1}):
            with self.assertRaises(debuginfo.DebugInfoError):
                debuginfo.from_json(bad)


class Parsers(unittest.TestCase):
    def test_decodedline(self):
        rows = debuginfo.parse_decodedline(DECODED, 0x10000)
        self.assertEqual(rows, [(0, "dbtest.c", 10), (4, "dbtest.c", 11), (0x18, "dbtest.c", 21)])

    def test_nm(self):
        self.assertEqual(debuginfo.parse_nm(NM, 0x10000), [(0, "main"), (0x10, "sum"), (0x20, "helper")])

    def test_addr2line(self):
        self.assertEqual(debuginfo.parse_addr2line(A2L), [(0x10004, "main", "/src/dbtest.c", 11), (0x10018, "sum", "/src/dbtest.c", 21)])


class Sources(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "proj")
        os.makedirs(os.path.join(self.root, "src"))
        with open(os.path.join(self.root, "src", "a.c"), "w") as f:
            f.write("int x;\nint y;\n")
        with open(os.path.join(self.tmp.name, "secret.c"), "w") as f:
            f.write("secret\n")
        os.symlink(os.path.join(self.tmp.name, "secret.c"), os.path.join(self.root, "link.c"))
        self.di = debuginfo.from_json(TABLE, roots=[self.root])

    def test_reads_inside_root(self):
        self.assertEqual(self.di.source("src/a.c"), ["int x;", "int y;"])

    def test_confined(self):
        for bad in ("../secret.c", "/etc/passwd", os.path.join(self.tmp.name, "secret.c"), "link.c", "src/../../secret.c",
                    "src/a.txt", "", "a\0.c"):
            with self.assertRaises(debuginfo.DebugInfoError, msg=bad):
                self.di.source(bad)

    def test_graceful_without_debug_info(self):
        prg = os.path.join(self.root, "build", "X.PRG")
        os.makedirs(os.path.dirname(prg))
        info = debuginfo.load(prg)
        self.assertFalse(info.available)
        self.assertIn("EXTRA_CFLAGS=-g", info.reason)
        self.assertIsNone(info.lookup(0x1000))
        self.assertEqual(info.addrs_for("a.c", 1), [])

    def test_load_json_next_to_prg(self):
        prg = os.path.join(self.root, "build", "X.PRG")
        os.makedirs(os.path.dirname(prg))
        with open(os.path.join(self.root, "build", "X.lines.json"), "w") as f:
            json.dump(TABLE, f)
        info = debuginfo.load(prg, base=0x500)
        self.assertTrue(info.available)
        self.assertEqual(info.lookup(0x504), ("dbtest.c", 11))
        with open(os.path.join(self.root, "build", "X.lines.json"), "w") as f:
            f.write("{broken")
        self.assertFalse(debuginfo.load(prg).available)


if __name__ == "__main__":
    unittest.main()
