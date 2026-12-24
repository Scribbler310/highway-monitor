"""Learns a camera's layout from its own traffic: where the road is, which way it runs, where to count.
Nobody marks anything by hand. When there is not enough evidence it says so instead of guessing."""

from collections import defaultdict
from dataclasses import dataclass, field

import cv2
import numpy as np

GRID = (36, 64)  # rows, columns


@dataclass
class Layout:
    road: np.ndarray  # bool grid of cells that moving vehicles used
    line: tuple[tuple[float, float], tuple[float, float]]  # fractions of the picture
    labels: tuple[str, str]  # names for crossing to the positive / negative side of the line
    evidence: int  # moving vehicles that crossed the line while learning

    def on_road(self, x: float, y: float) -> bool:
        r, c = int(np.clip(y, 0, 0.999) * GRID[0]), int(np.clip(x, 0, 0.999) * GRID[1])
        return bool(self.road[r, c])


@dataclass
class Learner:
    """Collects tracks (positions as fractions of the picture) and proposes a layout."""

    min_vehicles: int = 12
    points: dict[int, list[tuple[float, float, float]]] = field(default_factory=lambda: defaultdict(list))

    def add(self, track: int, x: float, y: float, width: float) -> None:
        self.points[track].append((float(x), float(y), float(width)))

    def moving(self) -> list[np.ndarray]:
        """Tracks that travelled well beyond the box jitter of a sign or a parked car."""
        out = []
        for p in self.points.values():
            a = np.array(p)
            if len(a) < 6:
                continue
            step = np.linalg.norm(a[-1, :2] - a[0, :2])
            path = np.linalg.norm(np.diff(a[:, :2], axis=0), axis=1).sum()
            if step > max(0.04, 1.2 * np.median(a[:, 2])) and step > 0.6 * path:
                out.append(a)
        return out

    def propose(self) -> tuple[Layout | None, str]:
        tracks = self.moving()
        if len(tracks) < self.min_vehicles:
            return None, f"only {len(tracks)} moving vehicles seen, {self.min_vehicles} needed"
        move = np.array([t[-1, :2] - t[0, :2] for t in tracks])
        # Opposite lanes point opposite ways, so average the doubled angle to get the road's axis.
        ang = np.arctan2(move[:, 1], move[:, 0])
        axis_a = 0.5 * np.arctan2(np.sin(2 * ang).mean(), np.cos(2 * ang).mean())
        axis = np.array([np.cos(axis_a), np.sin(axis_a)])
        vertical = abs(axis[1]) > 0.35  # perspective flattens roads, so a modest slope already means near/far
        if axis[1 if vertical else 0] < 0:
            axis = -axis
        # A level or upright line keeps the crossing point easy to check by eye.
        along = 1 if vertical else 0
        spans = np.array([[t[:, along].min(), t[:, along].max()] for t in tracks])
        best, score, crossed = 0.0, 0.0, 0
        # Not near the edges, where vehicles are half out of view.
        for pos in np.linspace(0.15, 0.85, 35):
            hit = (spans[:, 0] < pos - 0.01) & (spans[:, 1] > pos + 0.01)
            if hit.any():
                w = np.median([np.median(t[:, 2]) for t, h in zip(tracks, hit, strict=True) if h])
                # Mostly the number of vehicles, with a preference for where they look larger.
                s = hit.sum() * min(w / 0.05, 1.0) ** 0.5
                if s > score:
                    best, score, crossed = float(pos), s, int(hit.sum())
        if crossed < self.min_vehicles // 2:
            return None, f"only {crossed} vehicles cross any one line, {self.min_vehicles // 2} needed"
        if vertical:
            line, labels = ((0.0, best), (1.0, best)), ("toward", "away")
        else:
            line, labels = ((best, 1.0), (best, 0.0)), ("right", "left")
        road = np.zeros(GRID, np.uint8)
        for t in tracks:
            px = (t[:, :2] * [GRID[1], GRID[0]]).astype(np.int32)
            cv2.polylines(road, [px.reshape(-1, 1, 2)], False, 1, 1)
        road = cv2.dilate(road, np.ones((3, 5), np.uint8))
        return Layout(road.astype(bool), line, labels, crossed), "ok"


class ViewGuard:
    """Notices when an operator turns or zooms the camera, by comparing outlines with a remembered view."""

    def __init__(self, threshold: float = 0.35, strikes: int = 3, learn: float = 0.05):
        self.threshold, self.strikes, self.learn = threshold, strikes, learn
        self.ref: np.ndarray | None = None
        self.misses, self.last = 0, 1.0

    @staticmethod
    def outline(rgb: np.ndarray) -> np.ndarray:
        g = cv2.GaussianBlur(cv2.resize(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), (160, 90)), (0, 0), 1.2).astype(
            np.float32
        )
        e = np.sqrt(np.hypot(cv2.Sobel(g, cv2.CV_32F, 1, 0), cv2.Sobel(g, cv2.CV_32F, 0, 1)))
        e = cv2.GaussianBlur(e, (0, 0), 1.0)
        return (e - e.mean()) / (e.std() + 1e-6)

    def changed(self, rgb: np.ndarray) -> bool:
        """Call every second or so. True once the view has stayed different for several checks."""
        e = self.outline(rgb)
        if self.ref is None:
            self.ref = e
            return False
        self.last = float((self.ref * e).mean() / (self.ref.std() * e.std() + 1e-6))
        if self.last < self.threshold:
            self.misses += 1
            return self.misses >= self.strikes
        self.misses = 0
        self.ref = (1 - self.learn) * self.ref + self.learn * e  # follows slow changes such as dusk
        return False
