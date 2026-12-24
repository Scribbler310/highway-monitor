"""Replay over WebSocket. Each viewer gets their own clock, so any number of API copies can run side by side."""

import asyncio
import base64
import contextlib
import os
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field, ValidationError

from highway.replay import MISSING, DropDetector, Week

router = APIRouter(prefix="/replay")


@lru_cache(1)
def week() -> Week:
    return Week.load(Path(os.environ.get("REPLAY_FILE", "data/replay/week.npz")))


@lru_cache(1)
def neighbours() -> list:
    return DropDetector(week()).near  # slow part, the same for everyone


def detector() -> DropDetector:
    return DropDetector(week(), near=neighbours())


@router.get("/info")
def info() -> dict:
    try:
        w = week()
    except FileNotFoundError as e:
        raise HTTPException(503, "no replay week prepared; run scripts/cut_week.py") from e
    return {
        "start": w.when(0).isoformat(),
        "end": w.when(len(w) - 1).isoformat(),
        "sensors": {
            "id": w.ids.tolist(),
            "lat": w.lat.round(5).tolist(),
            "lon": w.lon.round(5).tolist(),
            "road": w.road.tolist(),
        },
    }


class Control(BaseModel):
    seek: datetime | None = None
    speed: int | None = Field(None, ge=1, le=3000)  # times faster than real life
    paused: bool | None = None


def snapshot(w: Week, d: DropDetector, tick: int) -> dict:
    pct, flow = w.percent(tick), w.flow[tick]
    ok = flow != MISSING
    return {
        "time": w.when(tick).isoformat(),
        "percent": base64.b64encode(pct.tobytes()).decode(),
        "reporting": int(ok.sum()),
        "vehicles": int(flow[ok].sum()),
        "alerts": [
            {
                "id": a.id,
                "road": a.road,
                "lat": round(a.lat, 4),
                "lon": round(a.lon, 4),
                "percent": a.percent,
                "started": a.started.isoformat(),
                "sensors": len(a.sensors),
            }
            for a in sorted(d.open.values(), key=lambda a: -len(a.sensors))
        ],
    }


@router.websocket("/live")
async def live(ws: WebSocket) -> None:
    await ws.accept()
    try:
        w = week()
    except FileNotFoundError:
        await ws.close(1011, "no replay week prepared")
        return
    d, tick, speed, paused = detector(), 0, 300, False
    inbox: asyncio.Queue[str] = asyncio.Queue()

    async def listen() -> None:
        while True:
            await inbox.put(await ws.receive_text())

    listener = asyncio.create_task(listen())
    try:
        d.update(0)
        await ws.send_json(snapshot(w, d, 0))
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
                d.jump(tick)
            else:
                getter.cancel()
                if listener.done():
                    break
                tick = (tick + 1) % len(w)
                if tick == 0:
                    d.jump(0)
            d.update(tick)
            await ws.send_json(snapshot(w, d, tick))
    except WebSocketDisconnect:
        pass
    finally:
        listener.cancel()
        with contextlib.suppress(asyncio.CancelledError, WebSocketDisconnect, RuntimeError):
            await listener
