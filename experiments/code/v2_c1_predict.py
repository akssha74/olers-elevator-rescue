"""CONFIRM-v2 C1 prep (exposure/eligibility; no 353/321), task 2: 2019 predictions of the frozen instruments T, G, L
through the B2 code path, with 2019 weather.

Exposure panel: the body of confirm.prep_b2 (hard-wired there to the B2 counties, hours, EAGLE-I years and holiday
years), here with those as arguments: county local hours via confirm.local_exposure of the EAGLE-I UTC hourly means
(common.load_hourly, gap carry-forward unchanged); fraction out = out / MCC; non-outage = fraction < 0.5% at every hour
within +/- 72 h; how, month, doy, holiday (holidays.US of the block's years), trend (years since 2019-01-01); weather
by county-day. G = instruments.predict_g with the frozen coefficients (confirm.load_g). T and L = confirm.build_b2_panel
itself, run with its module constants B2_EXPOSURE, B2_P0, B2_END, B2_PREDG pointed at this exposure panel, its hours
and G predictions, and ai_daily reading the daily all-incident pulls of the block's layer years; saved L model and
training means (confirm.load_l). build_b2_panel also writes a panel file holding y (type-353 counts per hour, the T
input); that path is a symlink to /dev/null while the call runs, so y never reaches disk, and y is not summarised.

Steps (argv)
  check2024  A1.2-type check (confirm.prep_a12): the path on local hours 2024-06-01 .. 2024-12-31 for every
             development-panel county (EAGLE-I 2024, 2024 type-353 rows of a development year, 2024 all-incident pulls,
             frozen weather table) must reproduce predictions.parquet (muL, muG, muT) with an identical finite pattern
             and max relative difference <= 1e-6 on local hours [2024-09-01, 2024-12-28).
  frozen2019 the path on C1 hours with the frozen inputs (frozen weather table, i.e. 2019 weather missing as in the
             development panel), compared with predictions.parquet and panel.parquet (exposure, calendar, T and
             all-incident lag columns; never y) on every 2019 local hour: shows which differences the C1 predictions
             carry besides weather.
  c1         the C1 predictions: C1 hours 2019-01-01 .. 2020-01-07 (local), every development-panel county, weather =
             v2_c1_weather.py for 2019 days and the frozen table for 2020 days. EAGLE-I 2019 + 2020; 2019 all-incident
             pulls (scratch/allinc; the frozen L feature definition, incl. 353 and 321, lag >= 7 days); T lags from
             2019-01-01 only (no 2018 layer), all-incident lags zero-filled before 2019-01-01, as frozen.
"""
import os
import sys
import time
import warnings

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

import v2_c1_common as V
import common

C = V.C
ins = C.ins
A24, B24 = "2024-09-01", "2024-12-28"
DIR24 = os.path.join(V.XS, "check2024")
DIR19F = os.path.join(V.XS, "panel_2019_frozen_inputs")
AI_DIRS = (os.path.join(C.SCR, "allinc"), C.ALLINC_X)
LAG_COLS = ("ai_lag7", "ai_lag7_7d", "ai_lag7_28d")
MU = ("muT", "muTf", "muG", "muL")


def weather_table(parts):
    w = pd.concat(parts, ignore_index=True)
    w["fips"] = w.fips.astype(np.int64)
    w["date"] = pd.to_datetime(w.date).astype("datetime64[ns]")
    assert not w.duplicated(["fips", "date"]).any()
    return w.set_index(["fips", "date"]).sort_index()


