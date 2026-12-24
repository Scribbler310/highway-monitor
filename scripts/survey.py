"""Looks at one frame from many cameras: which work, how many vehicles they show, how large the vehicles are."""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import av
import numpy as np

from highway.cameras import fetch, write_geojson
from highway.detect import Detector


def grab(cam):
    try:
        with av.open(cam.stream, timeout=8) as c:
            return cam, next(c.decode(video=0)).to_ndarray(format="rgb24")
    except Exception:
        return cam, None


n = int(sys.argv[1]) if len(sys.argv) > 1 else 60
cams = fetch()
write_geojson(cams, Path("data/cameras.geojson"))
sample = [cams[i * len(cams) // n] for i in range(n)]
with ThreadPoolExecutor(6) as pool:
    got = list(pool.map(grab, sample))
det, rows, widths = Detector(), [], []
for cam, img in got:
    if img is None:
        continue
    d = det([img])[0]
    w = (d.xyxy[:, 2] - d.xyxy[:, 0]) if len(d) else np.array([])
    widths += w.tolist()
    rows.append(
        {
            "id": cam.id,
            "name": cam.name,
            "size": f"{img.shape[1]}x{img.shape[0]}",
            "vehicles": len(d),
            "median_width": round(float(np.median(w))) if len(w) else 0,
        }
    )
rows.sort(key=lambda r: -r["vehicles"])
Path("data/survey.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
print(f"{len(cams)} cameras with live video listed; sampled {n}, working {len(rows)}")
print("vehicles", len(widths), "width px p10/p50/p90/max", np.percentile(widths, [10, 50, 90, 100]).round().tolist())
for lim in (100, 150, 200):
    print(f"at least {lim} px wide: {np.mean(np.array(widths) >= lim):.1%}")
for r in rows[:12]:
    print(r)
