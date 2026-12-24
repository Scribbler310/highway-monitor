import base64
from datetime import datetime

import numpy as np
import pytest
from fastapi.testclient import TestClient

from highway.api import main, stream
from highway.replay import Week


@pytest.fixture
def client(monkeypatch):
    n, ticks = 3, 60
    flow = np.full((ticks, n), 200, np.uint16)
    flow[20:40] = 20
    w = Week(
        np.array(["1", "2", "3"]),
        np.array([34.0, 34.01, 34.02]),
        np.full(n, -118.0),
        np.full(n, "I5-N"),
        datetime(2019, 10, 14),
        flow,
        np.full((ticks, n), 200, np.uint16),
        np.full(n, "4"),
    )
    stream.timeline.cache_clear()
    monkeypatch.setattr(stream, "week", lambda: w)
    yield TestClient(main.app)
    stream.timeline.cache_clear()


def test_replay_advances_by_itself_and_can_be_moved(client):
    with client.websocket_connect("/replay/live") as ws:
        first = ws.receive_json()
        assert first["time"] == "2019-10-14T00:00:00" and first["alerts"] == [] and first["traffic"] == 100
        ws.send_json({"speed": 3000})
        assert ws.receive_json()["time"] == "2019-10-14T00:05:00"
        ws.send_json({"paused": True, "seek": "2019-10-14T02:30:00"})
        m = ws.receive_json()
        while m["time"] < "2019-10-14T02:30:00":
            m = ws.receive_json()
        assert list(base64.b64decode(m["percent"])) == [10, 10, 10]
        assert [(a["road"], a["sensors"], a["started"][11:16]) for a in m["alerts"]] == [("I5-N", 3, "01:40")]
        ws.send_text("nonsense")
        assert "error" in ws.receive_json()


def test_info_lists_sensors(client):
    r = client.get("/replay/info").json()
    assert r["sensors"]["id"] == ["1", "2", "3"] and r["end"] == "2019-10-14T04:55:00"
    assert r["total"][0] == 600 and r["total"][25] == 60


def test_whole_week_drops_and_one_sensor(client):
    (d,) = client.get("/replay/drops").json()
    assert (d["started"][11:16], d["ended"][11:16], d["percent"]) == ("01:40", "03:20", 10)
    r = client.get("/replay/sensors/1/day?on=2019-10-14").json()
    assert r["flow"][19:21] == [200, 20] and r["usual"][20] == 200
    assert client.get("/replay/sensors/9/day?on=2019-10-14").status_code == 404
    assert client.get("/replay/sensors/1/day?on=2020-10-14").status_code == 404


def test_an_alert_does_not_reveal_its_end_early(client):
    moments, _ = stream.timeline()
    assert [(a["started"][11:16], a["ended"]) for a in moments[39].alerts] == [("01:40", None)]
    assert moments[40].alerts == []
