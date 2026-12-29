#!/usr/bin/env python3
"""The checked-in game binaries of the walkthrough replays.

The m68k cross toolchain ci/walkthroughs.sh fetches runs on x86-64 only, so the programs it
builds are kept in walkthroughs/prebuilt.tar.xz.  walkthroughs/prebuilt.manifest names the games
commit and the SHA-256 of every file the games' Makefiles put in <game>/build/.  Files that are
plain copies of files the games repository tracks (music, levels) are not stored again: unpack
copies them from the games checkout.

    prebuilt.py pack <built games dir> <archive> <manifest>
    prebuilt.py verify <built games dir> <manifest>
    prebuilt.py unpack <archive> <manifest> <games checkout>
    prebuilt.py rev <manifest>
"""
import hashlib
import io
import os
import re
import subprocess
import sys
import tarfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import launcher

# <game>/build/[dirs/]name[.ext]: relative, no "..", no leading dot
PATH = re.compile(r"[A-Za-z0-9_-]+/build/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_]+)?")


class Bad(Exception):
    pass


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    with open(path, "rb") as f:
        return f.read()


def check_path(rel):
    if not PATH.fullmatch(rel):
        raise Bad("unacceptable path %r" % rel)


def normalise(data):
    """Zeroes what follows a GEMDOS program's relocation table.

    The toolchain leaves that alignment padding uninitialised, so two builds of the same sources
    can differ there; TOS does not read it."""
    if len(data) < 28 or data[:2] != b"\x60\x1a" or data[26:28] != b"\0\0":
        return data
    text, dat, syms = (int.from_bytes(data[i:i + 4], "big") for i in (2, 6, 14))
    i = 28 + text + dat + syms
    if int.from_bytes(data[i:i + 4], "big"):
        i = data.find(0, i + 4)          # the fixup bytes end with a 0
        if i < 0:
            return data
        i += 1
    else:
        i += 4
    return data[:i] + bytes(max(0, len(data) - i))


def collect(games_dir):
    """path relative to games_dir -> bytes, for every build output except objects."""
    root = os.path.abspath(games_dir)
    out = {}
    for game in launcher.Launcher(os.path.join(root, "games.ini")).games:
        for d, dirs, names in os.walk(game.build_dir):
            dirs[:] = [n for n in dirs if n != "obj"]
            for n in names:
                if n.endswith(".o"):
                    continue
                p = os.path.join(d, n)
                rel = os.path.relpath(p, root).replace(os.sep, "/")
                check_path(rel)
                if os.path.islink(p) or not os.path.isfile(p):
                    raise Bad("%s is not a regular file" % rel)
                out[rel] = normalise(read(p)) if n.endswith(".PRG") else read(p)
    return out


def read_manifest(path):
    """(games commit, {path: sha256})"""
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    head = re.fullmatch(r"games ([0-9a-f]{40})", lines[0] if lines else "")
    if not head:
        raise Bad("%s: the first line is not 'games <commit>'" % path)
    entries = {}
    for line in lines[1:]:
        m = re.fullmatch(r"([0-9a-f]{64})  (.+)", line)
        if not m:
            raise Bad("%s: bad line %r" % (path, line))
        check_path(m.group(2))
        if m.group(2) in entries:
            raise Bad("%s: %s is listed twice" % (path, m.group(2)))
        entries[m.group(2)] = m.group(1)
    return head.group(1), entries


def git(games_dir, *args):
    return subprocess.run(["git", "-C", games_dir] + list(args), check=True,
                          stdout=subprocess.PIPE).stdout.decode()


def pack(games_dir, archive, manifest):
    built = collect(games_dir)
    if not built:
        raise Bad("nothing built in %s" % games_dir)
    rev = git(games_dir, "rev-parse", "HEAD").strip()
    tracked = set()
    for rel in git(games_dir, "ls-files", "-z").split("\0"):
        p = os.path.join(games_dir, rel)
        if rel and os.path.isfile(p) and not os.path.islink(p):
            tracked.add(digest(read(p)))
    with tarfile.open(archive, "w:xz", format=tarfile.USTAR_FORMAT, preset=9) as t:
        for rel in sorted(built):
            if digest(built[rel]) in tracked:
                continue
            m = tarfile.TarInfo(rel)          # mtime, uid, gid 0 and no owner names
            m.size, m.mode = len(built[rel]), 0o644
            t.addfile(m, io.BytesIO(built[rel]))
    with open(manifest, "w", encoding="utf-8", newline="\n") as f:
        f.write("games %s\n" % rev)
        for rel in sorted(built):
            f.write("%s  %s\n" % (digest(built[rel]), rel))


def verify(games_dir, manifest):
    """The differences between the built tree and the manifest."""
    want = read_manifest(manifest)[1]
    have = {rel: digest(data) for rel, data in collect(games_dir).items()}
    out = ["missing: %s" % r for r in sorted(set(want) - set(have))]
    out += ["not in the manifest: %s" % r for r in sorted(set(have) - set(want))]
    out += ["differs: %s" % r for r in sorted(set(want) & set(have)) if want[r] != have[r]]
    return out


def checkout_files(root, wanted):
    """sha256 -> bytes, for the wanted hashes found in the checkout outside build directories."""
    out = {}
    for d, dirs, names in os.walk(root):
        dirs[:] = [n for n in dirs if n not in (".git", "build")]
        for n in names:
            p = os.path.join(d, n)
            if os.path.isfile(p) and not os.path.islink(p):
                data = read(p)
                if digest(data) in wanted:
                    out[digest(data)] = data
    return out


def unpack(archive, manifest, games_dir):
    """Everything is checked before the first file is written."""
    entries = read_manifest(manifest)[1]
    files = {}
    with tarfile.open(archive, "r:xz") as t:
        for m in t.getmembers():
            if not m.isreg() or m.name not in entries or m.name in files:
                raise Bad("%s: unexpected member %r" % (archive, m.name))
            files[m.name] = t.extractfile(m).read()
            if digest(files[m.name]) != entries[m.name]:
                raise Bad("%s: %s does not match the manifest" % (archive, m.name))
    root = os.path.realpath(games_dir)
    rest = {rel: sha for rel, sha in entries.items() if rel not in files}
    copies = checkout_files(root, set(rest.values()))
    for rel, sha in rest.items():
        if sha not in copies:
            raise Bad("%s is neither in the archive nor in the games checkout" % rel)
        files[rel] = copies[sha]
    for rel in files:
        dest = os.path.join(root, rel)
        # any symlink on the way, inside the checkout or out of it, is refused
        if os.path.realpath(dest) != dest:
            raise Bad("%s: %s goes through a symlink" % (games_dir, rel))
    for rel, data in sorted(files.items()):
        dest = os.path.join(root, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "wb") as f:
            f.write(data)


def main(argv):
    commands = {"pack": (3, pack), "verify": (2, verify), "unpack": (3, unpack), "rev": (1, None)}
    if not argv or argv[0] not in commands or len(argv) - 1 != commands[argv[0]][0]:
        print(__doc__, file=sys.stderr)
        return 2
    cmd, args = argv[0], argv[1:]
    try:
        if cmd == "rev":
            print(read_manifest(args[0])[0])
            return 0
        diffs = commands[cmd][1](*args)
    except (Bad, OSError, ValueError, tarfile.TarError, subprocess.CalledProcessError) as e:
        print("prebuilt.py: %s" % e, file=sys.stderr)
        return 1
    for line in diffs or []:
        print(line)
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
