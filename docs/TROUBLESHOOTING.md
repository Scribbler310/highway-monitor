# Troubleshooting

| # | Problem | How found | Cause | Fix |
|---|---|---|---|---|
| T1 | `supervision` has no `ByteTrack` | First live run crashed | Version 0.34 no longer includes trackers | Use `ByteTrackTracker` from the `trackers` package |
| T2 | Two OpenCV packages installed | `trackers` listed `opencv-python` as a requirement next to our headless one | Both write the same `cv2` folder | Keep only `opencv-python` |
| T3 | Counter crashed: "numpy boolean subtract" | Live run; the tests had passed | Tests used plain numbers, detections are numpy values | Convert to `int`; the test now uses numpy values |
| T4 | 1920x1080 camera stayed 0.5 s behind | Frame-to-result time was 496 ms against 23 ms on 1280x720 | The reader dropped just enough to stay at the lag limit, and drawing the clip took time | Drop until fully caught up; `--no-clip` measures processing alone |
| T5 | Road sign tracked as a bus | Looking at saved frames | Night glare on a large sign | `--road` area; objects outside are ignored |
| T6 | 16 of 60 sampled cameras gave no video | Camera survey | Listed as in service, but the stream is missing or slow | Skipped; reconnecting comes in phase 3 |
| T7 | Choosing cameras took over a minute and the run hit its time limit | Timed each stage | Dead cameras were retried until an 8 s timeout; working ones answer in 2.4 s | Check the address first and wait 5 s at most; the choice is saved for later runs |
| T8 | Counting line at the very bottom of one picture | Looking at result pictures | The search went to 95% of the height, where vehicles are half out of view | Search only 15% to 85% |
| T9 | One chosen camera processed 3.7 frames/s | Run report | Its video looked too slow to track; not measured further | Cameras under 9 frames/s are no longer chosen |
| T10 | San Francisco counted for only 8 s of a 72 s run | Coverage column, then event log | The stream was still connecting; it streams without gaps on its own | None needed: the time is recorded as not covered. Per-camera events are now logged |
| T11 | PeMS station file is 0 bytes | Downloading it | Empty on Caltrans' server since 2026-12-23 04:02 | Sensor locations from LargeST, matched by station ID |
| T12 | One closure listed as several drops | Looking at the I-80 closure on the map | Sensor groups that met later were never joined; the first fix skipped sensors already in an alert | Join alerts that share neighbours; keep the earliest start |
| T13 | 154 false drops on 17 October, 1:00 to 5:20 AM | Many Bay Area roads "closed" in the same minute | The district's readings froze, some at their last value and some at zero | Over 30% of a district dropping at once is a data failure. The peak was 87%; in the rest of the week, at most 10% |
| T14 | The T13 rule first fired for only 25 minutes | Printing when it was active on the real week | Zeros were left out of the share | Count zeros; the test now includes sensors frozen at zero |
| T15 | Joining the replay late gave a closure a wrong start time | Reading the code | Only the two hours before were replayed | The detector reads the whole week in order once, and all viewers share the result |
| T16 | "Vehicles, last 5 min" was wrong | Looking at the screen: 3 million in 5 minutes | One vehicle passes many sensors | Show traffic compared with usual instead |
| T17 | Dashboard build failed on GitHub but worked locally | The first CI run | The `*.ts` ignore rule for video segments also hid `web/src/api.ts` and `web/vite.config.ts` | Allow `.ts` under `web/` |

Open: oncoming traffic is undercounted at night because of headlight glare. The San Francisco camera delivered video for only part of the test. One object was counted as a person on SR-4, probably wrongly. Some dark vehicles are missed at night, and one vehicle was counted "toward" on a one-way road.
