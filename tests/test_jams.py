import numpy as np

from highway.jams import jams, roads


def day(n=8):
    return np.full((288, n), 65.0)


def test_direction_of_travel_sets_the_order():
    names = np.array(["I5-N"] * 5 + ["I5-S"] * 5)
    pm = np.array([3, 1, 2, 5, 4, 1, 2, 3, 4, 5.0])
    n, s = roads(names, pm)
    assert n.order.tolist() == [1, 2, 0, 4, 3] and s.order.tolist() == [9, 8, 7, 6, 5]
    assert s.miles.tolist() == [0, 1, 2, 3, 4]


def road(n=8):
    return roads(np.array(["I5-N"] * n), np.arange(n) * 0.5)[0]


def test_jam_begins_at_its_front_and_grows_backwards():
    v = day()
    v[84:120, 5] = 20
    v[90:114, 3:5] = 20  # the queue reaches back over two more sensors
    (j,) = jams(v, road())
    assert (j.head, j.longest) == (5, 1.0)
    assert abs(j.start - 84) <= 2 and abs(j.end - 120) <= 2


def test_blips_missing_data_and_slowness_everywhere_are_not_jam_starts():
    v = day()
    v[50:52, 4] = 10
    v[100:150, 2] = np.nan
    v[200:250, :] = 25  # slow to the end of the sensors: the start is out of sight
    assert jams(v, road()) == []


def test_two_causes_on_one_road_are_separate():
    v = day(20)
    v[84:120, 3] = 20
    v[84:120, 15] = 20
    assert [j.head for j in jams(v, road(20))] == [3, 15]
