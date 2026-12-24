# Highway monitor: plan

Status: stopped 2026-12-24 after step 4, by choice. Fixed public cameras limit the angle, resolution and testing. Step 5 was not started.

## What it does

Shows what kind of traffic passes each camera, and when: cars, trucks, buses and motorcycles, by direction and hour, on a map. It needs no human setup or review once started.

| Step | Automatic behaviour |
|---|---|
| Choose cameras | Tests the feed; keeps ones that work, are sharp, fast enough and busy, at least 15 km apart |
| Find the road | Learns it from where vehicles keep moving; signs and parked cars are ignored |
| Place the counting line | Where most vehicles cross and look largest, away from the picture's edges |
| Camera drops | Reconnects, waiting longer each time |
| Camera is turned | Notices the new view and learns again |
| Not enough evidence | Reports "not sure" instead of a count |
| Check accuracy | Compares with nearby Caltrans road sensors (PeMS open files) |

No number plates, no faces, no identification. Frames are processed in memory; only totals are stored.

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

## Speed (last, approximate)

Estimate the scale from the typical width of a car at each height in the picture, then distance over the video's own time. Shown as an estimate, or as normal, slow or stopped. Checked against road sensors.

## Services

Four containers: detector, PostgreSQL, API (FastAPI) and dashboard (React). On AWS: ECS with a GPU instance, RDS, ECS Fargate, and S3 with CloudFront. Cost here is $0; Terraform is checked with mock-provider tests, with no account. Describe it as "AWS-ready", never "deployed on AWS".

## Steps

1. One camera: detect, track, count. **Built 2026-12-23**
2. Self-setup and several cameras at once. **Built 2026-12-23, tested at night only**
3. Hourly totals in PostgreSQL and the API. **Built 2026-12-23.** Daylight check still to do.
4. Map dashboard and replay. **Built 2026-12-24.** Replay week: 14 to 20 October 2019.
5. Approximate speed, AWS Terraform tests. **Not built.** Docker, CI and README are done.

## Road sensor data and replay (user's idea, 2026-12-24)

Caltrans' road sensors (PeMS) publish 5-minute counts and speeds as open files, no account needed. Checked 2026-12-24:

- Files arrived almost 4 hours late, and only 2 to 5 recent ones per district are kept (2.6 MB in total).
- Their station location file is empty. LargeST (CC BY-NC 4.0) lists the location of 8,600 sensors under the same IDs, which covers 8,058 of the 19,909 stations in tonight's files. All five cameras have a reporting sensor within 0.03 to 0.84 km.
- LargeST also has 5-minute counts (no speeds) for 2017 to 2021, one 7.2 GB file per year.

Use: replay a past period as if it were live, with an adjustable clock, so the dashboard, slowdown alerts and load tests work without waiting for real traffic. The screen must always say "replay" and show the original date. The same sensors check the camera counts automatically. Data is never committed.

## Later idea: traffic disruption (from the pothole question)

Flag places where vehicles repeatedly slow down or swerve, then look for a reason in Caltrans' live lane-closure feed. Unexplained spots are worth inspecting. The cameras are too far away to see a pothole or its type; that would need close-up video.

## Risks

- Night, rain and low-resolution cameras will be less accurate. Start in daylight and report results by condition.
- Distant vehicles are only a few pixels wide; limit each camera to a useful area.
- PyTorch on the AMD GPU inside Docker is untested. Fallback: run the detector natively on Windows.
- Accidental wrong-way alerts from tracking mistakes; require several seconds of agreement.

## Considered: brand, model, year and price range

Not on these cameras. In a survey of 44 working cameras (217 vehicles, night) the median vehicle was 38 pixels wide and 2.8% were 200 pixels or wider. It would need close-up footage, a dataset whose licence allows it, and a person with strong car knowledge to check labels. If added later: the model suggests, the expert confirms, and only area totals in broad price bands are kept, never individual vehicles.
