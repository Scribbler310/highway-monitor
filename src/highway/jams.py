"""Finds where traffic jams begin, from road sensor speeds.

A jam grows backwards from its cause: just past the cause traffic is free again. So the start of a jam is a slow
sensor with a much faster one shortly ahead. Thresholds follow Chen, Skabardonis and Varaiya (2004), who used PeMS."""

from dataclasses import dataclass

import numpy as np

SLOW = 40.0  # mph
RISE = 20.0  # mph faster ahead
AHEAD = 3.0  # miles
WINDOW, NEEDED = 7, 5  # present in 5 of 7 readings (35 minutes), so a single odd reading is not a jam


@dataclass
class Road:
    name: str  # such as "I880-N"
    order: np.ndarray  # columns of the speed table, in the direction of travel
    miles: np.ndarray  # distance along the road, increasing with travel


@dataclass
class Jam:
    head: int  # position in Road.order of the slow sensor just before the cause
    start: int  # reading number within the day
    end: int
    longest: float  # miles of slow traffic behind the head, at its worst


def roads(names: np.ndarray, postmile: np.ndarray, fewest: int = 5) -> list[Road]:
    """Postmiles rise going north and east, so south and westbound sensors are taken in reverse."""
    out = []
    for name in np.unique(names):
        at = np.flatnonzero(names == name)
        if len(at) < fewest:
            continue
        way = -1 if name[-1] in "SW" else 1
        at = at[np.argsort(way * postmile[at], kind="stable")]
        miles = way * postmile[at]
        out.append(Road(str(name), at, miles - miles[0]))
    return out


def heads(speed: np.ndarray, miles: np.ndarray) -> np.ndarray:
    """readings x sensors: True where a jam begins. Missing speeds are NaN and never count as slow or fast."""
    n = len(miles)
    out = np.zeros(speed.shape, bool)
    for i in range(n - 1):
        ahead = [j for j in range(i + 1, n) if miles[j] - miles[i] <= AHEAD]
        if not ahead:
            continue
        slow = speed[:, i] < SLOW
        clear = np.zeros(len(speed), bool)
        still = slow.copy()  # stops at the next slow sensor, which is then the start instead
        for j in ahead:
            still &= ~(speed[:, j] < SLOW)
            clear |= still & (speed[:, j] - speed[:, i] >= RISE)
        out[:, i] = clear
    return out


def lasting(x: np.ndarray) -> np.ndarray:
    """Keeps moments where at least NEEDED of the WINDOW readings around them are True."""
    pad = WINDOW // 2
    total = np.cumsum(np.pad(x.astype(int), ((pad + 1, pad), (0, 0))), 0)
    return total[WINDOW:] - total[:-WINDOW] >= NEEDED


def jams(speed: np.ndarray, road: Road, gap: int = 6) -> list[Jam]:
    """Jams in one day. Breaks of up to `gap` readings are the same jam."""
    v = speed[:, road.order]
    on, slow, out = lasting(heads(v, road.miles)), v < SLOW, []
    for i in np.flatnonzero(on.any(0)):
        t = np.flatnonzero(on[:, i])
        for part in np.split(t, np.flatnonzero(np.diff(t) > gap) + 1):
            longest = 0.0
            for k in part:
                j = i
                while j > 0 and slow[k, j - 1] and road.miles[j] - road.miles[j - 1] <= AHEAD:
                    j -= 1
                longest = max(longest, road.miles[i] - road.miles[j])
            out.append(Jam(int(i), int(part[0]), int(part[-1]) + 1, float(longest)))
    return out
