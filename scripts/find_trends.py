"""Weekend, holiday and commute patterns in the 2019 counts. Normal means the sensor's median Monday to Thursday."""

import csv
from datetime import date, timedelta
from pathlib import Path

import h5py
import numpy as np

CACHE = Path("data/largest/hourly_2019.npz")
if not CACHE.exists():
    with h5py.File("data/largest/ca_his_raw_2019.h5") as h:
        ids, v = [i.decode() for i in h["t/axis0"][:]], h["t/block0_values"]
        hr, fr = np.empty((365, 24, len(ids)), np.float32), np.empty((365, len(ids)), np.float32)
        for d in range(365):
            x = np.nan_to_num(v[d * 288 : (d + 1) * 288])
            fr[d], hr[d] = (x > 0).mean(0), x.reshape(24, 12, -1).sum(1)
    np.savez(CACHE, hr=hr, fr=fr, ids=ids)
z = np.load(CACHE)
hr, fr = z["hr"], z["fr"]
meta = {r["ID"]: r for r in csv.DictReader(open("data/largest/ca_meta.csv", encoding="utf-8"))}
place = np.array([f"{meta[i]['Fwy']} {meta[i]['County']}" for i in z["ids"]])
days = [date(2019, 1, 1) + timedelta(d) for d in range(365)]
dow = np.array([d.weekday() for d in days])

day = hr.sum(1)
day[fr < 0.75] = np.nan  # a sensor silent for over a quarter of the day would look like less traffic
ratio = day / np.nanmedian(day[dow < 4], 0)
good = (~np.isnan(day)).mean(0) > 0.8
rows = []
for p in np.unique(place):
    k = good & (place == p)
    if k.sum() >= 4:
        x = np.nanmedian(ratio[:, k], 1)
        rows.append((p, int(k.sum()), np.nanmedian(x[dow == 4]), np.nanmedian(x[dow == 6]), x))
print("Weekend roads: sensors, Friday, Sunday, busiest days")
for p, n, fri, sun, x in sorted(rows, key=lambda r: -max(r[2], r[3]))[:12]:
    top = ", ".join(f"{days[i]:%a %b %d} {x[i]:.2f}" for i in np.argsort(-np.nan_to_num(x))[:4])
    print(f"  {p:22} {n:3}  {fri:.2f}  {sun:.2f}  {top}")

typical = np.median(hr[(dow >= 1) & (dow <= 3)], 0)
am, pm = typical[6:9].sum(0), typical[16:19].sum(0)
rows = []
for p in np.unique(place):
    k = (place == p) & (typical.sum(0) > 20000)
    if k.sum() >= 8:
        rows.append((float(np.median(am[k] / pm[k])), p, int(k.sum())))
rows.sort()
print("\nCommute roads: vehicles 6 to 9 AM for each one at 4 to 7 PM, Tuesday to Thursday")
for r, p, n in rows[-6:][::-1] + rows[:6]:
    print(f"  {p:22} {n:3}  {r:.2f}")
