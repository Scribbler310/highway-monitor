"""Lists where weekday jams regularly begin in the 2017 Bay Area speeds, and draws one road through the day."""

import csv
import json
from collections import defaultdict
from datetime import date
from pathlib import Path

import numpy as np

from highway.jams import jams, roads

HERE = Path("data/speeds")
HALVES = {"morning": (5, 11), "afternoon": (13, 21)}  # hours


def load():
    meta = {r["sensor_id"]: r for r in csv.DictReader(open(HERE / "PEMS-BAY-META.csv", encoding="utf-8"))}
    with open(HERE / "PEMS-BAY.csv", encoding="utf-8") as f:
        ids = next(f).rstrip().split(",")[1:]
        when, rows = [], []
        for line in f:
            t, rest = line.split(",", 1)
            when.append(t)
            rows.append(np.array([float(x or "nan") for x in rest.rstrip("\n").split(",")], np.float32))
    v = np.array(rows)
    v[v <= 0] = np.nan  # a stopped sensor, not a stopped road
    return ids, np.array(when, "datetime64[m]"), v, [meta[i] for i in ids]


ids, when, v, meta = load()
days = defaultdict(list)
for i, t in enumerate(when):
    days[t.astype("datetime64[D]").item()].append(i)
HOLIDAYS = {date(2017, 1, 2), date(2017, 1, 16), date(2017, 2, 20), date(2017, 5, 29)}
work = [d for d, i in sorted(days.items()) if len(i) == 288 and d.weekday() < 5 and d not in HOLIDAYS]
print(f"{when[0]} to {when[-1]}, {len(ids)} sensors, missing {np.isnan(v).mean():.2%}, {len(work)} full working days")

main = np.array([m["Type"] == "ML" for m in meta])
names = np.array([f"{m['Fwy']}-{m['Dir']}" if k else "" for m, k in zip(meta, main, strict=True)])
net = [r for r in roads(names, np.array([float(m["Abs_PM"]) for m in meta])) if r.name]
found = defaultdict(dict)
for d in work:
    for r in net:
        for j in jams(v[days[d]], r):
            for half, (a, b) in HALVES.items():
                if a * 12 <= j.start < b * 12:
                    s, e, mi = found[r.name, j.head, half].get(d, (999, 0, 0))
                    found[r.name, j.head, half][d] = (min(s, j.start), max(e, j.end), max(mi, j.longest))

clock = lambda t: f"{int(t) // 12:02d}:{int(t) % 12 * 5:02d}"  # noqa: E731
out = []
by = {r.name: r for r in net}
for (name, head, half), x in found.items():
    r, z = by[name], np.array(list(x.values()))
    m = meta[r.order[head]]
    out.append({
        "road": name, "half": half, "sensor": m["sensor_id"], "at": m["Name"], "lat": float(m["Latitude"]),
        "lon": float(m["Longitude"]), "days": len(x), "share": round(len(x) / len(work), 2),
        "start": clock(np.median(z[:, 0])), "end": clock(np.median(z[:, 1])),
        "miles": round(float(np.median(z[:, 2])), 1),
    })  # fmt: skip
out.sort(key=lambda x: -x["days"])
Path("runs").mkdir(exist_ok=True)
Path("runs/jam_starts.json").write_text(json.dumps(out, indent=1))
for half in HALVES:
    print(f"\n{half}: days seen, usual start and end, miles of queue")
    for x in [x for x in out if x["half"] == half][:12]:
        print(f"  {x['road']:6} {x['at']:26} {x['share']:4.0%}  {x['start']}-{x['end']}  {x['miles']} mi")

if out:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(2, 1, figsize=(11, 9))
    for ax, half in zip(axes, HALVES, strict=True):
        top = next(x for x in out if x["half"] == half)
        r = by[top["road"]]
        typical = np.nanmedian(np.array([v[days[d]][:, r.order] for d in work]), 0)
        edge = np.r_[r.miles, r.miles[-1] + 0.3] + np.arange(len(r.miles) + 1) * 1e-6
        p = ax.pcolormesh(np.arange(289) / 12, edge, typical.T, cmap="RdYlBu", vmin=15, vmax=70)
        fig.colorbar(p, ax=ax, label="mph")
        for x in out:
            if x["road"] == r.name and x["half"] == half and x["share"] >= 0.4:
                y = r.miles[[meta[k]["sensor_id"] for k in r.order].index(x["sensor"])]
                h, mm = map(int, x["start"].split(":"))
                ax.plot(h + mm / 60, y, "k^", ms=9)
                ax.annotate(x["at"], (h + mm / 60, y), xytext=(-6, 6), textcoords="offset points", ha="right")
        ax.set(title=f"{r.name}: median speed on working days, Jan to Jun 2017", xlabel="hour", xlim=(4, 22),
               ylabel="miles along the road (travel is upwards)")  # fmt: skip
    fig.tight_layout()
    fig.savefig("runs/jams.png", dpi=90)
