"""Plays a stored week of road sensor counts as if it were live, and flags places where traffic suddenly drops.

A sensor can fail in the same way a road can, so one quiet sensor is never an alert: neighbours on the same
road and direction must agree. When much of a whole district drops at once, its data feed has failed, not its roads."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

MISSING = 65535
STEP = timedelta(minutes=5)


@dataclass
class Week:
    ids: np.ndarray
    lat: np.ndarray
    lon: np.ndarray
    road: np.ndarray  # such as "I5-N"
    start: datetime  # local time, as recorded
    flow: np.ndarray  # ticks x sensors, vehicles per 5 minutes; MISSING where the sensor gave nothing
    usual: np.ndarray  # same shape: median of earlier weeks at the same weekday and time
    district: np.ndarray  # Caltrans district number of each sensor

    @classmethod
    def load(cls, path: Path) -> "Week":
        z = np.load(path, allow_pickle=False)
        start = datetime.fromisoformat(str(z["start"]))
        return cls(z["ids"], z["lat"], z["lon"], z["road"], start, z["flow"], z["usual"], z["district"])

    def __len__(self) -> int:
        return len(self.flow)

    def when(self, tick: int) -> datetime:
        return self.start + tick * STEP

    def tick_of(self, when: datetime) -> int:
        return int(np.clip((when - self.start) / STEP, 0, len(self) - 1))

    def percent(self, tick: int) -> np.ndarray:
        """Count as a percentage of usual, capped at 250. 255 means no reading or nothing to compare with."""
        f, u = self.flow[tick].astype(np.float32), self.usual[tick].astype(np.float32)
        known = (self.flow[tick] != MISSING) & (self.usual[tick] != MISSING) & (u >= 10)
        out = np.full(len(f), 255, np.uint8)
        out[known] = np.clip(np.round(100 * f[known] / u[known]), 0, 250).astype(np.uint8)
        return out


@dataclass
class Alert:
    id: int
    road: str
    lat: float
    lon: float
    started: datetime
    sensors: list[int]  # positions in Week.ids
    percent: int  # lowest seen, compared with usual
    ended: datetime | None = None
    merged: bool = False  # became part of an earlier alert


@dataclass
class DropDetector:
    week: Week
    below: int = 50  # percent of usual
    busy: int = 60  # ignore roads that are normally quiet at this time
    ticks: int = 3  # 15 minutes in a row
    near_km: float = 4.0
    # In the replay week one district reached 87% when its readings froze; otherwise the highest was 10%.
    failed_share: float = 0.3
    failed_min: int = 50  # sensors needed to judge a district
    near: list[np.ndarray] = field(init=False)
    failed: list[str] = field(default_factory=list)  # districts whose data is not to be trusted right now
    run: np.ndarray = field(init=False)
    open: dict[int, Alert] = field(default_factory=dict)
    made: int = 0

    def __post_init__(self):
        self.run = np.zeros(len(self.week.ids), np.int32)
        w = self.week
        x, y = w.lon * 111 * np.cos(np.radians(w.lat)), w.lat * 111
        self.near = [np.empty(0, int)] * len(w.ids)
        for road in np.unique(w.road):
            m = np.flatnonzero(w.road == road)
            d = np.hypot(x[m][:, None] - x[m][None], y[m][:, None] - y[m][None])
            for i, row in zip(m, d, strict=True):
                self.near[i] = m[(row <= self.near_km) & (m != i)]

    def update(self, tick: int) -> list[Alert]:
        """Feed ticks in order. Returns alerts that opened or closed now."""
        w = self.week
        pct = w.percent(tick)
        u = w.usual[tick]
        # A reading of exactly zero on a busy road is far more often a dead sensor than an empty road.
        low = (pct < self.below) & (pct > 0) & (u != MISSING) & (u >= self.busy)
        self.failed = []
        for name in np.unique(w.district):
            here = w.district == name
            # Zeros count here: a failed feed can freeze sensors at zero as well as at their last value.
            judged = here & (pct != 255) & (u >= self.busy)
            if judged.sum() >= self.failed_min and (pct[judged] < self.below).sum() >= self.failed_share * judged.sum():
                self.failed.append(str(name))
                low &= ~here
        self.run = np.where(low, self.run + 1, 0)
        ready = self.run >= self.ticks
        changed = []
        for a in list(self.open.values()):
            still = [s for s in a.sensors if low[s]]
            if still:
                a.percent = min(a.percent, int(min(pct[still])))
            else:
                a.ended = w.when(tick)
                changed.append(self.open.pop(a.id))
        for i in np.flatnonzero(ready):
            group = [int(i)] + [int(j) for j in self.near[i] if ready[j]]
            if len(group) < 2:
                continue
            touching = [a for a in self.open.values() if set(a.sensors) & set(group)]
            if touching:
                old = min(touching, key=lambda a: a.started)
                old.sensors = sorted(set(group).union(*(a.sensors for a in touching)))
                old.percent = min(a.percent for a in touching)
                for a in touching:  # one closure that began in two places is still one closure
                    if a is not old:
                        a.merged = True
                        del self.open[a.id]
            else:
                self.made += 1
                a = Alert(
                    self.made,
                    str(w.road[i]),
                    float(w.lat[group].mean()),
                    float(w.lon[group].mean()),
                    w.when(tick - self.ticks + 1),
                    sorted(group),
                    int(min(pct[group])),
                )
                self.open[a.id] = a
                changed.append(a)
        return changed