def exposure_panel(fl, H, h_years, w, hol_years):
    """confirm.prep_b2's exposure rows (same statements) for counties fl, local hours H."""
    h, ngaps = common.load_hourly(h_years)
    h = h[h.fips.isin(fl)]
    hg = dict(tuple(h.groupby("fips")))
    del h
    cty = C.counties().set_index("fips")
    cust = C.mcc()
    dates = H.normalize()
    hol = set()
    for yy in hol_years:
        hol |= set(pd.Timestamp(d) for d in C.holidays.US(years=yy).keys())
    wf_ = set(w.index.get_level_values(0))
    parts = []
    for f in fl:
        hs = hg[f].set_index("hour").out if f in hg else pd.Series(dtype=float)
        out = C.local_exposure(hs, cty.loc[f, "tzid"], H).values.astype(np.float64)
        frac = out / cust.get(f, np.nan)
        rmax = pd.Series(frac).rolling(145, center=True, min_periods=145).max().values
        df = pd.DataFrame({"fips": np.int32(f), "hour": H, "out": out.astype(np.float32), "frac": frac.astype(np.float32),
                           "nonout": rmax < 0.005, "how": (H.dayofweek * 24 + H.hour).values.astype(np.int16),
                           "month": H.month.values.astype(np.int8), "doy": H.dayofyear.values.astype(np.int16),
                           "holiday": dates.isin(hol),
                           "trend": ((H - pd.Timestamp("2019-01-01")).days.values / 365.25).astype(np.float32)})
        for v in ins.WX:
            df[v] = w.loc[f][v].reindex(dates).values.astype(np.float32) if f in wf_ else np.float32(np.nan)
        parts.append(df)
    return pd.concat(parts, ignore_index=True), ngaps


def run_path(fl, H, ex, ai_years, out_dir):
    """Frozen G on the exposure panel, then confirm.build_b2_panel (T, L) with its constants pointed at it."""
    t0 = time.time()
    os.makedirs(out_dir, exist_ok=True)
    exp_path, predg = os.path.join(out_dir, "exposure.parquet"), os.path.join(out_dir, "pred_G.parquet")
    ex.to_parquet(exp_path, index=False)
    m = C.load_g()
    muG = np.concatenate([ins.predict_g(m, ex.iloc[i:i + 2_000_000]) for i in range(0, len(ex), 2_000_000)]).astype(np.float32)
    pd.DataFrame({"muG": muG}).to_parquet(predg, index=False)
    lm, cmean = C.load_l()
    ref_cmean = pd.read_csv(os.path.join(C.INSTR, "instrument_L_cmean.csv"), index_col=0).iloc[:, 0]
    assert np.array_equal(ref_cmean.index.values, cmean.index.values) and \
        np.array_equal(ref_cmean.values.astype(np.float32), cmean.values.astype(np.float32), equal_nan=True)
    ypath = os.path.join(out_dir, "panel.parquet")
    if os.path.lexists(ypath):
        os.remove(ypath)
    os.symlink(os.devnull, ypath)
    patch = {"B2_EXPOSURE": exp_path, "B2_P0": H[0], "B2_END": H[-1] + pd.Timedelta(hours=1), "B2_PREDG": predg}
    orig = {k: getattr(C, k) for k in patch}
    orig_ai = C.ai_daily
    try:
        for k, v in patch.items():
            setattr(C, k, v)
        C.ai_daily = lambda dirs, years, _f=orig_ai: _f(dirs, ai_years)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            pb = C.build_b2_panel(C.dev_rows_since(H[0]).iloc[:0], AI_DIRS, lm, cmean, out_dir)
    finally:
        for k, v in orig.items():
            setattr(C, k, v)
        C.ai_daily = orig_ai
        if os.path.islink(ypath):
            os.remove(ypath)
    assert not os.path.exists(ypath)
    pr = pd.read_parquet(os.path.join(out_dir, "predictions.parquet"))
    assert len(pr) == len(fl) * len(H)
    return pr, {"counties": len(fl), "hours_per_county": len(H), "local_hours": [str(H[0]), str(H[-1])],
                "ai_layer_years": list(ai_years), "predictions": V.rel(os.path.join(out_dir, "predictions.parquet")),
                "exposure": V.rel(exp_path), "pred_G": V.rel(predg),
                "y_panel_file": "not written (symlink to /dev/null during build_b2_panel)",
                "build_b2_panel_secs": pb["secs"], "secs": round(time.time() - t0, 1)}


