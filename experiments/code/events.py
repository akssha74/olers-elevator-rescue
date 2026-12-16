"""County outage episodes and space-time events (pilot-preregistration.md, Definitions).

Episode: hourly mean customers out >= max(5,000; 10% of the county's customers) for >= 4 consecutive hours.
Event: episodes linked (single linkage) when county centroids are within 250 km and onsets within 24 h.
Pilot population: events starting in 2022-2024 with at least one county reaching >= 20,000 customers out.
Timestamps are UTC here; local conversion happens in the panel.
"""
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import SCR, counties, dump, haversine, load_hourly, mcc  # noqa: E402

LINK_KM, LINK_H, MIN_H, ABS_THR, FRAC_THR = 250.0, 24, 4, 5000.0, 0.10


def episodes(h, cust):
    h = h.copy()
    h["cust"] = h.fips.map(cust)
    h = h[h.cust > 0]
    thr = np.maximum(ABS_THR, FRAC_THR * h.cust)
    on = h[h.out >= thr].sort_values(["fips", "hour"])
    new = (on.fips != on.fips.shift()) | (on.hour.diff() != pd.Timedelta(hours=1))
    on = on.assign(seg=new.cumsum())
    ep = on.groupby("seg").agg(fips=("fips", "first"), onset=("hour", "min"), end=("hour", "max"),
                               hours=("hour", "count"), peak=("out", "max"), cust=("cust", "first")).reset_index(drop=True)
    ep = ep[ep.hours >= MIN_H].reset_index(drop=True)
    ep["peakfrac"] = ep.peak / ep.cust
    return ep


def link(ep, cty):
    lat = ep.fips.map(dict(zip(cty.fips, cty.lat))).values
    lon = ep.fips.map(dict(zip(cty.fips, cty.lon))).values
    ok = ~np.isnan(lat)
    ep = ep[ok].reset_index(drop=True)
    lat, lon = lat[ok], lon[ok]
    order = np.argsort(ep.onset.values)
    ep = ep.iloc[order].reset_index(drop=True)
    lat, lon = lat[order], lon[order]
    t = ep.onset.values.astype("datetime64[h]").astype(np.int64)
    rows, cols = [], []
    for i in range(len(ep)):
        j1 = np.searchsorted(t, t[i] + LINK_H, side="right")
        idx = np.arange(i + 1, j1)
        if len(idx) == 0:
            continue
        d = haversine(lat[i], lon[i], lat[idx], lon[idx])
        for j in idx[d <= LINK_KM]:
            rows.append(i)
            cols.append(j)
    n = len(ep)
    k, lab = connected_components(coo_matrix((np.ones(len(rows)), (rows, cols)), shape=(n, n)), directed=False)
    ep["event_id"] = lab
    ep["lat"], ep["lon"] = lat, lon
    ev = ep.groupby("event_id").agg(start=("onset", "min"), last_onset=("onset", "max"), end=("end", "max"),
                                    n_counties=("fips", "nunique"), n_episodes=("fips", "size"),
                                    max_peak=("peak", "max"), lat=("lat", "mean"), lon=("lon", "mean")).reset_index()
    st = dict(zip(cty.fips, cty.state_abbr))
    ev["states"] = ep.groupby("event_id").fips.apply(lambda s: ",".join(sorted({st.get(f, "?") for f in s}))).values
    ev["year"] = ev.start.dt.year
    return ep, ev


if __name__ == "__main__":
    years = [int(a) for a in sys.argv[1:]] or list(range(2019, 2025))
    h, ngaps = load_hourly(years)
    cust = mcc()
    cty = counties()
    ep = episodes(h, cust)
    ep, ev = link(ep, cty)
    ev["pilot"] = ev.year.between(2022, 2024) & (ev.max_peak >= 20000)
    os.makedirs(os.path.join(SCR, "events"), exist_ok=True)
    ep.to_parquet(os.path.join(SCR, "events", "episodes.parquet"), index=False)
    ev.to_parquet(os.path.join(SCR, "events", "events.parquet"), index=False)
    conus = ~ev.states.str.contains(r"\b(?:AK|HI|PR|VI|GU)\b")
    summ = {"years_loaded": years, "gap_hours_filled": ngaps, "episodes": int(len(ep)), "events": int(len(ev)),
            "events_by_year": ev.groupby("year").size().to_dict(),
            "pilot_events_by_year": ev[ev.pilot].groupby("year").size().to_dict(),
            "pilot_events_total": int(ev.pilot.sum()),
            "pilot_events_conus_only": int((ev.pilot & conus).sum()),
            "pilot_events_non_conus": ev[ev.pilot & ~conus][["event_id", "start", "states"]].astype(str).values.tolist()}
    dump(summ, "events-summary.json")
    ev[ev.pilot].to_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "derived", "pilot-events.csv"), index=False)
    print(json.dumps(summ, default=str, indent=1))
