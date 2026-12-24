import numpy as np

from highway.cameras import parse
from highway.count import LineCounter
from highway.stream import Pacer


def cam(stream="https://x/D3/a.stream/playlist.m3u8", service="true", lat="38.5"):
    return {
        "cctv": {
            "location": {
                "locationName": "Hwy 5",
                "latitude": lat,
                "longitude": "-121.5",
                "route": "I-5",
                "direction": "North",
                "nearbyPlace": "Sacramento",
                "county": "Sacramento",
            },
            "inService": service,
            "imageData": {"streamingVideoURL": stream, "static": {"currentImageURL": "https://x/a.jpg"}},
        }
    }


def test_parse_keeps_only_live_cameras_with_a_location():
    got = parse(3, {"data": [cam(), cam(service="false"), cam(stream="Not Reported"), cam(lat="")]})
    assert [(c.id, c.lat, c.lon) for c in got] == [("d3-a", 38.5, -121.5)]


def test_vehicle_is_counted_once_with_its_usual_class():
    c = LineCounter((0, 100), (200, 100))
    for y, name in [(80, "truck"), (90, "car"), (95, "car"), (105, "car"), (95, "car"), (110, "car")]:
        c.update(1, np.float32(50), np.float32(y), name)  # detections arrive as numpy values
    assert dict(c.totals) == {("car", "toward"): 1}


def test_opposite_direction_and_outside_the_line():
    c = LineCounter((0, 100), (200, 100))
    c.update(1, 50, 120, "bus")
    assert c.update(1, 50, 90, "bus") == ("bus", "away")
    c.update(2, 500, 90, "car")
    assert c.update(2, 500, 120, "car") is None


def test_slow_processing_drops_frames():
    p = Pacer(max_lag=0.5)
    assert p.schedule(0.0, 10.0, True) == (10.0, False)
    assert p.schedule(0.1, 10.2, False)[1] is False
    assert p.schedule(0.2, 11.0, False)[1] is True


def test_network_wait_restarts_the_clock_instead_of_dropping():
    p = Pacer(max_lag=0.5)
    p.schedule(0.0, 10.0, True)
    assert p.schedule(0.1, 14.0, True) == (14.0, False)


def test_stream_restart_with_a_new_clock():
    p = Pacer()
    p.schedule(100.0, 10.0, True)
    assert p.schedule(0.0, 11.0, False) == (11.0, False)


def test_after_falling_behind_it_catches_up_fully():
    p = Pacer(max_lag=0.5)
    p.schedule(0.0, 10.0, True)
    assert p.schedule(0.1, 10.7, False)[1] is True
    assert p.schedule(0.5, 10.7, False)[1] is True  # still 0.2 s late
    assert p.schedule(0.7, 10.7, False)[1] is False
