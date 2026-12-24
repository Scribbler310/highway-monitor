"""Cuts one week out of a LargeST year file, with what is usual for each weekday and time, for the replay."""

import argparse
import csv
from datetime import datetime, timedelta
from pathlib import Path

import h5py
import numpy as np

from highway.replay import MISSING, DropDetector, Week

p = argparse.ArgumentParser()
p.add_argument("monday", nargs="+", help="first day, such as 2019-10-14; several only prints a comparison")
p.add_argument("--year-file", default="data/largest/ca_his_raw_2019.h5")
p.add_argument("--before", type=int, default=6, help="earlier weeks that define usual")
a = p.parse_args()
WEEK = 7 * 288

meta = {r["ID"]: r for r in csv.DictReader(open("data/largest/ca_meta.csv", encoding="utf-8"))}
with h5py.File(a.year_file) as h:
    ids = [i.decode() for i in h["t/axis0"][:]]
    first = datetime(2019, 1, 1)
    assert np.datetime64(first) == h["t/axis1"][:1].astype("datetime64[ns]")[0]
    for day in a.monday:
        start = datetime.fromisoformat(day)
        assert start.weekday() == 0, "the replay week starts on a Monday"
        row = int((start - first) / timedelta(minutes=5))
        x = h["t/block0_values"][row - a.before * WEEK : row + WEEK].astype(np.float32)
        x = x.reshape(a.before + 1, WEEK, -1)
        with np.errstate(all="ignore"):
            usual = np.nanmedian(np.where(x[:-1] > 0, x[:-1], np.nan), axis=0)  # zeros are mostly dead sensors
        flow = x[-1]
        pack = lambda v: np.where(np.isnan(v), MISSING, np.clip(np.nan_to_num(v), 0, 5000)).astype(np.uint16)  # noqa: E731
        w = Week(
            np.array(ids),
            np.array([float(meta[i]["Lat"]) for i in ids]),
            np.array([float(meta[i]["Lng"]) for i in ids]),
            np.array([meta[i]["Fwy"] for i in ids]),
            start,
            pack(flow),
            pack(usual),
            np.array([meta[i]["District"] for i in ids]),
        )
        d = DropDetector(w)
        events = [e for t in range(WEEK) for e in d.update(t)]
        made = {e.id: e for e in events}.values()
        mins = [((e.ended or w.when(WEEK)) - e.started).seconds / 60 for e in made]
        big = sorted(made, key=lambda e: -len(e.sensors))[:3]
        print(
            day,
            f"missing {np.isnan(flow).mean():.1%} zero {(flow == 0).mean():.1%} alerts {len(mins)}",
            f"median {np.median(mins):.0f} min; largest",
            [(e.road, len(e.sensors), f"{e.percent}%", str(e.started)[5:16]) for e in big],
            flush=True,
        )
if len(a.monday) == 1:
    out = Path("data/replay/week.npz")
    out.parent.mkdir(parents=True, exist_ok=True)
    arrays = {k: getattr(w, k) for k in ("ids", "lat", "lon", "road", "district", "flow", "usual")}
    np.savez_compressed(out, start=start.isoformat(), **arrays)
    print(out, round(out.stat().st_size / 1e6, 1), "MB")