def frozen_pred(cols, fl):
    """predictions.parquet columns as (county, local hour from 2019-01-01) arrays for counties fl."""
    pf = C.dev_panel_fips()
    pos = np.searchsorted(pf, fl)
    assert np.array_equal(pf[pos], fl)
    t = pq.read_table(C.PRED_DEV, columns=list(cols))
    return {c: t.column(c).to_numpy().reshape(-1, C.DEV_DEFAULTS["NHP"])[pos] for c in cols}


def frozen_panel(cols, fl, h_from, nh):
    """panel.parquet columns (exposure, calendar, weather, T, all-incident lags; never y) for counties fl, local hours
    h_from + [0, nh)."""
    assert "y" not in cols
    a = pd.Timestamp(h_from)
    t = pq.read_table(C.PANEL_DEV, columns=["fips", "hour"] + list(cols),
                      filters=[("hour", ">=", a), ("hour", "<", a + pd.Timedelta(hours=nh))])
    f = t.column("fips").to_numpy().reshape(-1, nh)
    assert np.all(f == f[:, :1]) and set(fl) <= set(f[:, 0].tolist())
    pos = np.searchsorted(f[:, 0], fl)
    assert np.array_equal(f[pos, 0], fl) and pd.Timestamp(t.column("hour")[0].as_py()) == a
    return {c: t.column(c).to_numpy().reshape(-1, nh)[pos] for c in cols}


def cmp_arrays(u, v, tol=1e-6):
    u, v = np.asarray(u), np.asarray(v)
    if u.dtype.kind in "fc" or v.dtype.kind in "fc":
        u, v = u.astype(np.float64), v.astype(np.float64)
        fu, fv = np.isfinite(u), np.isfinite(v)
        both = fu & fv
        rd = np.abs(u[both] / np.where(v[both] == 0, np.nan, v[both]) - 1)
        ad = np.abs(u[both] - v[both])
        rd = np.where(np.isnan(rd), ad, rd)
        o = {"rows": int(u.size), "rows_finite_frozen": int(fv.sum()), "finite_pattern_mismatches": int((fu != fv).sum()),
             "max_relative_difference": float(rd.max()) if rd.size else 0.0,
             "share_bitwise_equal": float((u[both] == v[both]).mean()) if both.any() else None}
        o["pass"] = bool(o["finite_pattern_mismatches"] == 0 and o["max_relative_difference"] <= tol)
        return o
    o = {"rows": int(u.size), "mismatches": int((u != v).sum())}
    o["pass"] = o["mismatches"] == 0
    return o


def check2024():
    t0 = time.time()
    fl = [int(f) for f in C.dev_panel_fips()]
    H = pd.date_range("2024-06-01", "2024-12-31 23:00", freq="h")
    wd = pd.read_parquet(C.WEATHER_DEV)
    w = weather_table([wd[(wd.date >= "2024-06-01") & (wd.date <= "2024-12-31")]])
    ex, ngaps = exposure_panel(fl, H, [2024], w, (2024,))
    pr, info = run_path(fl, H, ex, (2024,), DIR24)
    n = len(H)
    ref = frozen_pred(("muL", "muG", "muT"), fl)
    hix = C.nhours("2019-01-01", H[0]) + np.arange(n)

    def cmp(sel):
        return {c: cmp_arrays(pr[c].values.reshape(len(fl), n)[:, sel].ravel(), ref[c][:, hix[sel]].ravel()) for c in ref}
    sel = (H >= pd.Timestamp(A24)) & (H < pd.Timestamp(B24))
    main = cmp(sel)
    months = {str(p): cmp((H >= p.start_time) & (H <= p.end_time)) for p in pd.period_range("2024-06", "2024-12", freq="M")}
    lm, cmean = C.load_l()
    res = {"step": "v2_c1_predict check2024", "method": "the C1 prediction path (this file: exposure_panel + run_path) on "
           "2024 hours; reference confirm.prep_a12 / derived/confirm/a1_2-prediction-path.json",
           "window_local_hours": [A24, B24], "counties_compared": len(fl),
           "counties_with_L_training_mean": int(sum(f in cmean.index for f in fl)), "eaglei_gap_hours": ngaps,
           "path": info, "check_window": main, "by_month_2024_informative": months,
           "criterion": "muL, muG and muT: identical finite pattern and max relative difference <= 1e-6 in the window",
           "pass": bool(all(v["pass"] for v in main.values())), "secs": round(time.time() - t0, 1)}
    V.dump(res, "predict-check-2024.json")
    if not res["pass"]:
        raise RuntimeError("2024 prediction-path check failed")


