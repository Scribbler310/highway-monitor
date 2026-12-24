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
        np.full(n, "4"),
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


def test_a_whole_district_dropping_is_a_data_failure_not_closures():
    n, flow = 100, np.full((30, 100), 200, np.uint16)
    lat = 34 + np.arange(n) * 0.01
    w = Week(
        np.arange(n),
        lat,
        np.full(n, -118.0),
        np.full(n, "I5-N"),
        datetime(2019, 10, 14),
        flow,
        flow.copy(),
        np.repeat(["4", "7"], 50),
    )
    w.flow[10:20, :10] = 36  # district 4 freezes, partly at zero
    w.flow[10:20, 10:40] = 0
    w.flow[10:20, 90:94] = 20  # a real closure in district 7
    d, events = play(w)
    assert {tuple(a.sensors) for a in events} == {(90, 91, 92, 93)}
    d.update(12)
    assert d.failed == ["4"]


def test_one_closure_that_begins_in_two_places_becomes_one_alert():
    w = week(n=5)
    w.road[:] = "I5-N"
    w.lat[:] = [34.0, 34.02, 34.04, 34.06, 34.08]  # about 2.2 km apart
    w.flow[5:25, [0, 1]] = 50
    w.flow[8:25, [3, 4]] = 20
    w.flow[12:25, 2] = 40  # the gap between them drops last
    d, events = play(w)
    kept = {a.id: a for a in events if not a.merged}
    assert [(a.sensors, a.started, a.ended, a.percent) for a in kept.values()] == [
        ([0, 1, 2, 3, 4], w.when(5), w.when(25), 10)
    ]
