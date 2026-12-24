"""Hands-off run: picks cameras, learns each road, counts. Saves one picture per camera to check by eye."""

import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np

from highway.cameras import fetch
from highway.detect import Detector
from highway.pick import pick
from highway.session import Session
from highway.worker import CameraFeed, wait_for_frames

p = argparse.ArgumentParser()
p.add_argument("--cameras", type=int, default=5)
p.add_argument("--seconds", type=float, default=75)
p.add_argument("--repick", action="store_true", help="choose cameras again instead of reusing data/picked.json")
p.add_argument("--use", nargs="*", help="camera ids, instead of choosing automatically")
a = p.parse_args()

det = Detector()
cams = fetch()
t0 = time.monotonic()
saved = Path("data/picked.json")
if not a.use and saved.exists() and not a.repick:
    a.use = json.loads(saved.read_text())[: a.cameras]
if a.use:
    chosen = [c for c in cams if c.id in a.use]
else:
    chosen = pick(cams, det, a.cameras)
    saved.parent.mkdir(exist_ok=True)
    saved.write_text(json.dumps([c.id for c in chosen]))
print(f"chose {len(chosen)} cameras in {time.monotonic() - t0:.0f} s")
out = Path("runs/auto")
out.mkdir(parents=True, exist_ok=True)
for b in range(1, len(chosen) + 1):  # warm up every batch size before the clock starts
    det([np.zeros((720, 1280, 3), np.uint8)] * b)
feeds = [CameraFeed(c) for c in chosen]
sessions = [Session(det.names) for _ in chosen]
seen_connects = [1] * len(chosen)
delay, done, last = [[] for _ in chosen], [0] * len(chosen), [None] * len(chosen)
start = time.monotonic()
while time.monotonic() - start < a.seconds:
    got = wait_for_frames(feeds)
    if not got:
        continue
    for (i, f, connects), d in zip(got, det([f.image for _, f, _ in got]), strict=True):
        if connects > seen_connects[i]:
            seen_connects[i] = connects
            sessions[i].reconnected(f.t)
        d = sessions[i].update(f.image, f.t, d)
        delay[i].append(time.monotonic() - f.due)
        done[i] += 1
        last[i] = (f, d)
wall = time.monotonic() - start
report = []
for i, (cam, s) in enumerate(zip(chosen, sessions, strict=True)):
    feeds[i].close()
    r = {
        "camera": cam.id,
        "place": cam.place,
        "route": cam.route,
        "lat": cam.lat,
        "lon": cam.lon,
        "state": s.state,
        "events": [e for _, e in s.events],
        "counts": {f"{k} {v}": c for (k, v), c in s.totals.items()},
        "frames_per_s": round(done[i] / wall, 1),
        "skipped": feeds[i].skipped,
    }
    if delay[i]:
        r["delay_ms_p50_p95"] = [round(float(np.percentile(delay[i], q)) * 1000) for q in (50, 95)]
    report.append(r)
    if last[i]:
        f, d = last[i]
        img, (h, w) = f.image.copy(), f.image.shape[:2]
        if s.layout:
            m = cv2.resize(s.layout.road.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST).astype(bool)
            img[m] = (img[m] * 0.7 + np.array([0, 90, 255]) * 0.3).astype(np.uint8)
            (x1, y1), (x2, y2) = s.layout.line
            cv2.line(img, (int(x1 * w), int(y1 * h)), (int(x2 * w), int(y2 * h)), (255, 210, 0), 3)
        for b in d.xyxy.astype(int):
            cv2.rectangle(img, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), (120, 255, 120), 2)
        cv2.imwrite(str(out / f"{cam.id}.jpg"), cv2.resize(img, (960, int(960 * h / w)))[..., ::-1])
(out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
for r in report:
    print(json.dumps(r))
