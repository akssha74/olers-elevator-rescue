"""CONFIRM-v2 C2 task 6: baseline builder and development O/E.

Eligible hour: count present (not in S, not DST-dropped, inside CAD coverage, not in an incomplete all-call month) and
not within +/- 72 h of any >= 5,000 episode onset in the county.

expected_ls(counts, onset_local, excluded, shape) (the preregistered baseline, level x shape): E at naive local hour
t = level x shape(t), shape(t) = hod[hour of t] x dow[weekday of t], the source's hour-of-day and day-of-week relative
profiles (each mean 1) from the eligible hours of all its counties in the three calendar years centred on the onset
year (shape_profile); level = sum of counts / sum of shape over the county's eligible hours from 56 days before onset
to 25 hours before onset (the eight weeks before the window, which starts at k = -24). NaN if fewer than 336 level
hours are eligible. A separable profile replaces the 168-cell hour-of-week profile because the busiest single-county
sources average 0.06-0.16 calls per hour.

expected(counts, onset_local, excluded): the earlier cell-mean baseline (same hour of week, 8 preceding weeks), kept
for comparison only.

usage: v2_c2_baseline.py dev    O and E for C2-dev outage and C2-dev-control onsets only
                                -> scratch/confirm-v2/C2/dev_hourly.parquet (development data; no ratio computed)
"""
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_c2_calls as X  # noqa: E402
from v2_c2_common import C2D, C2S, FIPS_SOURCE, SOURCES, TZ, log  # noqa: E402

KS = np.arange(-24, 73)
WEEKS = 8
EXCL_H = 72
LEVEL_DAYS = 56
LEVEL_END_H = 25
MIN_LEVEL_H = 336
DEV_ROLES = ("C2-dev", "C2-dev-control")
CONFIRM_ROLES = ("C2-confirm", "C2-confirm-control")


def lag_hours(onset_local, weeks=WEEKS, ks=KS):
    t = pd.Timestamp(onset_local) + pd.to_timedelta(ks, unit="h")
    return np.stack([(t - pd.Timedelta(days=7 * w)).values for w in range(1, weeks + 1)], axis=1)


def expected(counts, onset_local, excluded, weeks=WEEKS, ks=KS):
    """-> (E, n_weeks), arrays of len(ks)."""
    lag = lag_hours(onset_local, weeks, ks)
    flat = pd.DatetimeIndex(lag.ravel())
    v = counts.reindex(flat).values.astype(float).reshape(lag.shape)
    v[flat.isin(pd.DatetimeIndex(excluded)).reshape(lag.shape)] = np.nan
    n = np.isfinite(v).sum(axis=1)
    with np.errstate(invalid="ignore"):
        e = np.where(n > 0, np.nansum(np.nan_to_num(v, nan=0.0), axis=1) / np.maximum(n, 1), np.nan)
    return e, n


def eligible(counts, excluded):
    c = counts.dropna()
    return c[~c.index.isin(pd.DatetimeIndex(excluded))]


def shape_profile(series, years):
    """(hod[24], dow[7]) relative profiles, each mean 1, from eligible count series (one per county of the source)
    restricted to calendar `years`."""
    c = pd.concat([s[s.index.year.isin(list(years))] for s in series])
    if c.empty or c.sum() <= 0:
        return None
    m = c.mean()
    hod = c.groupby(c.index.hour).mean().reindex(range(24)) / m
    dow = c.groupby(c.index.dayofweek).mean().reindex(range(7)) / m
    if hod.isna().any() or dow.isna().any():
        return None
    return hod.values / hod.values.mean(), dow.values / dow.values.mean()


def shape_at(shape, t):
    t = pd.DatetimeIndex(t)
    return shape[0][t.hour] * shape[1][t.dayofweek]


def expected_ls(counts, onset_local, excluded, shape, ks=KS):
    """-> (E over ks, number of eligible level hours, level)."""
    o = pd.Timestamp(onset_local)
    lv = pd.date_range(o - pd.Timedelta(days=LEVEL_DAYS), o - pd.Timedelta(hours=LEVEL_END_H), freq="h")
    c = counts.reindex(lv)
    c = c[c.notna() & ~c.index.isin(pd.DatetimeIndex(excluded))]
    n = len(c)
    if shape is None or n < MIN_LEVEL_H:
        return np.full(len(ks), np.nan), n, np.nan
    level = c.values.sum() / shape_at(shape, c.index).sum()
    return level * shape_at(shape, o + pd.to_timedelta(ks, unit="h")), n, level


def observed(counts, onset_local, ks=KS):
    t = pd.Timestamp(onset_local) + pd.to_timedelta(ks, unit="h")
    return counts.reindex(t).values.astype(float)


def outage_exclusion(fips):
    """naive local hours within +/- 72 h of any >= 5,000 episode onset (every episode, before merging) in the county."""
    ep = pd.read_csv(os.path.join(C2D, "episodes_5k.csv"), parse_dates=["onset"])
    ep = ep[ep.fips == fips]
    if ep.empty:
        return pd.DatetimeIndex([])
    loc = ep.onset.dt.tz_localize("UTC").dt.tz_convert(TZ[fips]).dt.tz_localize(None).dt.floor("h")
    return pd.DatetimeIndex(np.unique(np.concatenate(
        [pd.date_range(o - pd.Timedelta(hours=EXCL_H), o + pd.Timedelta(hours=EXCL_H), freq="h").values for o in loc])))


