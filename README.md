# highway-monitor

Reads live California highway cameras and detects, tracks and counts vehicles in real time.

**Status:** counts on five cameras at once with no manual setup. Tested at night on 2026-12-23; count accuracy has not been checked yet. Next: a daylight check, then hourly totals. See [docs/PLAN.md](docs/PLAN.md).

## What works

- **Camera list with locations:** 2,202 cameras with live video, each with coordinates, route, direction, county and nearest place, saved as a map file (`data/cameras.geojson`).
- **Live reader:** plays each stream at its own pace and drops frames when processing falls behind, so no delay builds up.
- **Detection and tracking:** D-FINE small on an AMD RX 9070 XT, then ByteTrack.
- **Counting:** each vehicle once, by type and direction, with an optional road area to ignore signs and parked cars.
- **Self-setup:** picks its own cameras, learns each road in about 30 seconds, places the counting line, reconnects, and relearns if a camera is turned. Reconnecting and turned cameras are covered by tests, not yet seen live.
- **Five cameras together:** results 27 to 31 ms after a frame is due (p50), at 5.9 to 9.8 processed frames/s each.

| Measured live, night, no drawing | 1280x720, 25 frames/s | 1920x1080, 30 frames/s |
|---|---|---|
| Dropped frames | 0 of 468 | 0 of 565 |
| Frame due to result, p50 / p95 | 22 / 33 ms | 22 / 34 ms |

The detector alone reaches 279 frames/s in batches of 8. Not included: the camera feed's own delay, which is several seconds.

## Run

```bash
export PYTHONPATH=src
.venv/Scripts/python scripts/survey.py 60                        # which cameras work and how large vehicles look
.venv/Scripts/python scripts/run_camera.py d12-NB57Orangethorpe  # annotated clip in runs/ (never committed)
.venv/Scripts/python scripts/run_auto.py --seconds 60               # hands-off, five cameras; pictures in runs/auto
.venv/Scripts/python scripts/bench.py
.venv/Scripts/python -m pytest -q
```

Video source: Caltrans CCTV feed. Model: [D-FINE small](https://huggingface.co/ustc-community/dfine-small-coco), Apache 2.0.
