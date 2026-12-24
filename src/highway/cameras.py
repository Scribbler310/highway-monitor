"""Caltrans camera list: one record per camera, with its location and live video address."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import httpx

FEED = "https://cwwp2.dot.ca.gov/data/d{d}/cctv/cctvStatusD{d:02d}.json"
DISTRICTS = range(1, 13)


@dataclass(frozen=True)
class Camera:
    id: str
    name: str
    lat: float
    lon: float
    route: str
    direction: str  # side of the road the camera is on, as Caltrans reports it; may be empty
    place: str
    county: str
    stream: str
    image: str


def parse(district: int, payload: dict) -> list[Camera]:
    """In-service cameras that list a live stream and usable coordinates."""
    out = []
    for item in payload["data"]:
        c = item["cctv"]
        loc, img = c["location"], c["imageData"]
        stream = img["streamingVideoURL"]
        if c["inService"] != "true" or not stream.startswith("http"):
            continue
        try:
            lat, lon = float(loc["latitude"]), float(loc["longitude"])
        except ValueError:
            continue
        # The stream name is stable; the feed's own index can shift when cameras are added.
        slug = stream.split("/")[-2].removesuffix(".stream")
        out.append(
            Camera(
                f"d{district}-{slug}",
                loc["locationName"],
                lat,
                lon,
                loc["route"],
                loc["direction"],
                loc["nearbyPlace"],
                loc["county"],
                stream,
                img["static"]["currentImageURL"],
            )
        )
    return out


def fetch(districts=DISTRICTS) -> list[Camera]:
    with httpx.Client(timeout=20) as http, ThreadPoolExecutor(4) as pool:

        def one(d: int) -> list[Camera]:
            r = http.get(FEED.format(d=d))
            r.raise_for_status()
            return parse(d, r.json())

        return [c for cams in pool.map(one, districts) for c in cams]


def write_geojson(cams: list[Camera], path: Path) -> None:
    feats = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [c.lon, c.lat]},
            "properties": {k: v for k, v in c.__dict__.items() if k not in ("lat", "lon")},
        }
        for c in cams
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"type": "FeatureCollection", "features": feats}), encoding="utf-8")
