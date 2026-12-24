"""One camera from first frame to counts, with no human setup: learn the layout, count, relearn if the view moves."""

from collections import Counter

import numpy as np
import supervision as sv
from trackers import ByteTrackTracker

from highway.autosetup import Layout, Learner, ViewGuard
from highway.count import LineCounter


class Session:
    def __init__(self, names: dict[int, str], rate: float = 12.0, learn_seconds: float = 30, give_up: float = 180):
        self.names, self.rate, self.learn_seconds, self.give_up = names, rate, learn_seconds, give_up
        self.totals: Counter = Counter()
        self.events: list[tuple[float, str]] = []
        self.new_hits: list[tuple[str, str]] = []  # counted by the latest update
        self.guard = ViewGuard()
        self.relearn(0.0, "started")

    def relearn(self, t: float, why: str) -> None:
        self.state, self.since, self.last_check, self.next_try = "learning", None, None, -1e9
        self.layout: Layout | None = None
        self.counter: LineCounter | None = None
        self.learner = Learner()
        self.tracker = ByteTrackTracker(
            frame_rate=self.rate, track_activation_threshold=0.5, high_conf_det_threshold=0.5
        )
        self.guard = ViewGuard()
        self.events.append((t, f"learning: {why}"))

    def reconnected(self, t: float) -> None:
        """Vehicles changed while the video was away, but the road did not: keep the layout, drop the tracks."""
        self.tracker = ByteTrackTracker(
            frame_rate=self.rate, track_activation_threshold=0.5, high_conf_det_threshold=0.5
        )
        if self.layout:
            self._start_counting()
        self.last_check = None
        self.events.append((t, "reconnected"))

    def _start_counting(self) -> None:
        self.counter = LineCounter(*self.layout.line, labels=self.layout.labels)
        self.state = "counting"

    def update(self, image: np.ndarray, t: float, d: sv.Detections) -> sv.Detections:
        self.new_hits = []
        h, w = image.shape[:2]
        if self.since is None:
            self.since = t
        if self.last_check is None or t - self.last_check >= 1:
            self.last_check = t
            if self.guard.changed(image):
                self.relearn(t, f"view changed (match {self.guard.last:.2f})")
                self.since = t
        if self.layout is not None and len(d):
            d = d[np.array([self.layout.on_road((b[0] + b[2]) / 2 / w, b[3] / h) for b in d.xyxy], bool)]
        d = self.tracker.update(d)
        d = d[d.tracker_id >= 0]
        for b, tid, k in zip(d.xyxy, d.tracker_id, d.class_id, strict=True):
            x, y = (b[0] + b[2]) / 2 / w, b[3] / h
            if self.counter:
                hit = self.counter.update(int(tid), x, y, self.names[int(k)])
                if hit:
                    self.totals[hit] += 1
                    self.new_hits.append(hit)
            else:
                self.learner.add(int(tid), x, y, (b[2] - b[0]) / w)
        if self.layout is None and t >= max(self.since + self.learn_seconds, self.next_try):
            self.next_try = t + 5
            self._try_setup(t)
        return d

    def _try_setup(self, t: float) -> None:
        layout, why = self.learner.propose()
        if layout:
            self.layout = layout
            self._start_counting()
            self.events.append((t, f"counting: road learned from {len(self.learner.moving())} vehicles"))
        elif t - self.since >= self.give_up:
            if self.state != "not sure":
                self.events.append((t, f"not sure: {why}"))
            self.state = "not sure"  # keeps trying on fresh traffic; reports no counts meanwhile
            self.since, self.learner = t, Learner()
