import time

import numpy as np

from highway.cameras import Camera
from highway.pick import choose, score
from highway.stream import Frame
from highway.worker import CameraFeed


def cam(i, lat):
    return Camera(i, i, lat, -120.0, "I-5", "North", "", "", "x", "")


def test_choice_skips_neighbours_and_quiet_cameras():
    got = choose([(9, cam("a", 34.0)), (8, cam("b", 34.01)), (5, cam("c", 36.0)), (1, cam("d", 38.0))], 4)
    assert [c.id for c in got] == ["a", "c"]


def test_blurry_cameras_score_zero():
    assert score(np.array([[0, 0, 100, 50]]), 240, 352) == 0


def test_feed_reconnects_after_the_video_ends():
    class Short:
        def __init__(self, url):
            pass

        def __iter__(self):
            for k in range(3):
                yield Frame(np.zeros((2, 2, 3), np.uint8), k * 0.1, 0.0)

    feed = CameraFeed(cam("a", 34.0), reader=Short, wait=0.01)
    time.sleep(0.3)
    feed.close()
    assert feed.connects >= 2
