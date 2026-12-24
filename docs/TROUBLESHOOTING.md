# Troubleshooting

| # | Problem | How found | Cause | Fix |
|---|---|---|---|---|
| T1 | `supervision` has no `ByteTrack` | First live run crashed | Version 0.34 no longer includes trackers | Use `ByteTrackTracker` from the `trackers` package |
| T2 | Two OpenCV packages installed | `trackers` listed `opencv-python` as a requirement next to our headless one | Both write the same `cv2` folder | Keep only `opencv-python` |
| T3 | Counter crashed: "numpy boolean subtract" | Live run; the tests had passed | Tests used plain numbers, detections are numpy values | Convert to `int`; the test now uses numpy values |
| T4 | 1920x1080 camera stayed 0.5 s behind | Frame-to-result time was 496 ms against 23 ms on 1280x720 | The reader dropped just enough to stay at the lag limit, and drawing the clip took time | Drop until fully caught up; `--no-clip` measures processing alone |
| T5 | Road sign tracked as a bus | Looking at saved frames | Night glare on a large sign | `--road` area; objects outside are ignored |
| T6 | 16 of 60 sampled cameras gave no video | Camera survey | Listed as in service, but the stream is missing or slow | Skipped; reconnecting comes in phase 3 |

Open: some dark vehicles are missed at night, and one vehicle was counted "toward" on a one-way road.