def unusable_hours(key, start, end):
    """naive local hours in [start, end] in all-call months flagged incomplete (filter e)."""
    import json
    meta = json.load(open(os.path.join(C2D, "onsets-meta.json")))
    bad = [pd.Period(m, "M") for m in meta["allcall_bad_months"][key]]
    h = pd.date_range(start, end, freq="h")
    return h[h.to_period("M").isin(bad)]


def county_counts(key, fips, d, seal, classes=("primary",)):
    """Sealed hourly counts over the source's CAD coverage (naive local hours)."""
    import json
    meta = json.load(open(os.path.join(C2D, "onsets-meta.json")))
    a, b = (pd.Timestamp(x) for x in meta["cad_coverage_local"][key])
    hours = pd.date_range(a, b + pd.Timedelta(hours=23), freq="h")
    masked = X.sealed_hours(seal, fips).union(X.dst_bad_hours(TZ[fips], hours[0], hours[-1] + pd.Timedelta(hours=1)))
    masked = masked.union(unusable_hours(key, hours[0], hours[-1]))
    return X.bin_counts(d, fips, hours, masked), masked


def onset_table(roles):
    on = pd.read_csv(os.path.join(C2D, "onsets.csv"), parse_dates=["onset_local", "onset_utc"])
    ct = pd.read_csv(os.path.join(C2D, "controls.csv"), parse_dates=["onset_local", "onset_utc"])
    on = on.assign(kind="outage", peak=on.peak)
    ct = ct.assign(kind="control", peak=np.nan)
    t = pd.concat([on[["fips", "source", "onset_utc", "onset_local", "role", "kind", "peak"]],
                   ct[["fips", "source", "onset_utc", "onset_local", "role", "kind", "peak"]]], ignore_index=True)
    t = t[t.role.isin(roles)].reset_index(drop=True)
    t["onset_id"] = [f"{r.kind}|{r.fips}|{r.onset_local:%Y-%m-%dT%H:%M}" for r in t.itertuples()]
    return t


class Source:
    """Sealed hourly counts, exclusions and shape profiles of one source's counties."""

    def __init__(self, key, classes=("primary",)):
        self.key = key
        d, self.seal = X.calls(key, classes)
        self.cnt, self.excl, self.elig = {}, {}, {}
        for f in SOURCES[key]["fips"]:
            f = int(f)
            self.cnt[f], _ = county_counts(key, f, d, self.seal)
            self.excl[f] = outage_exclusion(f).union(X.sealed_hours(self.seal, f))
            self.elig[f] = eligible(self.cnt[f], self.excl[f])
        self._shape = {}

    def shape(self, year):
        if year not in self._shape:
            self._shape[year] = shape_profile(list(self.elig.values()), (year - 1, year, year + 1))
        return self._shape[year]

    def expected(self, fips, onset_local, ks=KS):
        return expected_ls(self.cnt[fips], onset_local, self.excl[fips], self.shape(pd.Timestamp(onset_local).year), ks)


def run(roles, with_observed):
    """Per-onset hours -24..+72. with_observed is allowed only for development roles."""
    if with_observed and not set(roles) <= set(DEV_ROLES):
        raise RuntimeError("observed counts are computed for development roles only")
    t = onset_table(roles)
    out = []
    for key in SOURCES:
        tk = t[t.source == key]
        if tk.empty:
            continue
        src = Source(key)
        for f, g in tk.groupby("fips"):
            f = int(f)
            for r in g.itertuples():
                e, n, level = src.expected(f, r.onset_local)
                ec, nw = expected(src.cnt[f], r.onset_local, src.excl[f])
                rec = pd.DataFrame({"onset_id": r.onset_id, "role": r.role, "kind": r.kind, "fips": f, "source": key,
                                    "onset_local": r.onset_local, "k": KS,
                                    "hour_local": r.onset_local + pd.to_timedelta(KS, unit="h"), "E": e,
                                    "n_level_hours": n, "level": level, "E_cell": ec, "n_weeks": nw})
                if with_observed:
                    rec["O"] = observed(src.cnt[f], r.onset_local)
                    rec["in_S"] = rec.hour_local.isin(X.sealed_hours(src.seal, f))
                out.append(rec)
        log(key, "onsets", len(tk))
    return pd.concat(out, ignore_index=True) if out else pd.DataFrame()


def dev():
    t0 = time.time()
    res = run(DEV_ROLES, with_observed=True)
    p = os.path.join(C2S, "dev_hourly.parquet")
    res.to_parquet(p, index=False)
    log("dev_hourly", p, "onsets", res.onset_id.nunique(), "rows", len(res),
        "hours in S (O masked):", int(res.in_S.sum()), round(time.time() - t0, 1), "s")


def confirm_expected():
    """E only (no observed count) for C2-confirm onsets and controls -> derived/confirm-v2/C2/confirm-expected.csv."""
    t0 = time.time()
    res = run(CONFIRM_ROLES, with_observed=False)
    p = os.path.join(C2D, "confirm-expected.csv")
    res.to_csv(p, index=False)
    log("confirm_expected", p, "onsets", res.onset_id.nunique(), "rows", len(res), round(time.time() - t0, 1), "s")


if __name__ == "__main__":
    {"dev": dev, "confirm_expected": confirm_expected}[sys.argv[1]]()