def c1_setup(weather):
    fl = [int(f) for f in C.dev_panel_fips()]
    H = V.c1_hours()
    ex, ngaps = exposure_panel(fl, H, [2019, 2020], weather, (2019, 2020))
    return fl, H, ex, ngaps


def frozen2019():
    """C1 hours with the frozen inputs; compared with the development panel and predictions on 2019 hours."""
    t0 = time.time()
    wd = pd.read_parquet(C.WEATHER_DEV)
    w = weather_table([wd[wd.date <= "2020-01-31"]])
    fl, H, ex, ngaps = c1_setup(w)
    pr, info = run_path(fl, H, ex, (2019, 2020), DIR19F)
    n = len(H)
    s19 = H < pd.Timestamp("2020-01-01")
    ref = {c: v[:, :V.N19] for c, v in frozen_pred(MU, fl).items()}
    preds = {c: cmp_arrays(pr[c].values.reshape(len(fl), n)[:, s19].ravel(), ref[c].ravel()) for c in MU}
    late = H[s19] >= pd.Timestamp("2019-01-04")
    preds_from_0104 = {c: cmp_arrays(pr[c].values.reshape(len(fl), n)[:, s19][:, late].ravel(),
                                     ref[c][:, late].ravel()) for c in MU}
    cols = ["out", "frac", "nonout", "how", "month", "doy", "holiday", "trend"] + ins.WX + ["T"] + list(LAG_COLS)
    pan = frozen_panel(cols, fl, "2019-01-01", V.N19)
    ai = C.ai_features(fl, H, C.ai_daily(AI_DIRS, (2019, 2020)))
    mine = {c: ex[c].values.reshape(len(fl), n)[:, s19] for c in cols if c in ex}
    mine["T"] = pr.muT.values.reshape(len(fl), n)[:, s19]
    for k in LAG_COLS:
        mine[k] = ai[k][:, s19]
    feats = {}
    for c in cols:
        u, v = mine[c], pan[c]
        if u.dtype.kind == "f":
            eq = (u == v) | (np.isnan(u.astype(np.float64)) & np.isnan(v.astype(np.float64)))
        else:
            eq = u == v
        feats[c] = {"rows": int(u.size), "mismatches": int((~eq).sum()),
                    "mismatches_from_2019_01_04": int((~eq[:, late]).sum())}
        bad = np.where(~eq.all(axis=0))[0]
        if len(bad):
            feats[c]["mismatch_local_hours_first_last"] = [str(H[bad[0]]), str(H[bad[-1]])]
            feats[c]["mismatch_hours"] = int(len(bad))
    res = {"step": "v2_c1_predict frozen2019", "method": frozen2019.__doc__, "counties": len(fl),
           "eaglei_gap_hours": ngaps, "path": info,
           "features_vs_panel_parquet_2019": feats,
           "predictions_vs_predictions_parquet_2019": preds,
           "predictions_vs_predictions_parquet_2019_from_01_04": preds_from_0104,
           "note": "panel.py reindexes the daily all-incident counts from 2018-12-01, so ai_lag7_28d (a 28-day mean of the "
                   "7-day lag) is NaN on 2019-01-01..03; confirm.ai_features reindexes from 60 days before the first hour "
                   "with zeros, so the B2 path gives 0 there. Both zero-fill the missing 2018 days; only these 72 local "
                   "hours differ, and they reach L only. C1 uses the B2 path unchanged.",
           "secs": round(time.time() - t0, 1)}
    res["pass_all_2019_hours"] = bool(all(v["pass"] for v in preds.values()) and
                                      all(v["mismatches"] == 0 for v in feats.values()))
    res["pass_from_2019_01_04"] = bool(all(v["pass"] for v in preds_from_0104.values()) and
                                       all(v["mismatches_from_2019_01_04"] == 0 for v in feats.values()))
    V.dump(res, "predict-frozen-inputs-2019.json")


