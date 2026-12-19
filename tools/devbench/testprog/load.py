"""Loads the dbtest fixture: assembles dbtest.s (m68k_asm) and builds its line table
from the ``;@ N`` markers, as a ready DebugInfo."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import debuginfo  # noqa: E402
import m68k_asm  # noqa: E402

BASE = 0x10000


def load(roots=None):
    """-> (image bytes, labels dict, DebugInfo (base=BASE), source lines)"""
    with open(os.path.join(HERE, "dbtest.s")) as f:
        text = f.read()
    listing = []
    img, labels = m68k_asm.assemble(text, listing=listing)
    addr_of = dict(listing)
    lines = []
    for n, raw in enumerate(text.splitlines(), 1):
        m = re.search(r";@\s*(\d+)\s*$", raw)
        if m:
            lines.append((addr_of[n] - BASE, "dbtest.c", int(m.group(1))))
    funcs = [("main", labels["main"] - BASE, labels["sum"] - BASE, "dbtest.c", 19),
             ("sum", labels["sum"] - BASE, labels["counter"] - BASE, "dbtest.c", 12)]
    info = debuginfo.DebugInfo(lines, funcs, roots or [HERE], BASE, "json")
    with open(os.path.join(HERE, "dbtest.c")) as f:
        src = f.read().splitlines()
    return img, labels, info, src
