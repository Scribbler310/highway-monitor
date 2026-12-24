"""Keeps one camera's newest frame available, at a steady rate, and reconnects by itself when the video drops."""

import threading
import time

from highway.cameras import Camera
from highway.stream import Frame, LiveReader


class CameraFeed:
    def __init__(self, cam: Camera, rate: float = 12.0, reader=LiveReader, wait: float = 2.0):
        self.cam, self.rate, self.reader, self.wait = cam, rate, reader, wait
        self.lock, self.stop = threading.Lock(), threading.Event()
        self.newest: Frame | None = None
        self.connects = self.skipped = 0
        self.online = False
        threading.Thread(target=self._run, daemon=True).start()

    def take(self) -> tuple[Frame | None, int]:
        with self.lock:
            f, self.newest = self.newest, None
            return f, self.connects

    def _run(self) -> None:
        pause = self.wait
        while not self.stop.is_set():
            next_t, got = None, False
            for f in self.reader(self.cam.stream):
                if self.stop.is_set():
                    return
                if not got:
                    got, pause = True, self.wait
                    with self.lock:
                        self.connects += 1
                        self.online = True
                if next_t is not None and next_t - 5 < f.t < next_t:
                    continue  # above the working rate
                next_t = f.t + 0.9 / self.rate
                with self.lock:
                    self.skipped += self.newest is not None
                    self.newest = f
            self.online = False
            self.stop.wait(pause)
            pause = min(pause * 2, 60)

    def close(self) -> None:
        self.stop.set()


def wait_for_frames(feeds: list[CameraFeed]) -> list[tuple[int, Frame, int]]:
    """Newest unprocessed frame of every camera that has one."""
    got = [(i, *f.take()) for i, f in enumerate(feeds)]
    got = [g for g in got if g[1] is not None]
    if not got:
        time.sleep(0.003)
    return got