def c1():
    t0 = time.time()
    w19 = pd.read_parquet(V.WEATHER19)
    wd = pd.read_parquet(C.WEATHER_DEV)
    w = weather_table([w19, wd[(wd.date >= "2020-01-01") & (wd.date <= "2020-01-31")]])
    fl, H, ex, ngaps = c1_setup(w)
    pr, info = run_path(fl, H, ex, (2019, 2020), V.PANEL19_DIR)
    n = len(H)
    s19 = H < pd.Timestamp("2020-01-01")
    fin = {c: float(np.isfinite(pr[c].values.reshape(len(fl), n)[:, s19]).mean()) for c in MU}
    wx = {v: float(np.isnan(ex[v].values.reshape(len(fl), n)[:, s19]).mean()) for v in ins.WX}
    ref = {c: v[:, :V.N19] for c, v in frozen_pred(("muG", "muL", "muT"), fl).items()}
    shift = {}
    for c in ("muG", "muL", "muT"):
        u = pr[c].values.reshape(len(fl), n)[:, s19].astype(np.float64)
        v = ref[c].astype(np.float64)
        ok = np.isfinite(u) & np.isfinite(v) & (v > 0)
        r = u[ok] / v[ok]
        shift[c] = {"rows_both_finite": int(ok.sum()), "finite_pattern_mismatches_vs_frozen": int((np.isfinite(u) != np.isfinite(v)).sum()),
                    "ratio_to_frozen_2019_quantiles_5_50_95": [float(q) for q in np.quantile(r, [0.05, 0.5, 0.95])] if ok.any() else None,
                    "sum_ratio_to_frozen": float(u[ok].sum() / v[ok].sum()) if ok.any() else None}
    idx = {"counties": fl, "first_local_hour": str(H[0]), "hours_per_county": n,
           "layout": "county-major: row = county_index * hours_per_county + local-hour index from 2019-01-01 00:00"}
    V.dump({"step": "v2_c1_predict c1 index", **idx}, "predictions-2019-index.json")
    res = {"step": "v2_c1_predict c1", "method": " ".join(__doc__.split()), "eaglei_gap_hours": ngaps, "path": info,
           "finite_share_2019": fin, "weather_missing_share_2019_hours": wx,
           "change_vs_frozen_2019_predictions": shift,
           "change_note": "the frozen 2019 G/L predictions had no 2019 weather (G imputed training means, L took its "
                          "missing-value branches); see predict-frozen-inputs-2019.json for the other differences",
           "files": {k: {"path": V.rel(os.path.join(V.PANEL19_DIR, k)), "sha256": V.sha(os.path.join(V.PANEL19_DIR, k))}
                     for k in ("predictions.parquet", "exposure.parquet", "pred_G.parquet")},
           "L_model_sha256": V.sha(C.L_MODEL), "G_coefficients_sha256": V.sha(C.G_FROZEN),
           "L_cmean_sha256": V.sha(os.path.join(C.INSTR, "instrument_L_cmean.csv")),
           "secs": round(time.time() - t0, 1)}
    V.dump(res, "predictions-2019.json")


if __name__ == "__main__":
    {"check2024": check2024, "frozen2019": frozen2019, "c1": c1}[sys.argv[1]]()
