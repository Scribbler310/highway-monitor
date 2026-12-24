"""Detector speed by batch size: roughly how many cameras one GPU could serve."""

import time

import numpy as np

from highway.detect import Detector

det = Detector()
img = np.random.randint(0, 255, (720, 1280, 3), np.uint8)
for b in (1, 2, 4, 8):
    for _ in range(5):
        det([img] * b)
    s, k = time.perf_counter(), 40
    for _ in range(k):
        det([img] * b)
    e = time.perf_counter() - s
    print(f"batch {b}: {e / k * 1000:.1f} ms, {k * b / e:.0f} frames/s")
