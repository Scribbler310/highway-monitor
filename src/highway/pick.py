"""Chooses cameras without help: they must work, be sharp enough, show traffic, and not be neighbours."""

import math
from concurrent.futures import ThreadPoolExecutor
from itertools import islice

import av
import httpx

from highway.cameras import Camera

MIN_FPS = 9  # below this, vehicles move too far between frames to be followed


def grab(cam: Camera, timeout: float = 5):
    """One frame, or None if the camera is dead or too slow."""
    try:
        # Dead cameras answer 404 at once here, while the video library would retry until the timeout.
        httpx.get(cam.stream, timeout=3).raise_for_status()
        with av.open(cam.stream, timeout=timeout) as c:
            frames = list(islice(c.decode(video=0), 12))
        seconds = float((frames[-1].pts - frames[0].pts) * frames[0].time_base)
        if len(frames) < 12 or not 0 < seconds <= 11 / MIN_FPS:
            return cam, None
        return cam, frames[0].to_ndarray(format="rgb24")
    except Exception:
        return cam, None


def km(a: Camera, b: Camera) -> float:
    dx = (a.lon - b.lon) * 111 * math.cos(math.radians((a.lat + b.lat) / 2))
    return math.hypot(dx, (a.lat - b.lat) * 111)


def score(boxes, height: int, width: int) -> float:
    """Vehicles large enough to follow reliably."""
    if height < 480:
        return 0.0
    return float(((boxes[:, 2] - boxes[:, 0]) / width > 0.025).sum())


def choose(ranked: list[tuple[float, Camera]], n: int, apart_km: float = 15, minimum: float = 2) -> list[Camera]:
    out: list[Camera] = []
    for s, cam in sorted(ranked, key=lambda r: -r[0]):
        if s >= minimum and all(km(cam, o) >= apart_km for o in out):
            out.append(cam)
        if len(out) == n:
            break
    return out


def pick(cams: list[Camera], detector, n: int, sample: int = 80) -> list[Camera]:
    some = [cams[i * len(cams) // sample] for i in range(sample)]
    with ThreadPoolExecutor(6) as pool:
        shots = [(c, i) for c, i in pool.map(grab, some) if i is not None]
    ranked = [(score(detector([i])[0].xyxy, *i.shape[:2]), c) for c, i in shots]
    return choose(ranked, n)
