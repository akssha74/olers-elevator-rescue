"""Eligibility and the dense county x local-hour panel.

Reporting-adequate county-year (prereg): in the previous calendar year the county had >= 1 NFIRS incident of any
type on >= 95% of days and >= 12 type-353 incidents (V2: >= 25). 2019 county-years cannot be classified because the
2018 NFIRS layer is not available, so they are not reporting-adequate by definition.

Panel rows: every local wall-clock hour 2019-01-01 .. 2024-12-31 for counties that are reporting-adequate in at
least one year 2020-2024. Exposure: EAGLE-I UTC hourly means converted to the county's IANA zone (DST-aware); the
fall-back repeated local hour is the mean of its two UTC hours; the skipped spring-forward hour is carried forward.
Non-outage hour: county fraction out < 0.5% at every hour within +/-72 h (unknown exposure => not non-outage).
T: mean of y at the same hour-of-week in the previous 4 weeks, over those weeks' non-outage hours; if none of the 4
is non-outage, the previous 12 weeks; else missing.
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import SCR, SEED, counties, dump, load_hourly, mcc  # noqa: E402

sys.path.insert(0, os.path.join(SCR, "pylib"))
import holidays  # noqa: E402

START, END = pd.Timestamp("2019-01-01 00:00"), pd.Timestamp("2024-12-31 23:00")
HOURS = pd.date_range(START, END, freq="h")
NH = len(HOURS)
P = os.path.join(SCR, "panel")
os.makedirs(P, exist_ok=True)


def eligibility():
    r = pd.read_parquet(os.path.join(SCR, "nfirs", "rows_353.parquet"))
    r = r.dropna(subset=["fips"])
    r["year"] = r.inc_date.dt.year
    n353 = r.groupby(["fips", "year"]).size().rename("n353").reset_index()
    ai = []
    d = os.path.join(SCR, "allinc")
    for fn in os.listdir(d):
        fips, year = map(int, fn[:-5].split("_"))
        rows = json.load(open(os.path.join(d, fn)))
        if not rows:
            ai.append({"fips": fips, "year": year, "days_with_inc": 0, "n_all": 0})
            continue
        dd = pd.DataFrame(rows)
        dd["date"] = pd.to_datetime(dd.INC_DATE, unit="ms", errors="coerce") if pd.api.types.is_numeric_dtype(dd.INC_DATE) \
            else pd.to_datetime(dd.INC_DATE, errors="coerce")
        dd = dd[dd.date.dt.year == year]
        ai.append({"fips": fips, "year": year, "days_with_inc": int((dd.n > 0).sum()), "n_all": int(dd.n.sum())})
    ai = pd.DataFrame(ai)
    ai["ndays"] = np.where(pd.to_datetime(ai.year.astype(str) + "-12-31").dt.dayofyear == 366, 366, 365)
    ai["day_share"] = ai.days_with_inc / ai.ndays
    prev = ai.merge(n353, on=["fips", "year"], how="left").fillna({"n353": 0})
    prev["year"] = prev.year + 1
    prev = prev.rename(columns={"day_share": "prev_day_share", "n353": "prev_n353"})
    prev["eligible"] = (prev.prev_day_share >= 0.95) & (prev.prev_n353 >= 12)
    prev["eligible_v2"] = (prev.prev_day_share >= 0.95) & (prev.prev_n353 >= 25)
    prev = prev[prev.year.between(2020, 2024)][["fips", "year", "prev_day_share", "prev_n353", "eligible", "eligible_v2"]]
    prev.to_csv(os.path.join(SCR, "eligibility.csv"), index=False)
    return prev


def allinc_daily():
    d = os.path.join(SCR, "allinc")
    parts = []
    for fn in os.listdir(d):
        fips, year = map(int, fn[:-5].split("_"))
        rows = json.load(open(os.path.join(d, fn)))
        if rows:
            dd = pd.DataFrame(rows)
            dd["date"] = pd.to_datetime(dd.INC_DATE, unit="ms", errors="coerce") if pd.api.types.is_numeric_dtype(dd.INC_DATE) \
                else pd.to_datetime(dd.INC_DATE, errors="coerce")
            dd["fips"] = fips
            parts.append(dd[["fips", "date", "n"]])
    a = pd.concat(parts).groupby(["fips", "date"]).n.sum().reset_index()
    return a


def local_exposure(hs, tz):
    """hs: sparse UTC-hour series (index hour, values out) -> dense local-naive series on HOURS (NaN = unknown)."""
    utc = pd.date_range(START - pd.Timedelta(hours=14), END + pd.Timedelta(hours=14), freq="h")
    s = hs.reindex(utc)
    s = s.fillna(0.0)
    loc = s.index.tz_localize("UTC").tz_convert(tz).tz_localize(None)
    s = pd.Series(s.values, index=loc).groupby(level=0).mean()
    s = s.reindex(HOURS).ffill()
    return s


def build(years_exposure):
    cty = counties().set_index("fips")
    cust = mcc()
    el = eligibility()
    pc = sorted(el[el.eligible].fips.unique())
    h, ngaps = load_hourly(years_exposure)
    h = h[h.fips.isin(pc)]
    loaded = sorted(set(years_exposure))
    known = np.zeros(NH, bool)
    for y in loaded:
        known |= (HOURS.year == y)
    rows353 = pd.read_parquet(os.path.join(SCR, "nfirs", "rows_353.parquet")).dropna(subset=["fips", "hour"])
    rows353["fips"] = rows353.fips.astype(int)
    ycnt = rows353[rows353.fips.isin(pc)].groupby(["fips", "hour"]).size()
    ai = allinc_daily()
    ai = ai[ai.fips.isin(pc)].set_index(["fips", "date"]).n
    w = pd.read_parquet(os.path.join(SCR, "weather_daily.parquet")).set_index(["fips", "date"])
    hol = set()
    for y in range(2019, 2025):
        hol |= set(pd.Timestamp(d) for d in holidays.US(years=y).keys())
    dates = HOURS.normalize()
    how = (HOURS.dayofweek * 24 + HOURS.hour).values
    rng = np.random.default_rng(SEED)
    week = ((HOURS - pd.Timestamp("2018-12-31")).days // 7).values
    heldout_weeks = set(rng.choice(np.unique(week), size=int(round(0.1 * len(np.unique(week)))), replace=False).tolist())
    held = np.isin(week, list(heldout_weeks))
    elig_map = {(r.fips, r.year): (r.eligible, r.eligible_v2) for r in el.itertuples()}
    out_parts = []
    diag = {"panel_counties": len(pc), "gap_hours_filled": ngaps, "exposure_years_loaded": loaded,
            "heldout_weeks": len(heldout_weeks), "weeks_total": int(len(np.unique(week)))}
    hg = dict(tuple(h.groupby("fips")))
    for f in pc:
        tz = cty.loc[f, "tzid"]
        hs = hg[f].set_index("hour").out if f in hg else pd.Series(dtype=float)
        out = local_exposure(hs, tz).values.astype(np.float64)
        out[~known] = np.nan
        c = cust.get(f, np.nan)
        frac = out / c
        s = pd.Series(frac)
        rmax = s.rolling(145, center=True, min_periods=145).max().values
        nonout = rmax < 0.005
        o = pd.Series(out)
        d1 = (o - o.shift(1)).clip(lower=0)
        onset3 = (d1 + d1.shift(1) + d1.shift(2)).values
        onset6 = sum(d1.shift(k) for k in range(6)).values
        stock = o.shift(3).values
        stock6 = o.shift(6).values
        y = np.zeros(NH, np.float32)
        if f in ycnt.index.get_level_values(0):
            yc = ycnt.loc[f]
            idx = HOURS.get_indexer(yc.index)
            ok = idx >= 0
            y[idx[ok]] = yc.values[ok]
        ym = np.where(nonout, y, np.nan)
        lags = np.full((12, NH), np.nan)
        for k in range(1, 13):
            lags[k - 1, 168 * k:] = ym[:-168 * k]
        with np.errstate(invalid="ignore"):
            t4 = np.nanmean(lags[:4], axis=0)
            t12 = np.nanmean(lags, axis=0)
        T = np.where(np.isnan(t4), t12, t4)
        aic = ai.loc[f] if f in ai.index.get_level_values(0) else pd.Series(dtype=float)
        dd = pd.Series(aic).reindex(pd.date_range("2018-12-01", "2024-12-31"), fill_value=0.0)
        a7 = dd.shift(7)
        a7m = dd.shift(7).rolling(7).mean()
        a28m = dd.shift(7).rolling(28).mean()
        wf = w.loc[f].reindex(pd.date_range("2018-12-01", "2024-12-31")) if f in w.index.get_level_values(0) else None
        yr = HOURS.year.values
        el1 = np.array([elig_map.get((f, yy), (False, False))[0] for yy in range(2019, 2025)])
        el2 = np.array([elig_map.get((f, yy), (False, False))[1] for yy in range(2019, 2025)])
        df = pd.DataFrame({
            "fips": np.int32(f), "hour": HOURS, "y": y, "out": out.astype(np.float32), "frac": frac.astype(np.float32),
            "nonout": nonout, "onset3": onset3.astype(np.float32), "stock": stock.astype(np.float32),
            "onset6": onset6.astype(np.float32), "stock6": stock6.astype(np.float32), "T": T.astype(np.float32),
            "how": how.astype(np.int16), "month": HOURS.month.values.astype(np.int8),
            "doy": HOURS.dayofyear.values.astype(np.int16), "holiday": dates.isin(hol),
            "trend": ((HOURS - START).days.values / 365.25).astype(np.float32), "heldout_week": held,
            "eligible": el1[yr - 2019], "eligible_v2": el2[yr - 2019],
            "ai_lag7": a7.reindex(dates).values.astype(np.float32), "ai_lag7_7d": a7m.reindex(dates).values.astype(np.float32),
            "ai_lag7_28d": a28m.reindex(dates).values.astype(np.float32)})
        for v in ("tmin", "tmax", "precip", "wind", "snow_depth"):
            df[v] = wf[v].reindex(dates).values.astype(np.float32) if wf is not None else np.nan
        out_parts.append(df)
    panel = pd.concat(out_parts, ignore_index=True)
    panel.to_parquet(os.path.join(P, "panel.parquet"), index=False)
    diag.update({"rows": int(len(panel)), "eligible_county_years": el.groupby("year").eligible.sum().to_dict(),
                 "eligible_v2_county_years": el.groupby("year").eligible_v2.sum().to_dict(),
                 "nonout_share_eligible": float(panel.loc[panel.eligible, "nonout"].mean()),
                 "T_missing_share_eligible": float(panel.loc[panel.eligible, "T"].isna().mean()),
                 "weather_missing_share": float(panel.tmin.isna().mean())})
    dump(diag, "panel-summary.json")
    print(json.dumps(diag, indent=1, default=str))


if __name__ == "__main__":
    build([int(a) for a in sys.argv[1:]] or list(range(2019, 2025)))
