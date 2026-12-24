from datetime import datetime

import numpy as np

from highway.replay import MISSING, DropDetector, Week


def week(n=5, ticks=30):
    """Sensors 0-2 are neighbours, 3 is far away on the same road, 4 is next to them on the other side."""
    return Week(
        np.arange(n),
        np.array([34.0, 34.01, 34.02, 36.0, 34.0]),
        np.full(n, -118.0),
        np.array(["I5-N", "I5-N", "I5-N", "I5-N", "I5-S"]),
        datetime(2019, 10, 14),
        np.full((ticks, n), 200, np.uint16),
        np.full((ticks, n), 200, np.uint16),
    )


def play(w):
    d = DropDetector(w)
    return d, [a for t in range(len(w)) for a in d.update(t)]


def test_normal_traffic_raises_nothing():
    assert play(week())[1] == []


def test_neighbours_dropping_together_make_one_alert_that_ends():
    w = week()
    w.flow[10:20, 0:3] = 60
    d, events = play(w)
    assert len(events) == 2 and events[0] is events[1]  # opened, then closed
    a = events[0]
    assert (a.road, a.sensors, a.percent) == ("I5-N", [0, 1, 2], 30)
    assert (a.started, a.ended) == (w.when(10), w.when(20)) and not d.open


def test_single_or_dead_sensors_and_short_dips_are_ignored():
    w = week()
    w.flow[5:, 0] = 40  # alone
    w.flow[5:, 1:3] = 0  # dead
    w.flow[5:7, 4] = 10  # short
    assert play(w)[1] == []


def test_quiet_hours_are_ignored():
    w = week()
    w.usual[:] = 30
    w.flow[:] = 5
    assert play(w)[1] == []


def test_missing_values_are_marked_not_zero():
    w = week()
    w.flow[3, 0] = MISSING
    assert w.percent(3).tolist() == [255, 100, 100, 100, 100]


def test_jumping_in_gives_the_same_open_alerts():
    w = week()
    w.flow[10:25, 0:3] = 60
    d = DropDetector(w)
    d.jump(18)
    assert [a.sensors for a in d.open.values()] == [[0, 1, 2]] and w.tick_of(w.when(18)) == 18
