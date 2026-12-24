import cv2
import numpy as np
import pytest

from highway.autosetup import Learner, ViewGuard
from highway.count import LineCounter

rng = np.random.default_rng(0)


def drive(learner, first, last, n, start_id):
    """n vehicles from one point to another, with jitter."""
    for i in range(n):
        for u in np.linspace(0, 1, 20):
            p = np.array(first) + u * (np.array(last) - np.array(first)) + rng.normal(0, 0.001, 2)
            learner.add(start_id + i, *p, 0.04)


def test_learns_a_two_way_road_and_ignores_parked_and_signs():
    m = Learner()
    drive(m, (0.4, 0.9), (0.5, 0.3), 10, 0)
    drive(m, (0.55, 0.3), (0.7, 0.9), 10, 100)
    drive(m, (0.1, 0.2), (0.1, 0.2), 5, 200)  # a sign: only jitter
    layout, why = m.propose()
    assert why == "ok" and layout.evidence == 20 and layout.labels == ("toward", "away")
    assert layout.on_road(0.45, 0.6) and not layout.on_road(0.1, 0.2)


@pytest.mark.parametrize(
    "first,last,expect",
    [
        ((0.4, 0.9), (0.5, 0.3), "away"),
        ((0.5, 0.3), (0.4, 0.9), "toward"),
        ((0.1, 0.5), (0.9, 0.52), "right"),
        ((0.9, 0.5), (0.1, 0.52), "left"),
    ],
)
def test_direction_names_match_the_picture(first, last, expect):
    m = Learner()
    drive(m, first, last, 14, 0)
    layout, _ = m.propose()
    c = LineCounter(*layout.line, labels=layout.labels)
    hits = [
        c.update(1, *(np.array(first) + u * (np.array(last) - np.array(first))), "car") for u in np.linspace(0, 1, 40)
    ]
    assert [h for h in hits if h] == [("car", expect)]


def test_line_stays_away_from_the_picture_edge():
    m = Learner()
    drive(m, (0.4, 0.5), (0.4, 1.0), 14, 0)
    layout, _ = m.propose()
    assert 0.5 < layout.line[0][1] <= 0.85


def test_says_not_enough_instead_of_guessing():
    m = Learner()
    drive(m, (0.4, 0.9), (0.5, 0.3), 3, 0)
    layout, why = m.propose()
    assert layout is None and "only 3" in why


def scene():
    img = np.full((360, 640, 3), 90, np.uint8)
    for _ in range(25):
        a, b = rng.integers(0, 640, 2), rng.integers(0, 360, 2)
        cv2.line(img, (int(a[0]), int(b[0])), (int(a[1]), int(b[1])), tuple(int(v) for v in rng.integers(0, 255, 3)), 3)
    return img


def test_view_guard_accepts_noise_and_dusk_but_catches_a_turned_camera():
    g, img = ViewGuard(), scene()
    for k in range(20):
        dim = np.clip(img * (1 - 0.03 * k) + rng.normal(0, 4, img.shape), 0, 255).astype(np.uint8)
        assert not g.changed(dim)
    turned = np.roll(img, 120, axis=1)
    assert [g.changed(turned) for _ in range(3)] == [False, False, True]
