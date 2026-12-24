"""Runs detection, tracking and counting on one live camera and saves an annotated clip (local only)."""

import argparse
import json
import time
from fractions import Fraction
from pathlib import Path

import av
import cv2
import numpy as np
import supervision as sv
from trackers import ByteTrackTracker

from highway.cameras import fetch
from highway.count import LineCounter
from highway.detect import Detector
from highway.stream import LiveReader

p = argparse.ArgumentParser()
p.add_argument("camera")
p.add_argument("--seconds", type=float, default=30)
p.add_argument("--line", type=float, nargs=4, default=[0, 0.6, 1, 0.6], help="x1 y1 x2 y2 as fractions")
p.add_argument("--road", type=float, nargs="+", help="polygon x1 y1 x2 y2 ... as fractions; ignore everything outside")
p.add_argument("--no-clip", action="store_true", help="measure processing alone, without drawing or saving")
a = p.parse_args()

cam = next(c for c in fetch([int(a.camera.split("-")[0][1:])]) if c.id == a.camera)
det = Detector()
det([np.zeros((720, 1280, 3), np.uint8)])  # first call is slow; do it before the clock starts
reader, tracker = LiveReader(cam.stream), None
out_dir = Path("runs") / cam.id
out_dir.mkdir(parents=True, exist_ok=True)
box, trail, line = sv.BoxAnnotator(thickness=2), sv.TraceAnnotator(thickness=2, trace_length=30), None
infer, delay, seen, n, times = [], [], set(), 0, []
writer = video = None
last = -1
start = time.monotonic()
for f in reader:
    h, w = f.image.shape[:2]
    if tracker is None:
        tracker = ByteTrackTracker(frame_rate=30, track_activation_threshold=0.5, high_conf_det_threshold=0.5)
        line = LineCounter((a.line[0] * w, a.line[1] * h), (a.line[2] * w, a.line[3] * h))
        writer = av.open(str(out_dir / "clip.mp4"), "w")
        video = writer.add_stream("h264", rate=30)
        vw, vh = w // 2 * 2, h // 2 * 2
        cc = video.codec_context
        cc.width, cc.height, cc.pix_fmt = vw, vh, "yuv420p"
        cc.time_base = video.time_base = Fraction(1, 1000)
        t0 = f.t
        road = None
        if a.road:
            poly = (np.array(a.road).reshape(-1, 2) * [w, h]).astype(int)
            road = sv.PolygonZone(poly, triggering_anchors=[sv.Position.BOTTOM_CENTER])
    s = time.perf_counter()
    d = det([f.image])[0]
    infer.append(time.perf_counter() - s)
    if road is not None:
        d = d[road.trigger(d)]
    d = tracker.update(d)
    d = d[d.tracker_id >= 0]  # -1 means not confirmed yet
    for xyxy, tid, k in zip(d.xyxy, d.tracker_id, d.class_id, strict=True):
        seen.add(int(tid))
        line.update(int(tid), (xyxy[0] + xyxy[2]) / 2, xyxy[3], det.names[int(k)])
    delay.append(time.monotonic() - f.due)
    n += 1
    times.append(f.t)
    if time.monotonic() - start > a.seconds:
        break
    if a.no_clip:
        continue
    img = trail.annotate(box.annotate(f.image.copy(), d), d)
    cv2.line(img, tuple(map(int, line.a)), tuple(map(int, line.b)), (255, 210, 0), 2)
    for xyxy, tid, k in zip(d.xyxy, d.tracker_id, d.class_id, strict=True):
        cv2.putText(img, f"{det.names[int(k)]} {tid}", (int(xyxy[0]), int(xyxy[1]) - 4), 0, 0.45, (255, 255, 255), 1)
    cv2.putText(
        img,
        " ".join(f"{k} {v}:{c}" for (k, v), c in sorted(line.totals.items())),
        (10, h - 14),
        0,
        0.6,
        (255, 210, 0),
        2,
    )
    vf = av.VideoFrame.from_ndarray(img[:vh, :vw].copy(), format="rgb24")
    vf.pts = int((f.t - t0) * 1000)
    if vf.pts > last:
        last = vf.pts
        writer.mux(video.encode(vf))
    if n % 90 == 60:
        cv2.imwrite(str(out_dir / f"frame{n // 90}.jpg"), img[..., ::-1])
if writer is None:
    raise SystemExit(f"no video from {cam.id}: {reader.error}")
writer.mux(video.encode())
writer.close()
q = lambda x, k: round(float(np.percentile(x, k)) * 1000, 1)  # noqa: E731
res = {
    "camera": cam.id,
    "name": cam.name,
    "lat": cam.lat,
    "lon": cam.lon,
    "size": f"{w}x{h}",
    "frames": n,
    "video_seconds": round(times[-1] - times[0], 1),
    
       "video_fps": round(reader.read / max(times[-1] - times[0], 0.1), 1),
    "dropped": reader.dropped,
    "detect_ms_p50_p95": [q(infer, 50), q(infer, 95)],
    "frame_to_result_ms_p50_p95": [q(delay, 50), q(delay, 95)],
    "tracks": len(seen),
    "counts": {f"{k} {v}": c for (k, v), c in line.totals.items()},
    "stream_error": repr(reader.error),
}
(out_dir / "result.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
print(json.dumps(res, indent=1))
