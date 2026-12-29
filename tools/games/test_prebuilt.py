#!/usr/bin/env python3
"""Tests for prebuilt.py, the checked-in game binaries of the walkthrough replays.

    python3 -m unittest discover -s tools/games -p test_prebuilt.py
"""
import io
import os
import re
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import prebuilt

SCRIPT = os.path.join(HERE, "prebuilt.py")
ARCHIVE = os.path.join(HERE, "walkthroughs", "prebuilt.tar.xz")
MANIFEST = os.path.join(HERE, "walkthroughs", "prebuilt.manifest")
REV = "0123456789" * 4
INI = """[launcher]
port = 7777
[one]
title = One
dir = one
program = one.prg
machine = st
"""
PRG = b"program bytes"
DATA = b"tracked data"


def run(*args):
    return subprocess.run([sys.executable, SCRIPT] + list(args), stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, text=True)


def put(root, rel, data):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)


def files(root):
    out = {}
    for d, _, names in os.walk(root):
        for n in names:
            p = os.path.join(d, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, root).replace(os.sep, "/")] = f.read()
    return out


class Base(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = t.name
        self.games = self.tree("games")
        put(self.games, "one/build/ONE.PRG", PRG)
        put(self.games, "one/build/DATA/LEVEL.BIN", DATA)
        put(self.games, "one/level.bin", DATA)          # the source the Makefile copies
        put(self.games, "one/build/one.o", b"object")
        put(self.games, "one/build/obj/lib.a", b"library")
        git = ["git", "-C", self.games, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
               "-c", "commit.gpgsign=false"]
        for args in (["init", "-q"], ["add", "games.ini", "one/level.bin"],
                     ["commit", "-q", "-m", "games"]):
            subprocess.run(git + args, check=True)
        self.archive = os.path.join(self.tmp, "a.tar.xz")
        self.manifest = os.path.join(self.tmp, "a.manifest")

    def tree(self, name):
        """A games checkout without build output."""
        d = os.path.join(self.tmp, name)
        put(d, "games.ini", INI.encode())
        return d

    def clean(self, name="dest"):
        d = self.tree(name)
        put(d, "one/level.bin", DATA)
        return d

    def pack(self):
        p = run("pack", self.games, self.archive, self.manifest)
        self.assertEqual(p.returncode, 0, p.stdout)

    def members(self):
        with tarfile.open(self.archive) as t:
            return {m.name: t.extractfile(m).read() for m in t.getmembers()}

    def write_archive(self, entries):
        """entries: (name, bytes) for a file, (name, "target") for a symlink."""
        with tarfile.open(self.archive, "w:xz") as t:
            for name, data in entries:
                m = tarfile.TarInfo(name)
                if isinstance(data, str):
                    m.type, m.linkname = tarfile.SYMTYPE, data
                    t.addfile(m)
                else:
                    m.size = len(data)
                    t.addfile(m, io.BytesIO(data))

    def write_manifest(self, entries):
        with open(self.manifest, "w") as f:
            f.write("games %s\n" % REV)
            for name, data in entries:
                f.write("%s  %s\n" % (prebuilt.digest(data), name))

    def assert_refused(self, dest):
        before = files(self.tmp)
        p = run("unpack", self.archive, self.manifest, dest)
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertNotIn("Traceback", p.stdout)
        self.assertEqual(files(self.tmp), before, "something was written")


class PackUnpack(Base):
    def test_round_trip_is_deterministic(self):
        self.pack()
        with open(self.archive, "rb") as f:
            first = f.read()
        os.utime(os.path.join(self.games, "one/build/ONE.PRG"), (1, 1))
        self.pack()
        with open(self.archive, "rb") as f:
            self.assertEqual(f.read(), first)
        # what the games checkout already has is not stored again
        self.assertEqual(self.members(), {"one/build/ONE.PRG": PRG})
        dest = self.clean()
        p = run("unpack", self.archive, self.manifest, dest)
        self.assertEqual(p.returncode, 0, p.stdout)
        built = {k: v for k, v in files(dest).items() if "/build/" in k}
        self.assertEqual(built, {"one/build/ONE.PRG": PRG, "one/build/DATA/LEVEL.BIN": DATA})

    def test_rev(self):
        self.pack()
        head = subprocess.run(["git", "-C", self.games, "rev-parse", "HEAD"], check=True,
                              stdout=subprocess.PIPE, text=True).stdout.strip()
        self.assertEqual(run("rev", self.manifest).stdout.strip(), head)


class Unpack(Base):
    def test_rejects_traversal_and_absolute(self):
        dest = self.clean()
        for name in ("../x", os.path.join(self.tmp, "x"), "one/build/../../x", "one/x",
                     "x", "one/build/.hidden", "one/build//x"):
            with self.subTest(name=name):
                self.write_archive([(name, PRG)])
                self.write_manifest([(name, PRG)])
                self.assert_refused(dest)

    def test_rejects_symlink_member_and_symlinked_dest(self):
        dest = self.clean()
        self.write_manifest([("one/build/ONE.PRG", PRG)])
        self.write_archive([("one/build/ONE.PRG", "/etc/hostname")])
        self.assert_refused(dest)
        outside = os.path.join(self.tmp, "outside")
        os.mkdir(outside)
        os.symlink(outside, os.path.join(dest, "one", "build"))
        self.write_archive([("one/build/ONE.PRG", PRG)])
        self.assert_refused(dest)
        self.assertEqual(os.listdir(outside), [])

    def test_rejects_tampered_missing_or_extra(self):
        dest = self.clean()
        good = ("one/build/ONE.PRG", PRG)
        extra = ("one/build/TWO.PRG", b"more")
        for case, archive, manifest in (
                ("changed byte", [("one/build/ONE.PRG", PRG[:-1] + b"X")], [good]),
                ("no member", [good], [good, extra]),
                ("not in the manifest", [good, extra], [good]),
                ("duplicate member", [good, good], [good]),
                ("duplicate line", [good], [good, good])):
            with self.subTest(case):
                self.write_archive(archive)
                self.write_manifest(manifest)
                self.assert_refused(dest)


class Verify(Base):
    def test_reports_differences(self):
        self.pack()
        self.assertEqual(run("verify", self.games, self.manifest).returncode, 0)
        for rel, data in (("one/build/ONE.PRG", b"changed"), ("one/build/NEW.PRG", b"added"),
                          ("one/build/DATA/LEVEL.BIN", None)):
            with self.subTest(rel=rel):
                before = files(self.games).get(rel)
                p = os.path.join(self.games, rel)
                if data is None:
                    os.remove(p)
                else:
                    put(self.games, rel, data)
                r = run("verify", self.games, self.manifest)
                self.assertEqual(r.returncode, 1, r.stdout)
                self.assertIn(rel, r.stdout)
                if before is None:
                    os.remove(p)
                else:
                    put(self.games, rel, before)


def program(text, pad, relocated=True):
    """A GEMDOS PRG: header, text, relocation table, then padding."""
    head = struct.pack(">HIIIIIIH", 0x601a, len(text), 0, 0, 0, 0, 0, 0 if relocated else 1)
    fixups = (struct.pack(">I", 2) + b"\x04\x00" if relocated else b"")
    return head + text + fixups + pad


class Padding(unittest.TestCase):
    def test_only_bytes_after_the_relocation_table_are_zeroed(self):
        # the toolchain leaves them uninitialised, and TOS does not read them
        self.assertEqual(prebuilt.normalise(program(b"code", b"\xff\xff")), program(b"code", b"\0\0"))
        # no fixups: four zero bytes, then padding
        head = program(b"code", b"", relocated=True)[:-6]
        self.assertEqual(prebuilt.normalise(head + b"\0\0\0\0\xff"), head + b"\0\0\0\0\0")
        for data in (program(b"\xffode", b"\0"), program(b"code", b"\xff", relocated=False),
                     b"not a program\xff", b"\x60\x1a short"):
            self.assertEqual(prebuilt.normalise(data), data)


class CheckedIn(unittest.TestCase):
    def test_archive_matches_manifest_and_pin(self):
        with open(os.path.join(REPO, "ci", "walkthroughs.sh")) as f:
            pin = re.search(r"ATARI_GAMES_REV:-([0-9a-f]{40})\}", f.read()).group(1)
        rev, entries = prebuilt.read_manifest(MANIFEST)
        self.assertEqual(rev, pin, "the games pin moved: run prebuilt.py pack (COVERAGE.md)")
        with tarfile.open(ARCHIVE) as t:
            members = t.getmembers()
            for m in members:
                self.assertTrue(m.isreg(), m.name)
                self.assertEqual(prebuilt.digest(t.extractfile(m).read()), entries.get(m.name), m.name)
        programs = [m.name for m in members if m.name.endswith(".PRG")]
        with open(os.path.join(HERE, "walkthroughs", "games.ids")) as f:
            ids = f.read().split()
        for gid in ids:
            # the game's directory is its id (checked against games.ini by the replays)
            self.assertTrue([p for p in programs if p.startswith(gid + "/build/")], gid)


if __name__ == "__main__":
    unittest.main()
