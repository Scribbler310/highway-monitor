"""Live video reader. HLS video arrives in bursts of several seconds, so frames are released at the
video's own pace, and dropped when processing falls behind instead of building a backlog."""

import queue
import threading
import time
from dataclasses import dataclass

import av
import numpy as np


@dataclass
class Frame:
    image: np.ndarray  # RGB
    t: float  # seconds on the video's own clock; speed must use this, not arrival time
    due: float  # wall-clock moment this frame should be shown


class Pacer:
    """Maps video time to wall-clock time and decides which frames are too late to process."""

    def __init__(self, max_lag: float = 0.5):
        self.max_lag = max_lag
        self.offset: float | None = None
        self.last_t: float | None = None
        self.behind = False

    def schedule(self, t: float, now: float, starved: bool) -> tuple[float, bool]:
        """Return (due time, drop?). `starved` means the network, not processing, made us wait."""
        jumped = self.last_t is not None and not 0 <= t - self.last_t < 5
        self.last_t = t
        if self.offset is None or jumped or (starved and now > t + self.offset):
            self.offset = now - t
        due = t + self.offset
        # Once too late, keep dropping until caught up; otherwise every later frame stays half a second old.
        self.behind = now - due > (0.05 if self.behind else self.max_lag)
        return due, self.behind


class LiveReader:
    def __init__(self, url: str, max_lag: float = 0.5, buffer: int = 300):
        self.url, self.pacer = url, Pacer(max_lag)
        self.q: queue.Queue = queue.Queue(buffer)
        self.stop = threading.Event()
        self.read = self.dropped = 0
        self.error: Exception | None = None
        self.thread = threading.Thread(target=self._pull, daemon=True)

    def _put(self, item) -> None:
        while not self.stop.is_set():
            try:
                return self.q.put(item, timeout=0.5)
            except queue.Full:
                continue

    def _pull(self) -> None:
        try:
            with av.open(self.url, timeout=15) as c:
                v = c.streams.video[0]
                v.thread_type = "AUTO"
                for f in c.decode(v):
                    if self.stop.is_set():
                        return
                    if f.pts is not None:
                        self._put((float(f.pts * v.time_base), f))
        except Exception as e:  # reported to the caller, which decides whether to reconnect
            self.error = e
        finally:
            self._put(None)

    def __iter__(self):
        self.thread.start()
        try:
            while True:
                starved = self.q.empty()
                item = self.q.get()
                if item is None:
                    return
                t, f = item
                self.read += 1
                due, drop = self.pacer.schedule(t, time.monotonic(), starved)
                if drop:
                    self.dropped += 1
                    continue
                time.sleep(max(0.0, due - time.monotonic()))
                yield Frame(f.to_ndarray(format="rgb24"), t, due)
        finally:
            self.stop.set()
