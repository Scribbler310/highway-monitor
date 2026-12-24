"""Hourly totals in PostgreSQL. Totals build up in memory and are added in one transaction, so a database
outage delays them without losing or doubling them. A crash of the monitor itself loses at most one interval."""

from collections import Counter
from datetime import UTC, datetime

import psycopg

from highway.cameras import Camera

SCHEMA = """
CREATE TABLE IF NOT EXISTS camera (
    id text PRIMARY KEY, name text NOT NULL, lat double precision NOT NULL, lon double precision NOT NULL,
    route text NOT NULL, direction text NOT NULL, place text NOT NULL, county text NOT NULL,
    state text NOT NULL DEFAULT 'starting', note text NOT NULL DEFAULT '', updated timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS hourly (
    camera_id text REFERENCES camera, hour timestamptz, vehicle text, direction text, total integer NOT NULL,
    PRIMARY KEY (camera_id, hour, vehicle, direction)
);
-- How long each camera was really counting in that hour. Without it, a dead camera looks like an empty road.
CREATE TABLE IF NOT EXISTS coverage (
    camera_id text REFERENCES camera, hour timestamptz, seconds real NOT NULL,
    PRIMARY KEY (camera_id, hour)
);
"""
VEHICLES = {"car": "car", "truck": "truck", "bus": "bus", "motorbike": "motorcycle", "motorcycle": "motorcycle"}


def hour_of(t: datetime) -> datetime:
    return t.replace(minute=0, second=0, microsecond=0)


class Store:
    def __init__(self, url: str):
        self.url = url
        self.counts: Counter = Counter()
        self.seconds: Counter = Counter()
        self.states: dict[str, tuple[str, str]] = {}
        self.failures = 0

    def setup(self, cams: list[Camera]) -> None:
        with psycopg.connect(self.url, connect_timeout=5) as db:
            db.execute("SELECT pg_advisory_xact_lock(1)")  # two services may start together
            db.execute(SCHEMA)
            for c in cams:
                db.execute(
                    "INSERT INTO camera (id, name, lat, lon, route, direction, place, county)"
                    " VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name,"
                    " lat = EXCLUDED.lat, lon = EXCLUDED.lon, state = 'starting', updated = now()",
                    (c.id, c.name, c.lat, c.lon, c.route, c.direction, c.place, c.county),
                )

    def count(self, camera: str, vehicle: str, direction: str, now: datetime | None = None) -> None:
        if vehicle in VEHICLES:  # people and animals are not traffic
            self.counts[camera, hour_of(now or datetime.now(UTC)), VEHICLES[vehicle], direction] += 1

    def covered(self, camera: str, seconds: float, now: datetime | None = None) -> None:
        self.seconds[camera, hour_of(now or datetime.now(UTC))] += seconds

    def state(self, camera: str, state: str, note: str = "") -> None:
        self.states[camera] = (state, note)

    def flush(self) -> bool:
        """Write what has built up. On failure everything stays in memory for the next try."""
        try:
            with psycopg.connect(self.url, connect_timeout=3) as db, db.cursor() as cur:
                if self.counts:
                    cur.executemany(
                        "INSERT INTO hourly VALUES (%s, %s, %s, %s, %s)"
                        " ON CONFLICT (camera_id, hour, vehicle, direction)"
                        " DO UPDATE SET total = hourly.total + EXCLUDED.total",
                        [(*k, n) for k, n in self.counts.items()],
                    )
                if self.seconds:
                    cur.executemany(
                        "INSERT INTO coverage VALUES (%s, %s, %s) ON CONFLICT (camera_id, hour)"
                        " DO UPDATE SET seconds = coverage.seconds + EXCLUDED.seconds",
                        [(*k, s) for k, s in self.seconds.items()],
                    )
                for cam, (state, note) in self.states.items():
                    cur.execute(
                        "UPDATE camera SET state = %s, note = %s, updated = now() WHERE id = %s", (state, note, cam)
                    )
        except psycopg.Error:
            self.failures += 1
            return False
        self.counts.clear()
        self.seconds.clear()
        return True
