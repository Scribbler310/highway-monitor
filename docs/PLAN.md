# Highway monitor: plan

Status: phase 1 built 2026-12-23, awaiting a daylight check.

## What it does

Reads several live highway cameras at once. For each one it detects and tracks every vehicle, estimates its speed, and turns that into live traffic information and alerts on a dashboard.

| Feature | How |
|---|---|
| Multi-object detection | Cars, trucks, buses, motorcycles, plus people and animals on the road, from a ready-made model |
| Tracking | Each vehicle keeps one ID while it is in view |
| Counts | By type, direction and lane, when a track crosses a line |
| Speed | Track position mapped to metres on the road, over the video's own timestamps |
| Stopped vehicle alert | A track that stays still in a lane or shoulder |
| Slowdown alert | Average speed falls well below normal for that camera |
| Wrong-way alert | A track moving against its lane's direction |
| Person on road alert | A person inside the road area |

No number plates, no faces, no identification. Frames are processed in memory; only counts, speeds and alerts are stored.

## Video source

Caltrans CCTV feed (cwwp2.dot.ca.gov): no key, no charge. Measured 2026-12-23, 24 cameras sampled:

- 14 streams worked, 10 returned 404. Cameras dropping out is normal and must be handled.
- Working streams ran at 10 to 60 frames/s, from 352x240 to 1920x1080. Four were 1280 pixels wide or more.
- Video arrives in segments with a few in the playlist, so the picture is some seconds behind the road. Phase 1 measures how much.

Use a few cameras at a time. The conditions of use call site information generally public domain but do not mention camera video, so ask Caltrans before publishing clips. Repeatable tests use a road video recorded by the user.

## What "real time" means here

- Processing keeps up with the feed: no growing backlog.
- Target: under 1 second from a frame reaching us to its result on the dashboard. The camera feed's own delay is reported separately.
- When the GPU falls behind, old frames are dropped rather than queued.

## Speed

1. Pick four points on the road with known spacing (lane widths, dashed lane markings) to map pixels to metres.
2. Take the track's ground position over about a second, smooth it, divide distance by time.
3. Report a speed only when the track is long enough and inside the calibrated area.

Checks:
- User-recorded video of a car passing at a known speed.
- Average speed by camera against the nearest Caltrans road sensor (PeMS, free account, 5-minute averages).

Limits: highway cameras can be turned, which breaks the calibration. Detect a changed view and stop reporting speed until it is recalibrated. Speeds are estimates for traffic flow, not enforcement.

## Services

| Service | Job | Local (Docker) | On AWS |
|---|---|---|---|
| Reader and detector | Decode, detect, track, speed | Python, PyAV, PyTorch, OpenCV; AMD GPU | ECS on GPU instances |
| Queue | Vehicle and camera events | ElasticMQ (SQS API) | SQS |
| Worker | Totals, averages, alerts | Python, Redis | ECS Fargate, ElastiCache |
| Database | Counts, speeds, alerts | PostgreSQL | RDS |
| API | History and live updates | FastAPI, WebSockets | ECS Fargate, load balancer |
| Dashboard | Map, live boxes and speeds, alerts | React | S3, CloudFront |
| Monitoring | Frames/s, delay, dropped frames | Prometheus, Grafana | Managed Prometheus and Grafana |

Cost is $0. Terraform for the AWS column is checked with `terraform validate` and mock-provider tests, with no account. Describe it as "AWS-ready", never "deployed on AWS".

## Phases (stop for review after each)

1. **One camera.** Detect, track, count and draw boxes on one live daytime stream. Measure GPU speed natively and in Docker, and choose one.
2. **Speed.** Calibration, speed per vehicle, the two checks above, changed-view detection.
3. **Many cameras.** Queue, worker, database, alerts, reconnecting, dropped frames. Find how many cameras one GPU can handle.
4. **Dashboard.** Map, live view, speeds, alerts, history.
5. **Release.** CI, Terraform tests, AWS cost estimate, README, demo, website card.

## Risks

- Night, rain and low-resolution cameras will be less accurate. Start in daylight and report results by condition.
- Distant vehicles are only a few pixels wide; limit each camera to a useful area.
- PyTorch on the AMD GPU inside Docker is untested. Fallback: run the detector natively on Windows.
- Accidental wrong-way alerts from tracking mistakes; require several seconds of agreement.

## Considered: brand, model, year and price range

Not on these cameras. In a survey of 44 working cameras (217 vehicles, night) the median vehicle was 38 pixels wide and 2.8% were 200 pixels or wider. It would need close-up footage, a dataset whose licence allows it, and a person with strong car knowledge to check labels. If added later: the model suggests, the expert confirms, and only area totals in broad price bands are kept, never individual vehicles.
