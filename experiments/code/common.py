"""Shared paths and loaders."""
import json
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
EXP = os.path.abspath(os.path.join(HERE, ".."))
DERIVED = os.path.join(EXP, "derived")
LOGS = os.path.join(EXP, "logs")
RAW = os.path.join(EXP, "raw")
SCR = os.path.join(EXP, "scratch")  # persistent, gitignored; regenerable from raw (was /tmp/elev)
KILLED_EAGLEI = os.path.abspath(os.path.join(EXP, "..", "..", "disaster-power-telecom-restoration", "experiments",
                                             "raw", "external", "eaglei"))
SEED = 20260929
os.makedirs(DERIVED, exist_ok=True)


def mcc():
    m = pd.read_csv(os.path.join(KILLED_EAGLEI, "MCC.csv"), encoding="utf-8-sig")
    m["fips"] = pd.to_numeric(m.County_FIPS, errors="coerce")
    m = m.dropna(subset=["fips"])
    return dict(zip(m.fips.astype(int), m.Customers.astype(float)))


def counties():
    return pd.read_parquet(os.path.join(SCR, "geo", "counties.parquet"))


def load_hourly(years):
    """Sparse county x UTC-hour mean customers out with national collection-gap hours carried forward."""
    parts, gaps = [], []
    for y in years:
        p = os.path.join(SCR, "eaglei_hourly", f"eaglei_hourly_{y}.parquet")
        if os.path.exists(p):
            parts.append(pd.read_parquet(p))
            gaps += json.load(open(os.path.join(SCR, "eaglei_hourly", f"gaps_{y}.json")))["gaps"]
    h = pd.concat(parts, ignore_index=True)
    h["hour"] = pd.to_datetime(h.hour)
    if gaps:
        gaps = sorted(pd.to_datetime(gaps))
        by_hour = {k: g for k, g in h.groupby("hour")}
        add = []
        prev_fill = {}
        for g in gaps:
            src = prev_fill.get(g - pd.Timedelta(hours=1))
            if src is None:
                src = by_hour.get(g - pd.Timedelta(hours=1))
            if src is None or len(src) == 0:
                continue
            f = src.copy()
            f["hour"] = g
            prev_fill[g] = f
            add.append(f)
        if add:
            h = pd.concat([h] + add, ignore_index=True)
    return h.sort_values(["fips", "hour"]).reset_index(drop=True), len(gaps)


def haversine(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def dump(obj, name):
    path = os.path.join(DERIVED, name)
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    return path
