"""Replay over WebSocket. Each viewer gets their own clock, so any number of API copies can run side by side."""

import asyncio
import base64
import contextlib
import os
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import numpy as np
from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, ValidationError

from highway.replay import MISSING, Alert, DropDetector, Week

router = APIRouter(prefix="/replay")


@lru_cache(1)
def week() -> Week:
    return Week.load(Path(os.environ.get("REPLAY_FILE", "data/replay/week.npz")))


def loaded() -> Week:
    try:
        return week()
    except FileNotFoundError as e:
        raise HTTPException(503, "no replay week prepared; run scripts/cut_week.py") from e


def as_dict(a: Alert) -> dict:
    return {
        "id": a.id,
        "road": a.road,
        "lat": round(a.lat, 4),
        "lon": round(a.lon, 4),
        "percent": a.percent,
        "started": a.started.isoformat(),
        "ended": a.ended.isoformat() if a.ended else None,
        "sensors": len(a.sensors),
    }


class Moment(NamedTuple):
    alerts: list[dict]
    failed: list[str]


@lru_cache(1)
def timeline() -> tuple[list[Moment], list[dict]]:
    """What the detector reported at every moment, and the finished alerts. It reads the week in order, so nothing
    shown at a moment depends on what came later. The result is the same for every viewer, so it runs once."""
    d, seen, moments = DropDetector(loaded()), {}, []
    for tick in range(len(d.week)):
        seen.update((a.id, a) for a in d.update(tick))
        alerts = sorted(d.open.values(), key=lambda a: -len(a.sensors))
        moments.append(Moment([as_dict(a) for a in alerts], d.failed))
    kept = sorted((a for a in seen.values() if not a.merged), key=lambda a: -len(a.sensors))
    return moments, [as_dict(a) for a in kept]


@router.get("/info")
def info() -> dict:
    w = loaded()
    both = (w.flow != MISSING) & (w.usual != MISSING)  # the same sensors on both sides, so the totals compare
    return {
        "start": w.when(0).isoformat(),
        "end": w.when(len(w) - 1).isoformat(),
        "sensors": {
            "id": w.ids.tolist(),
            "lat": w.lat.round(5).tolist(),
            "lon": w.lon.round(5).tolist(),
            "road": w.road.tolist(),
        },
        "total": np.where(both, w.flow, 0).sum(1, dtype=int).tolist(),
        "usual": np.where(both, w.usual, 0).sum(1, dtype=int).tolist(),
    }


@router.get("/drops")
def drops(limit: int = Query(12, ge=1, le=100)) -> list[dict]:
    """The widest drops of the whole week, found by the same detector that runs during the replay."""
    return timeline()[1][:limit]


@router.get("/sensors/{sensor_id}/day")
def day(sensor_id: str, on: date) -> dict:
    w = loaded()
    found = np.flatnonzero(w.ids == sensor_id)
    first = datetime.combine(on, datetime.min.time())
    if not len(found) or not w.when(0) <= first < w.when(len(w)):
        raise HTTPException(404, "no such sensor or day in this replay")
    span = slice(w.tick_of(first), w.tick_of(first) + timedelta(days=1) // timedelta(minutes=5))

    def values(x: np.ndarray) -> list[int | None]:
        return [None if v == MISSING else int(v) for v in x[span, found[0]]]

    return {"flow": values(w.flow), "usual": values(w.usual)}


class Control(BaseModel):
    seek: datetime | None = None
    speed: int | None = Field(None, ge=1, le=3000)  # times faster than real life
    paused: bool | None = None


def snapshot(w: Week, tick: int) -> dict:
    pct, flow, now = w.percent(tick), w.flow[tick], timeline()[0][tick]
    bad = np.isin(w.district, now.failed)
    pct[bad] = 255
    ok = (flow != MISSING) & ~bad
    both = ok & (w.usual[tick] != MISSING)
    return {
        "time": w.when(tick).isoformat(),
        "percent": base64.b64encode(pct.tobytes()).decode(),
        "reporting": int(ok.sum()),
        "traffic": round(100 * int(flow[both].sum()) / max(1, int(w.usual[tick][both].sum()))),
        "alerts": now.alerts,
        "failed": now.failed,
    }


@router.websocket("/live")
async def live(ws: WebSocket) -> None:
    await ws.accept()
    try:
        w = week()
        await asyncio.to_thread(timeline)
    except FileNotFoundError:
        await ws.close(1011, "no replay week prepared")
        return
    tick, speed, paused = 0, 300, False
    inbox: asyncio.Queue[str] = asyncio.Queue()

    async def listen() -> None:
        while True:
            await inbox.put(await ws.receive_text())

    listener = asyncio.create_task(listen())
    try:
        await ws.send_json(snapshot(w, 0))
        while not listener.done():
            wait = None if paused else 300 / speed
            getter = asyncio.create_task(inbox.get())
            done, _ = await asyncio.wait({getter, listener}, timeout=wait, return_when=asyncio.FIRST_COMPLETED)
            if getter in done:
                try:
                    c = Control.model_validate_json(getter.result())
                except ValidationError:
                    await ws.send_json({"error": "bad control message"})
                    continue
                speed = c.speed or speed
                paused = paused if c.paused is None else c.paused
                if c.seek is None:
                    continue
                tick = w.tick_of(c.seek.replace(tzinfo=None))
            else:
                getter.cancel()
                if listener.done():
                    break
                tick = (tick + 1) % len(w)
            await ws.send_json(snapshot(w, tick))
    except WebSocketDisconnect:
        pass
    finally:
        listener.cancel()
        with contextlib.suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
            await listener
