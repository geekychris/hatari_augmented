#!/usr/bin/env python3
"""Tests for the pure logic of tools/games/launcher.py (stdlib only, no Hatari,
no display): INI parsing, defaults, lookup and the "is Hatari running" probe."""
import os
import socket
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import launcher  # noqa: E402


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class LauncherTest(unittest.TestCase):
    def make(self, text):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        path = os.path.join(d.name, "games.ini")
        with open(path, "w") as f:
            f.write(text)
        return path, d.name

    def test_game_fields(self):
        path, base = self.make(
            "[void]\ntitle = Void Trader\ndir = void\nprogram = void.prg\n"
            "machine = STE\noptions = --fast-forward off --zoom 2\n")
        g = launcher.Launcher(path).find("void")
        self.assertEqual(g.title, "Void Trader")
        self.assertEqual(g.program, "VOID.PRG")
        self.assertEqual(g.machine, "ste")
        self.assertEqual(g.machine_name, "Atari STE")
        self.assertEqual(g.dir, os.path.normpath(os.path.join(base, "void")))
        self.assertEqual(g.build_dir, os.path.join(g.dir, "build"))
        self.assertEqual(g.options, ["--fast-forward", "off", "--zoom", "2"])

    def test_default_tos(self):
        path, _ = self.make(
            "[a]\ntitle=A\ndir=a\nprogram=a.prg\nmachine=st\n"
            "[b]\ntitle=B\ndir=b\nprogram=b.prg\nmachine=falcon\n"
            "[c]\ntitle=C\ndir=c\nprogram=c.prg\nmachine=st\ntos=/x/tos.img\n")
        l = launcher.Launcher(path)
        self.assertTrue(l.find("a").tos.endswith("etos192uk.img"))
        self.assertTrue(l.find("b").tos.endswith("etos1024k.img"))
        self.assertEqual(l.find("c").tos, "/x/tos.img")

    def test_agent_roms_resolves_the_default_tos(self):
        path, _ = self.make(
            "[a]\ntitle=A\ndir=a\nprogram=a.prg\nmachine=st\n"
            "[c]\ntitle=C\ndir=c\nprogram=c.prg\nmachine=st\ntos=/x/tos.img\n")
        with mock.patch.dict(os.environ, AGENT_ROMS="/some/roms"):
            l = launcher.Launcher(path)
        self.assertEqual(l.find("a").tos, "/some/roms/emutos/emutos-192k-1.4/etos192uk.img")
        self.assertEqual(l.find("c").tos, "/x/tos.img")

    def test_missing_keys(self):
        path, _ = self.make("[bad]\ntitle=Bad\ndir=bad\nmachine=st\n")
        with self.assertRaises(ValueError) as cm:
            launcher.Launcher(path)
        self.assertIn("bad", str(cm.exception))
        self.assertIn("program", str(cm.exception))

    def test_find(self):
        path, _ = self.make("[one]\ntitle=First Game\ndir=o\nprogram=o.prg\nmachine=st\n")
        l = launcher.Launcher(path)
        self.assertIs(l.find("one"), l.find("first game"))
        with self.assertRaises(KeyError):
            l.find("nope")

    def test_launcher_options(self):
        path, _ = self.make(
            "[launcher]\nbuild = no\nsound = off\nport = 9123\n"
            "[g]\ntitle=G\ndir=g\nprogram=g.prg\nmachine=tt\n")
        l = launcher.Launcher(path)
        self.assertFalse(l.build)
        self.assertFalse(l.sound)
        self.assertEqual(l.port, 9123)
        self.assertEqual([g.id for g in l.games], ["g"])
        with self.assertRaises(FileNotFoundError):
            launcher.Launcher(path + ".missing")

    def test_running_false(self):
        path, _ = self.make("[launcher]\nport = %d\n" % free_port())
        l = launcher.Launcher(path)
        self.assertFalse(l.running())
        self.assertTrue(l.stop(log=lambda *_: None))


if __name__ == "__main__":
    unittest.main()
