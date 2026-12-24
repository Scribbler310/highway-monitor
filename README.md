# highway-monitor

Reads live California highway cameras and detects, tracks and counts vehicles in real time. A map dashboard shows the cameras and replays a week of statewide road sensor data, flagging sudden traffic drops.

**Stack:** PyTorch (ROCm), D-FINE, ByteTrack, FastAPI, WebSockets, PostgreSQL, React, TypeScript, Leaflet, nginx, Docker Compose.

**Status:** complete as a working prototype, December 2026. The cameras were tested live, at night only, and their counts were never compared with a manual count. Speed estimation, planned at first, was not built. Runs locally at no cost.

## What works

- **Camera list with locations:** 2,202 cameras with live video, each with coordinates, route, direction, county and nearest place, saved as a map file (`data/cameras.geojson`).
- **Live reader:** plays each stream at its own pace and drops frames when processing falls behind, so no delay builds up.
- **Detection and tracking:** D-FINE small on an AMD RX 9070 XT, then ByteTrack.
- **Counting:** each vehicle once, by type and direction, with an optional road area to ignore signs and parked cars.
- **Self-setup:** picks its own cameras, learns each road in about 30 seconds, places the counting line, reconnects, and relearns if a camera is turned. Reconnecting and turned cameras are covered by tests, not yet seen live.
- **Five cameras together:** results 27 to 31 ms after a frame is due (p50), at 5.9 to 9.8 processed frames/s each.
- **Dashboard:** live picture, status and hourly totals for each camera. Hours watched for under 30 minutes are marked instead of being scaled up.
- **Replay:** 8,600 road sensors, 14 to 20 October 2019, from real time to 50 minutes per second. The screen always says it is a replay and shows the original date.
- **Traffic drops:** neighbouring sensors on the same road below half of usual for 15 minutes. When over 30% of a district drops at once, the app reports faulty data instead of closures.

### Checked against a real event

On 15 October 2019 a fuel tank fire closed I-80 near Crockett in both directions. [News reports](https://www.kqed.org/news/11780224/shelter-in-place-order-issued-for-rodeo-crockett-following-fire-at-nustar-energy-facility) give a closure from before 3 PM to between 9:30 and 9:45 PM. The replay flags both directions from 3:00 and 3:05 PM until 10:50 and 10:10 PM, the widest drops of that week. It ends later because an alert closes only when its last sensor is back above half of usual.

This is one event. How many of the week's other 426 drops match a real cause has not been checked.

| Measured live, night, no drawing | 1280x720, 25 frames/s | 1920x1080, 30 frames/s |
|---|---|---|
| Dropped frames | 0 of 468 | 0 of 565 |
| Frame due to result, p50 / p95 | 22 / 33 ms | 22 / 34 ms |

The detector alone reaches 279 frames/s in batches of 8. Not included: the camera feed's own delay, which is several seconds.

### Trends in older data

`scripts/find_trends.py` reads vehicle counts for all of 2019. `scripts/find_jams.py` finds where jams regularly begin, using speeds from 325 Bay Area sensors, January to June 2017. A jam's start is a slow sensor with traffic at least 20 mph faster within 3 miles ahead.

- **Weekend travel:** on I-80 in Nevada County, near Lake Tahoe, eastbound traffic is 63% above a normal weekday on Fridays, and westbound 62% above on Sundays. It peaked at 2.35 times normal eastbound on 30 August and 2.47 westbound on Labor Day. Five sensors each way.
- **Jam starts:** on US 101 south in San Jose, a jam began at De La Cruz Blvd on 99% of 126 working days, usually from 2 PM. The region's transport agency lists the [same stretch](https://mtc.ca.gov/sites/default/files/top_10_congestion_locations-2017.pdf) among its ten most congested of 2017.

Limits: counts show that traffic rose, not why. The speed data has no gaps at all, so missing readings were probably filled in before publication. A start is only as exact as the distance between sensors.

## Run

The dashboard, API and database run in Docker; the detector runs on Windows to use the AMD GPU.

```bash
bash scripts/make-env.sh                              # once: random database password in .env
PYTHONPATH=src python scripts/cut_week.py 2019-10-14  # once: needs the LargeST 2019 file in data/largest
docker compose up -d --build                          # http://localhost:8090
set -a; . ./.env; set +a
PYTHONPATH=src .venv/Scripts/python scripts/monitor.py   # live cameras, until stopped
```

Other tools:

```bash
export PYTHONPATH=src
.venv/Scripts/python scripts/survey.py 60                        # which cameras work and how large vehicles look
.venv/Scripts/python scripts/run_camera.py d12-NB57Orangethorpe  # annotated clip in runs/ (never committed)
.venv/Scripts/python scripts/run_auto.py --seconds 60               # hands-off, five cameras; pictures in runs/auto
.venv/Scripts/python scripts/bench.py
.venv/Scripts/python -m pytest -q
```

Video source: Caltrans CCTV feed. Sensor counts: Caltrans PeMS, prepared by [LargeST](https://github.com/liuxu77/LargeST) (CC BY-NC 4.0, non-commercial; not included here). Speeds: [PEMS-BAY](https://zenodo.org/records/5146275) (CC BY 4.0). Map: OpenStreetMap contributors. Model: [D-FINE small](https://huggingface.co/ustc-community/dfine-small-coco), Apache 2.0.

Code: MIT license. No camera footage or sensor data is included.
