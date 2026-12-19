#!/usr/bin/env python3
"""DevBench side of the game walkthroughs: list them, play one on the running game in a
background thread, report the current caption.  Routes: /api/walkthrough/{list,play,status,stop}."""
import os
import threading
import time

import walkthrough as wt   # tools/games/walkthrough.py (devbench.py puts tools/games on sys.path)


class WalkError(Exception):
    def __init__(self, msg, status=400):
        super().__init__(msg)
        self.status = status


class WalkthroughService:
    def __init__(self, bench):
        self.bench = bench
        self.lock = threading.Lock()
        self.thread = None
        self._stop = False
        self.st = self._idle()

    @staticmethod
    def _idle():
        return {"running": False, "game": None, "caption": None, "n": 0, "of": 0, "step": 0, "steps": 0,
                "finished": False, "stopped": False, "error": None, "captions": []}

    def list(self):
        lr, ps = self.bench.all_projects()
        out = []
        for g, kind in ps:
            if kind != "game":
                continue
            d = wt.locate(g.id, g.dir)
            if not d:
                out.append({"id": g.id, "title": g.title, "available": False})
                continue
            steps = wt.load(g.id, g.dir)[1]
            shots = [f for f in os.listdir(os.path.join(d, "screenshots"))
                     if f.endswith((".png", ".gif"))] if os.path.isdir(os.path.join(d, "screenshots")) else []
            out.append({"id": g.id, "title": g.title, "available": True, "captions": wt.captions(steps),
                        "recorded": bool(shots), "markdown": os.path.join(d, "WALKTHROUGH.md")})
        d = wt.locate("dbtest")                  # the bundled sample project: listed, replayed by the tests
        if d:
            shots = os.path.join(d, "screenshots")
            out.append({"id": "dbtest", "title": "dbtest (sample)", "available": True, "sample": True, "playable": False,
                        "captions": wt.captions(wt.load("dbtest")[1]),
                        "recorded": os.path.isdir(shots) and any(f.endswith((".png", ".gif")) for f in os.listdir(shots)),
                        "markdown": os.path.join(d, "WALKTHROUGH.md")})
        return {"ok": True, "walkthroughs": out}

    def status(self):
        with self.lock:
            return dict(self.st, ok=True)

    def stop(self):
        self._stop = True
        t = self.thread
        if t is not None:
            t.join(timeout=30)
        return self.status()

    def play(self, gid, build=True):
        with self.lock:
            if self.thread is not None and self.thread.is_alive():
                raise WalkError("a walkthrough is already playing (%s): stop it first" % self.st["game"], 409)
        if gid == "dbtest":
            raise WalkError("dbtest is a sample: replay it with tools/games/test_walkthrough_sample.py "
                            "(fake agent); it has no ST program to launch", 409)
        try:
            _, g, kind = self.bench.find(gid)
        except KeyError:
            raise WalkError("no game %s" % gid, 404)
        if kind != "game" or not wt.locate(gid, g.dir):
            raise WalkError("%s has no walkthrough" % gid, 404)
        try:
            _, steps = wt.load(gid, g.dir)
        except (wt.ParseError, OSError) as e:
            raise WalkError("walkthrough of %s is broken: %s" % (gid, e), 500)
        res = self.bench.run(gid, build=build)           # starts Hatari with the game; may build first
        if not res.get("ok"):
            raise WalkError("could not start %s: %s" % (gid, res.get("output", "")[-300:]), 409)
        self._stop = False
        with self.lock:
            self.st = dict(self._idle(), running=True, game=gid, steps=len(steps), captions=wt.captions(steps))
        self.thread = threading.Thread(target=self._run, args=(steps,), daemon=True)
        self.thread.start()
        return self.status()

    def _run(self, steps):
        def ev(kind, i, n, info):
            with self.lock:
                self.st["step"] = i
                if kind == "caption":
                    self.st.update(caption=info["text"], n=info["n"], of=info["of"])
        try:
            # give the game a moment to reach its first frame, as a person would
            time.sleep(0.5)
            pl = wt.Player(lambda m, p, params=None: self._agent(m, p, params), on_event=ev, check_expects=False,
                           stop=lambda: self._stop)
            done = pl.play(steps)
            with self.lock:
                self.st.update(finished=done, stopped=not done)
        except Exception as e:      # the player must never take the DevBench down
            with self.lock:
                self.st["error"] = str(e)
        finally:
            with self.lock:
                self.st["running"] = False

    def _agent(self, method, path, params):
        import urllib.parse
        body = urllib.parse.urlencode(params).encode() if params and method != "GET" else None
        if params and method == "GET":
            path += "?" + urllib.parse.urlencode(params)
        return self.bench.agent(method, path, body, timeout=300)
