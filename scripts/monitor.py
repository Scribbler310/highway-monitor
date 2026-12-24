"""Runs until stopped: watches the chosen cameras and stores hourly totals. Needs nobody."""

import argparse
import json
import os
import signal
import threading
import time
from pathlib import Path

import numpy as np

from highway.cameras import fetch
from highway.detect import Detector
from highway.live import LiveView
from highway.pick import pick
from highway.session import Session
from highway.store import Store
from highway.worker import CameraFeed, wait_for_frames

p = argparse.ArgumentParser()
p.add_argument("--cameras", type=int, default=5)
p.add_argument("--seconds", type=float, help="stop by itself after this long")
p.add_argument("--live-port", type=int, default=8091)
a = p.parse_args()
stop = threading.Event()
for s in (signal.SIGINT, signal.SIGTERM):
    signal.signal(s, lambda *_: stop.set())

det, cams, saved = Detector(), fetch(), Path("data/picked.json")
wanted = json.loads(saved.read_text())[: a.cameras] if saved.exists() else []
chosen = [c for c in cams if c.id in wanted] or pick(cams, det, a.cameras)
saved.parent.mkdir(exist_ok=True)
saved.write_text(json.dumps([c.id for c in chosen]))
store = Store(os.environ["DATABASE_URL"])
store.setup(chosen)
for b in range(1, len(chosen) + 1):
    det([np.zeros((720, 1280, 3), np.uint8)] * b)

feeds, sessions = [CameraFeed(c) for c in chosen], [Session(det.names) for _ in chosen]
view = LiveView()
view.serve(a.live_port)
connects, seen = [1] * len(chosen), [None] * len(chosen)
logged = dict.fromkeys((c.id for c in chosen), 0)
start = flushed = time.monotonic()
print(f"watching {len(chosen)} cameras", flush=True)
while not stop.is_set() and (a.seconds is None or time.monotonic() - start < a.seconds):
    got = wait_for_frames(feeds)
    for (i, f, n), d in zip(got, det([f.image for _, f, _ in got]) if got else [], strict=True):
        if n > connects[i]:
            connects[i], seen[i] = n, None
            sessions[i].reconnected(f.t)
        shown = sessions[i].update(f.image, f.t, d)
        view.offer(chosen[i].id, f.image, shown.xyxy, sessions[i].layout.line if sessions[i].layout else None)
        for vehicle, direction in sessions[i].new_hits:
            store.count(chosen[i].id, vehicle, direction)
        # Only time spent counting is coverage; gaps in the video are not.
        if sessions[i].state == "counting" and seen[i] is not None and 0 < f.t - seen[i] < 2:
            store.covered(chosen[i].id, f.t - seen[i])
        seen[i] = f.t
    if time.monotonic() - flushed > 10:
        flushed = time.monotonic()
        view.drop_stale()
        for c, s, feed in zip(chosen, sessions, feeds, strict=True):
            store.state(c.id, s.state if feed.online else "offline", s.events[-1][1])
            for t, what in s.events[logged[c.id] :]:
                print(f"{c.id} t={t:.0f} {what} (connections {feed.connects})", flush=True)
            logged[c.id] = len(s.events)
        if not store.flush():
            print("database not available, keeping totals in memory", flush=True)
for c, feed in zip(chosen, feeds, strict=True):
    feed.close()
    store.state(c.id, "stopped", "monitor stopped")
print("final save", "ok" if store.flush() else "failed", flush=True)
