import urllib.error
import urllib.request

import numpy as np
import pytest

from highway.live import LiveView


def test_serves_the_newest_picture_and_never_a_stale_one():
    v = LiveView(every=0)
    server = v.serve(0)
    url = f"http://127.0.0.1:{server.server_port}/live/cam.jpg"
    v.offer("cam", np.zeros((720, 1280, 3), np.uint8), np.array([[10, 10, 90, 90]]), ((0, 0.5), (1, 0.5)))
    assert urllib.request.urlopen(url).read(2) == b"\xff\xd8"
    v.drop_stale(seconds=-1)
    with pytest.raises(urllib.error.HTTPError):
        urllib.request.urlopen(url)
    server.shutdown()
