"""Counts each tracked vehicle once, when it crosses a line, split by class and direction."""

from collections import Counter, defaultdict


class LineCounter:
    def __init__(self, a: tuple[float, float], b: tuple[float, float], labels=("toward", "away")):
        self.a, self.b, self.labels = a, b, labels
        self.side: dict[int, int] = {}
        self.classes: dict[int, Counter] = defaultdict(Counter)
        self.done: set[int] = set()
        self.totals: Counter = Counter()

    def _side(self, x: float, y: float) -> int:
        (ax, ay), (bx, by) = self.a, self.b
        v = (bx - ax) * (y - ay) - (by - ay) * (x - ax)
        return int(v > 0) - int(v < 0)

    def _within(self, x: float, y: float) -> bool:
        (ax, ay), (bx, by) = self.a, self.b
        u = ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)
        return 0 <= u <= 1

    def update(self, track: int, x: float, y: float, name: str) -> tuple[str, str] | None:
        """Feed the vehicle's ground point. Returns (class, direction) at the moment it is counted."""
        self.classes[track][name] += 1
        now, before = self._side(x, y), self.side.get(track, 0)
        if now:
            self.side[track] = now
        if not before or not now or now == before or track in self.done or not self._within(x, y):
            return None
        self.done.add(track)
        direction = self.labels[0] if now > 0 else self.labels[1]
        # The class can flicker between frames; use the one seen most often.
        hit = (self.classes[track].most_common(1)[0][0], direction)
        self.totals[hit] += 1
        return hit
