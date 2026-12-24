"""Read-only API over the stored totals."""

import os
from datetime import datetime

import psycopg
from fastapi import FastAPI, HTTPException, Query
from psycopg.rows import dict_row
from pydantic import BaseModel

from highway.api.stream import router

app = FastAPI(title="Highway monitor")
app.include_router(router)
FULL_ENOUGH = 0.5  # an hour counted for less than half its length is too thin to compare


class CameraOut(BaseModel):
    id: str
    name: str
    lat: float
    lon: float
    route: str
    direction: str
    place: str
    county: str
    state: str
    note: str
    updated: datetime
    vehicles_24h: int
    trucks_24h: int
    hours_covered_24h: float


class HourOut(BaseModel):
    hour: datetime
    minutes_covered: float
    totals: dict[str, int]  # by vehicle
    directions: dict[str, int]
    per_hour: float | None  # scaled to a full hour; null when coverage is too thin


def query(sql: str, args: tuple = ()) -> list[dict]:
    try:
        with psycopg.connect(os.environ["DATABASE_URL"], connect_timeout=3, row_factory=dict_row) as db:
            return db.execute(sql, args).fetchall()
    except psycopg.Error as e:
        raise HTTPException(503, "database not available") from e


@app.get("/health")
def health() -> dict:
    query("SELECT 1")
    return {"status": "ok"}


@app.get("/cameras")
def cameras() -> list[CameraOut]:
    return query("""
        SELECT c.*, COALESCE(h.n, 0) AS vehicles_24h, COALESCE(h.trucks, 0) AS trucks_24h,
               COALESCE(v.s, 0) / 3600 AS hours_covered_24h
        FROM camera c
        LEFT JOIN (SELECT camera_id, sum(total) n, sum(total) FILTER (WHERE vehicle = 'truck') trucks FROM hourly
                   WHERE hour > now() - interval '24 hours' GROUP BY 1) h ON h.camera_id = c.id
        LEFT JOIN (SELECT camera_id, sum(seconds) s FROM coverage
                   WHERE hour > now() - interval '24 hours' GROUP BY 1) v ON v.camera_id = c.id
        ORDER BY c.name""")


@app.get("/cameras/{camera_id}/hours")
def hours(camera_id: str, last: int = Query(48, ge=1, le=24 * 31)) -> list[HourOut]:
    if not query("SELECT 1 FROM camera WHERE id = %s", (camera_id,)):
        raise HTTPException(404, "no such camera")
    rows = query(
        """SELECT v.hour, v.seconds, h.vehicle, h.direction, h.total FROM coverage v
           LEFT JOIN hourly h USING (camera_id, hour)
           WHERE v.camera_id = %s AND v.hour > now() - make_interval(hours => %s) ORDER BY v.hour""",
        (camera_id, last),
    )
    out: dict[datetime, HourOut] = {}
    for r in rows:
        o = out.setdefault(
            r["hour"],
            HourOut(
                hour=r["hour"], minutes_covered=round(r["seconds"] / 60, 1), totals={}, directions={}, per_hour=None
            ),
        )
        if r["vehicle"]:
            o.totals[r["vehicle"]] = o.totals.get(r["vehicle"], 0) + r["total"]
            o.directions[r["direction"]] = o.directions.get(r["direction"], 0) + r["total"]
    for o in out.values():
        if o.minutes_covered >= 60 * FULL_ENOUGH:
            o.per_hour = round(sum(o.totals.values()) * 60 / o.minutes_covered)
    return list(out.values())
