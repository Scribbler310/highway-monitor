"""Needs a real PostgreSQL: set TEST_DATABASE_URL. Each run uses its own schema and removes it."""

import os
import uuid
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from highway.cameras import Camera
from highway.store import Store, hour_of

URL = os.environ.get("TEST_DATABASE_URL")
CAM = Camera("d1-a", "Hwy 5", 38.5, -121.5, "I-5", "North", "Sacramento", "Sacramento", "x", "y")
NOW = datetime.now(UTC)


def test_people_are_not_counted_and_names_are_unified():
    s = Store("unused")
    for v in ("person", "motorbike", "car", "car"):
        s.count("c", v, "away", NOW)
    assert sorted((k[2], n) for k, n in s.counts.items()) == [("car", 2), ("motorcycle", 1)]


def test_totals_survive_a_database_outage():
    s = Store("postgresql://x:x@127.0.0.1:1/x")
    s.count("c", "car", "away", NOW)
    assert s.flush() is False and sum(s.counts.values()) == 1


@pytest.fixture
def url():
    if not URL:
        pytest.skip("TEST_DATABASE_URL not set")
    name = "t" + uuid.uuid4().hex[:10]
    with psycopg.connect(URL, autocommit=True) as db:
        db.execute(f"CREATE SCHEMA {name}")
        yield f"{URL}?options=-csearch_path%3D{name}"
        db.execute(f"DROP SCHEMA {name} CASCADE")


def test_flushes_add_up_and_the_api_reports_them(url, monkeypatch):
    from highway.api import main

    s = Store(url)
    s.setup([CAM])
    s.setup([CAM])  # restarting is safe
    for n in (3, 2):
        for _ in range(n):
            s.count(CAM.id, "truck", "away", NOW)
        s.covered(CAM.id, 1200, NOW)
        s.state(CAM.id, "counting")
        assert s.flush()
    assert s.flush()  # nothing new: totals must not change
    s.covered(CAM.id, 60, NOW - timedelta(hours=1))
    s.flush()
    monkeypatch.setenv("DATABASE_URL", url)
    cam = main.cameras()[0]
    assert (cam["vehicles_24h"], cam["trucks_24h"], cam["state"]) == (5, 5, "counting")
    thin, full = main.hours(CAM.id, last=48)
    assert full.hour == hour_of(NOW) and full.totals == {"truck": 5} and full.per_hour == 8
    assert thin.totals == {} and thin.per_hour is None
