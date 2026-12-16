"""Estimands and decision inputs (prereg 'Estimands').

prep  : analysis-row index for pilot events (exposure and eligibility only; no outcomes) and the real county-onset
        table used to match pseudo-onsets.
smoke : full pipeline on one event (execution-validity check 3); records only success flags and row counts.
run   : E1 (T, G, L), E1-FE, K3, R, S1, S2, S3, CO arm, variants V1-V3.

Operational choices (fixed before estimation, recorded in pilot-result.json):
- Outage counties of an event: its episode counties that are reporting-adequate in the event's start year.
- Window per county: local hours from (county's first episode onset - 6 h) to (event start + 72 h), truncated at
  2024-12-31 23:00 (the 2025 outcome block is sealed).
- E1: OLS of excess on [1, onset3/1e4, stock/1e4] over pooled window hours; 2,000 event bootstrap resamples,
  percentile intervals. All instruments are compared on common rows (all three predictions defined).
- E1-FE: PPML on all hours of reporting-adequate county-years 2022-2024, FE county x hour-of-week and census
  division x local date; county-clustered SE.
- R: first 24 h after the event start. Placebo counties: reporting-adequate, centroid within 250 km (V3: 150 km) of
  the event centroid (mean of episode-county centroids), not an episode county, peak fraction out < 1% over the
  outage window span (event start - 6 h to + 72 h). Pooled excess per 100,000 residents per hour.
- S3: an event is non-weather if none of its episode counties had an active NWS warning (VTEC significance W) within
  +/-12 h of that county's onset.
- CO arm: single-onset = every episode onset within 24 h of the event start and one episode per county. Event day
  d = 24-h blocks from the event start (d = 1..10). Still-out customer-days = mean customers out over the block.
  Poisson: y ~ event FE + beta_age d + tmin + snow depth, offset log(still-out), county-days with still-out > 0.
  Excess for the snowstorm placebo: 424 count minus the county's mean daily 424 count over the previous 28
  non-outage days, per 100,000 residents per day.
"""
import json
import os
import sys

import numpy as np
import pandas as pd
import scipy.sparse as sp

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DERIVED, SCR, SEED, counties, dump, haversine, mcc  # noqa: E402
from poisson import irls, ppml_hdfe  # noqa: E402

P = os.path.join(SCR, "panel")
START = pd.Timestamp("2019-01-01 00:00")
END = pd.Timestamp("2024-12-31 23:00")
NH = int((END - START) / pd.Timedelta(hours=1)) + 1
NB = 2000
INSTR = ["T", "G", "L"]


def to_local(ts_utc, tz):
    return pd.Timestamp(ts_utc).tz_localize("UTC").tz_convert(tz).tz_localize(None)


def hidx(ts):
    return int((ts - START) / pd.Timedelta(hours=1))


def load_events():
    ep = pd.read_parquet(os.path.join(SCR, "events", "episodes.parquet"))
    ev = pd.read_parquet(os.path.join(SCR, "events", "events.parquet"))
    return ep, ev


def eligibility():
    el = pd.read_csv(os.path.join(SCR, "eligibility.csv"))
    return {(r.fips, r.year): (bool(r.eligible), bool(r.eligible_v2)) for r in el.itertuples()}, el


def prep():
    ep, ev = load_events()
    cty = counties().set_index("fips")
    elig, el = eligibility()
    pv = ev[ev.pilot]
    rows, onsets = [], []
    for e in pv.itertuples():
        eps = ep[ep.event_id == e.event_id]
        first = eps.groupby("fips").onset.min()
        for f, on in first.items():
            ok, ok2 = elig.get((f, e.year), (False, False))
            if not ok or f not in cty.index:
                continue
            tz = cty.loc[f, "tzid"]
            a = to_local(on, tz) - pd.Timedelta(hours=6)
            b = min(to_local(e.start, tz) + pd.Timedelta(hours=72), END)
            if b < a:
                continue
            rows.append({"event_id": e.event_id, "fips": f, "w0": hidx(a), "w1": hidx(b), "onset_local": to_local(on, tz),
                         "start_local": to_local(e.start, tz), "eligible_v2": ok2, "year": e.year})
            ol = to_local(on, tz)
            onsets.append({"fips": f, "hod": ol.hour, "season": (ol.month % 12) // 3})
    ar = pd.DataFrame(rows)
    ar.to_parquet(os.path.join(SCR, "analysis_windows.parquet"), index=False)
    pd.DataFrame(onsets).to_csv(os.path.join(SCR, "pilot_onsets.csv"), index=False)
    s = {"pilot_events": int(len(pv)), "pilot_events_by_year": pv.groupby("year").size().to_dict(),
         "events_with_eligible_outage_county": int(ar.event_id.nunique()),
         "events_with_eligible_outage_county_by_year": ar.groupby("year").event_id.nunique().to_dict(),
         "eligible_outage_county_windows": int(len(ar)),
         "pilot_episode_counties": int(ep[ep.event_id.isin(pv.event_id)].fips.nunique()),
         "eligible_county_years": el.groupby("year").eligible.sum().to_dict()}
    dump(s, "analysis-windows-summary.json")
    print(json.dumps(s, indent=1, default=str))


def panel_arrays(cols):
    pn = pd.read_parquet(os.path.join(P, "panel.parquet"), columns=["fips"] + cols)
    pr = pd.read_parquet(os.path.join(P, "predictions.parquet"))
    fips = pn.fips.values
    starts = {f: i for f, i in zip(*np.unique(fips, return_index=True))}
    return pn, pr, starts


def window_rows(ar, starts):
    idx, ev, fp = [], [], []
    for r in ar.itertuples():
        if r.fips not in starts:
            continue
        s = starts[r.fips]
        ii = np.arange(s + r.w0, s + r.w1 + 1)
        idx.append(ii)
        ev.append(np.full(len(ii), r.event_id))
        fp.append(np.full(len(ii), r.fips))
    return np.concatenate(idx), np.concatenate(ev), np.concatenate(fp)


def ols_boot(X, Y, groups, rng, nb=NB):
    """OLS of each column of Y on X; event bootstrap via per-group sufficient statistics."""
    ug, gi = np.unique(groups, return_inverse=True)
    G, k = len(ug), X.shape[1]
    XtX = np.zeros((G, k, k))
    XtY = np.zeros((G, k, Y.shape[1]))
    for j in range(k):
        for l in range(k):
            XtX[:, j, l] = np.bincount(gi, weights=X[:, j] * X[:, l], minlength=G)
        for m in range(Y.shape[1]):
            XtY[:, j, m] = np.bincount(gi, weights=X[:, j] * Y[:, m], minlength=G)
    beta = np.linalg.solve(XtX.sum(0), XtY.sum(0))
    boots = np.zeros((nb, k, Y.shape[1]))
    for b in range(nb):
        w = np.bincount(rng.integers(G, size=G), minlength=G).astype(float)
        A = np.tensordot(w, XtX, 1)
        boots[b] = np.linalg.solve(A, np.tensordot(w, XtY, 1))
    return beta, boots, G


def ci(a):
    return [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]


def e1_block(y, mus, on, st, ev, rng, extra=None):
    X = np.column_stack([np.ones(len(y)), on / 1e4, st / 1e4] + ([] if extra is None else extra))
    Y = np.column_stack([y - mus[k] for k in INSTR])
    beta, boots, G = ols_boot(X, Y, ev, rng)
    out = {"n_rows": int(len(y)), "n_events": int(G)}
    for m, k in enumerate(INSTR):
        out[k] = {"beta_on": float(beta[1, m]), "beta_on_ci95": ci(boots[:, 1, m]),
                  "beta_st": float(beta[2, m]), "beta_st_ci95": ci(boots[:, 2, m]),
                  "intercept": float(beta[0, m])}
        if extra is not None:
            out[k]["extra_coefs"] = [float(v) for v in beta[3:, m]]
            out[k]["extra_ci95"] = [ci(boots[:, 3 + j, m]) for j in range(len(extra))]
        with np.errstate(divide="ignore", invalid="ignore"):
            ratio = boots[:, 2, m] / boots[:, 1, m]
        out[k]["S1_ratio"] = float(beta[2, m] / beta[1, m])
        out[k]["S1_ratio_ci95"] = ci(ratio[np.isfinite(ratio)])
    return out


def e1_fe(pn, rng):
    cty = counties().set_index("fips")
    yr = pn.hour.dt.year
    m = pn.eligible.values & yr.between(2022, 2024).values & np.isfinite(pn.onset3.values) & np.isfinite(pn.stock.values)
    d = pn.loc[m, ["fips", "hour", "how", "y", "onset3", "stock"]]
    div = d.fips.map(cty.division).fillna(0).astype(int).values
    fe1 = pd.factorize(d.fips.values.astype(np.int64) * 1000 + d.how.values)[0]
    fe2 = pd.factorize(div.astype(np.int64) * 100000 + (d.hour.dt.normalize() - START).dt.days.values)[0]
    X = np.column_stack([d.onset3.values / 1e4, d.stock.values / 1e4]).astype(float)
    beta, se, n, it = ppml_hdfe(d.y.values.astype(float), X, [fe1, fe2], d.fips.values)
    return {"beta_on": float(beta[0]), "beta_on_ci95": [float(beta[0] - 1.96 * se[0]), float(beta[0] + 1.96 * se[0])],
            "beta_st": float(beta[1]), "beta_st_ci95": [float(beta[1] - 1.96 * se[1]), float(beta[1] + 1.96 * se[1])],
            "n_rows_used": n, "n_rows_input": int(m.sum()), "irls_iters": it, "se_type": "county-clustered",
            "scale": "log-rate per 10,000 customers"}


def placebo_R(pn, pr, starts, ar, prim, radius, rng):
    ep, ev = load_events()
    cty = counties().set_index("fips")
    elig, _ = eligibility()
    y = pn.y.values.astype(float)
    frac = pn.frac.values
    mu = pr["mu" + prim].values.astype(float)
    cust = mcc()
    evs = ev[ev.pilot & ev.event_id.isin(ar.event_id.unique())]
    elig_f = {}
    for (f, yy), (ok, _) in elig.items():
        if ok:
            elig_f.setdefault(yy, set()).add(f)
    lat, lon = cty.lat, cty.lon
    recs = []
    for e in evs.itertuples():
        epc = set(ep.loc[ep.event_id == e.event_id, "fips"])
        cands = [f for f in elig_f.get(e.year, ()) if f in starts and f not in epc]
        if cands:
            d = haversine(e.lat, e.lon, lat.loc[cands].values, lon.loc[cands].values)
            cands = [f for f, dd in zip(cands, d) if dd <= radius]
        outc = ar.loc[ar.event_id == e.event_id, "fips"].tolist()
        for grp, fl in (("outage", outc), ("placebo", cands)):
            for f in fl:
                tz = cty.loc[f, "tzid"]
                s0 = to_local(e.start, tz)
                i0 = starts[f] + hidx(s0)
                if hidx(s0) + 23 > NH - 1:
                    continue
                if grp == "placebo":
                    a, b = i0 - 6, min(i0 + 72, starts[f] + NH - 1)
                    pk = np.nanmax(frac[a:b + 1]) if b >= a else np.nan
                    if not (pk < 0.01):
                        continue
                sl = slice(i0, i0 + 24)
                if not np.all(np.isfinite(mu[sl])):
                    continue
                pop = cty.loc[f, "pop"]
                recs.append({"event_id": e.event_id, "grp": grp, "fips": f, "excess": float(np.sum(y[sl] - mu[sl])),
                             "pophours": float(pop * 24 / 1e5)})
    r = pd.DataFrame(recs)
    agg = r.groupby(["event_id", "grp"])[["excess", "pophours"]].sum().unstack(fill_value=0.0)
    E = agg.index.values
    exO, exP = agg[("excess", "outage")].values, agg[("excess", "placebo")].values if ("excess", "placebo") in agg else np.zeros(len(E))
    phO, phP = agg[("pophours", "outage")].values, agg[("pophours", "placebo")].values if ("pophours", "placebo") in agg else np.zeros(len(E))

    def R(w):
        o = (w @ exO) / (w @ phO)
        p = (w @ exP) / (w @ phP) if (w @ phP) > 0 else np.nan
        return p / o, o, p
    w1 = np.ones(len(E))
    Rv, o, p = R(w1)
    bs = np.array([R(np.bincount(rng.integers(len(E), size=len(E)), minlength=len(E)).astype(float))[0] for _ in range(NB)])
    return {"R": float(Rv), "R_ci95": ci(bs[np.isfinite(bs)]), "outage_excess_per_100k_per_h": float(o),
            "placebo_excess_per_100k_per_h": float(p), "n_events": int(len(E)),
            "n_placebo_counties_event_pairs": int((r.grp == "placebo").sum()),
            "n_outage_county_event_pairs": int((r.grp == "outage").sum()),
            "events_with_placebo": int((phP > 0).sum()), "radius_km": radius, "instrument": prim}


def warnings_nonweather(ar):
    ep, ev = load_events()
    cty = counties()
    st2fips = {}
    for r in cty.itertuples():
        st2fips.setdefault(r.state_abbr, r.fips // 1000)
    zc = pd.concat([pd.read_csv(os.path.join(SCR, f), sep="|", header=None, dtype=str) for f in os.listdir(SCR)
                    if f.startswith("bp") and f.endswith(".dbx")])
    zc["ugc"] = zc[0] + "Z" + zc[1].str.zfill(3)
    zmap = zc.groupby("ugc")[6].apply(lambda s: set(int(x) for x in s if str(x).isdigit())).to_dict()
    w = pd.read_parquet(os.path.join(SCR, "warnings_W.parquet"))
    pv = ev[ev.pilot & ev.event_id.isin(ar.event_id.unique())]
    epp = ep[ep.event_id.isin(pv.event_id)]
    # county -> list of (issued, expired)
    recs = []
    for r in w.itertuples():
        u = r.NWS_UGC
        if not isinstance(u, str) or len(u) != 6:
            continue
        if u[2] == "C":
            sf = st2fips.get(u[:2])
            if sf is None:
                continue
            fl = [sf * 1000 + int(u[3:])]
        else:
            fl = zmap.get(u, ())
        for f in fl:
            recs.append((f, r.ISSUED, r.EXPIRED))
    wc = pd.DataFrame(recs, columns=["fips", "iss", "exp"])
    wc = wc[wc.fips.isin(epp.fips.unique())]
    byc = {f: g for f, g in wc.groupby("fips")}
    nonw = []
    for e in pv.itertuples():
        clean = True
        for r in epp[epp.event_id == e.event_id].itertuples():
            g = byc.get(r.fips)
            if g is None:
                continue
            a, b = r.onset - pd.Timedelta(hours=12), r.onset + pd.Timedelta(hours=12)
            if ((g.iss <= b) & (g.exp >= a)).any():
                clean = False
                break
        if clean:
            nonw.append(e.event_id)
    return nonw, pv


def co_arm(pn, starts, rng):
    ep, ev = load_events()
    cty = counties().set_index("fips")
    elig, _ = eligibility()
    r424 = pd.read_parquet(os.path.join(SCR, "nfirs", "rows_424.parquet")).dropna(subset=["fips", "hour"])
    r424["fips"] = r424.fips.astype(int)
    c424 = r424.groupby(["fips", "hour"]).size()
    out = pn.out.values
    nonout = pn.nonout.values
    w = pd.read_parquet(os.path.join(SCR, "weather_daily.parquet")).set_index(["fips", "date"])
    pv = ev[ev.pilot].copy()
    single = []
    for e in pv.itertuples():
        eps = ep[ep.event_id == e.event_id]
        if (eps.onset.max() - e.start) <= pd.Timedelta(hours=24) and eps.fips.is_unique:
            single.append(e.event_id)
    hours = pd.date_range(START, END, freq="h")
    y424 = {}

    def county424(f):
        if f not in y424:
            a = np.zeros(NH)
            if f in c424.index.get_level_values(0):
                s = c424.loc[f]
                ii = hours.get_indexer(s.index)
                ok = ii >= 0
                a[ii[ok]] = s.values[ok]
            y424[f] = a
        return y424[f]

    def base28(f, day_idx0):
        """mean daily 424 over the previous 28 non-outage days before local day index day_idx0 (hours/24)."""
        a = county424(f)
        s = starts[f]
        vals = []
        d = day_idx0 - 1
        while len(vals) < 28 and d >= 0 and day_idx0 - d <= 120:
            sl = slice(s + d * 24, s + d * 24 + 24)
            if np.all(nonout[sl]):
                vals.append(a[d * 24:(d + 1) * 24].sum())
            d -= 1
        return np.mean(vals) if vals else np.nan

    rows, qual = [], []
    for eid in single:
        e = pv[pv.event_id == eid].iloc[0]
        cl = [f for f in ep.loc[ep.event_id == eid, "fips"] if elig.get((f, e.year), (False, False))[0] and f in starts]
        crow = []
        for f in cl:
            tz = cty.loc[f, "tzid"]
            s0 = hidx(to_local(e.start, tz))
            if s0 + 240 > NH:
                continue
            a = county424(f)
            b = base28(f, s0 // 24)
            for d in range(1, 11):
                sl = slice(starts[f] + s0 + 24 * (d - 1), starts[f] + s0 + 24 * d)
                so = float(np.nanmean(out[sl]))
                yy = float(a[s0 + 24 * (d - 1): s0 + 24 * d].sum())
                mid = (START + pd.Timedelta(hours=s0 + 24 * (d - 1) + 12)).normalize()
                wr = w.loc[(f, mid)] if (f, mid) in w.index else None
                crow.append({"event_id": eid, "fips": f, "d": d, "stillout": so, "y": yy,
                             "tmin": float(wr.tmin) if wr is not None else np.nan,
                             "snow": float(wr.snow_depth) if wr is not None else np.nan,
                             "base": b, "pop": float(cty.loc[f, "pop"])})
        if not crow:
            continue
        cr = pd.DataFrame(crow)
        so_after2 = cr.loc[cr.d >= 3, "stillout"].sum()
        qual.append({"event_id": eid, "stillout_custdays_after_day2": float(so_after2), "n_counties": len(cl)})
        if so_after2 >= 50000:
            rows.append(cr)
    q = pd.DataFrame(qual)
    res = {"single_onset_pilot_events": len(single),
           "single_onset_with_eligible_counties": int(len(q)),
           "co_events_ge50k_custdays_after_day2": int(len(rows))}
    if not rows:
        res["verdict"] = "INSUFFICIENT (no qualifying events)"
        return res
    d = pd.concat(rows, ignore_index=True)
    d = d[(d.stillout > 0) & d.tmin.notna() & d.snow.notna()]
    tot = d.groupby("event_id").y.sum()
    d = d[d.event_id.isin(tot[tot > 0].index)]
    res["co_events_used_nonzero"] = int(d.event_id.nunique())
    res["co_county_days"] = int(len(d))
    res["co_424_total"] = float(d.y.sum())

    def fit(dd):
        ev_codes, evu = pd.factorize(dd.event_id)
        n = len(dd)
        D = sp.csr_matrix((np.ones(n), (np.arange(n), ev_codes)), shape=(n, len(evu)))
        Xc = sp.csr_matrix(np.column_stack([dd.d.values, dd.tmin.values, dd.snow.values]).astype(float))
        X = sp.hstack([D, Xc]).tocsr()
        b, _, _ = irls(X, dd.y.values.astype(float), offset=np.log(dd.stillout.values))
        return b[len(evu)]
    beta = fit(d)
    evs = d.event_id.unique()
    byev = {k: g for k, g in d.groupby("event_id")}
    bs = []
    for _ in range(NB):
        pick = rng.choice(evs, size=len(evs), replace=True)
        dd = pd.concat([byev[k].assign(event_id=f"{k}_{i}") for i, k in enumerate(pick)], ignore_index=True)
        try:
            bs.append(fit(dd))
        except np.linalg.LinAlgError:
            continue
    bci = ci(np.array(bs))
    res.update({"beta_age_per_day": float(beta), "beta_age_ci95": bci, "ci_width": bci[1] - bci[0], "n_boot_ok": len(bs)})
    # excess per 100k per day, outage county-days vs snowstorm placebo county-days
    d_all = pd.concat(rows, ignore_index=True)
    d_all = d_all[d_all.base.notna()]
    out_ex = float(((d_all.y - d_all.base) * 1e5 / d_all["pop"]).mean())
    snow_rows = []
    yrs = pn.hour.dt.year.values
    for f, s in starts.items():
        if f not in cty.index:
            continue
        for yy in (2022, 2023, 2024):
            if not elig.get((f, yy), (False, False))[0] or (f not in w.index.get_level_values(0)):
                continue
            wf = w.loc[f].sort_index()
            sd = wf.snow_depth
            inc = sd - sd.shift(1)
            days = inc[(inc >= 0.10) & (inc.index.year == yy)].index
            for day in days:
                di = int((day - START) / pd.Timedelta(days=1))
                sl = slice(s + di * 24, s + di * 24 + 24)
                if np.nanmax(pn.frac.values[sl]) >= 0.005:
                    continue
                b = base28(f, di)
                if np.isnan(b):
                    continue
                yv = county424(f)[di * 24:(di + 1) * 24].sum()
                snow_rows.append({"fips": f, "date": day, "y": yv, "base": b, "pop": float(cty.loc[f, "pop"])})
    sr = pd.DataFrame(snow_rows)
    pl_ex = float(((sr.y - sr.base) * 1e5 / sr["pop"]).mean()) if len(sr) else np.nan
    res.update({"outage_excess_424_per_100k_per_day": out_ex, "snowstorm_placebo_excess_424_per_100k_per_day": pl_ex,
                "snowstorm_placebo_county_days": int(len(sr)),
                "placebo_to_outage_ratio": float(pl_ex / out_ex) if out_ex else np.nan})
    kill = res["beta_age_per_day"] <= -0.10 and bci[1] < 0
    under = res["ci_width"] > 0.20
    supp = bci[0] > -0.05 and res["placebo_to_outage_ratio"] < 0.5 if np.isfinite(res["placebo_to_outage_ratio"]) else False
    res["verdict"] = "KILL 'no decay'" if kill else "UNDERPOWERED" if under else "SUPPORTED" if supp else "NOT SUPPORTED"
    return res


def run():
    rng = np.random.default_rng(SEED)
    ar = pd.read_parquet(os.path.join(SCR, "analysis_windows.parquet"))
    iv = json.load(open(os.path.join(DERIVED, "instrument-validity.json")))
    prim = iv["primary_instrument"]
    cols = ["hour", "how", "y", "out", "frac", "nonout", "onset3", "stock", "onset6", "stock6", "eligible", "eligible_v2"]
    pn, pr, starts = panel_arrays(cols)
    idx, ev, fp = window_rows(ar, starts)
    mus = {k: pr["mu" + ("Tf" if False else k)].values.astype(float)[idx] for k in INSTR}
    mus["T"] = pr["muT"].values.astype(float)[idx]
    y = pn.y.values.astype(float)[idx]
    on, st = pn.onset3.values[idx].astype(float), pn.stock.values[idx].astype(float)
    ok = np.isfinite(on) & np.isfinite(st) & np.all([np.isfinite(mus[k]) for k in INSTR], axis=0)
    res = {"primary_instrument": prim, "analysis_rows_total": int(len(idx)), "analysis_rows_common": int(ok.sum()),
           "analysis_rows_dropped_missing": int((~ok).sum())}
    sel = lambda a: a[ok]  # noqa: E731
    E1 = e1_block(sel(y), {k: sel(mus[k]) for k in INSTR}, sel(on), sel(st), sel(ev), rng)
    res["E1"] = E1
    bp = E1[prim]["beta_on"]
    dev = {k: abs(E1[k]["beta_on"] - bp) / abs(bp) for k in INSTR}
    others = [k for k in INSTR if k != prim]
    maxdev = max(dev[k] for k in others)
    pair = max(abs(E1[a]["beta_on"] - E1[b]["beta_on"]) for a in INSTR for b in INSTR) / abs(bp)
    fe = e1_fe(pn, rng)
    res["E1_FE"] = fe
    same_sign = np.sign(fe["beta_on"]) == np.sign(bp)
    res["K3"] = {"rel_dev_from_primary_pct": {k: 100 * dev[k] for k in INSTR}, "max_rel_dev_pct": 100 * maxdev,
                 "max_pairwise_range_pct_of_primary": 100 * pair, "E1_FE_sign_agrees": bool(same_sign),
                 "category": ("KILL (instrument-dependent)" if maxdev > 0.25 or not same_sign else
                              "instrument-sensitive" if maxdev > 0.15 else "invariant")}
    R = placebo_R(pn, pr, starts, ar, prim, 250.0, rng)
    res["R"] = R
    lo, hi = E1[prim]["beta_on_ci95"]
    k1_ci = lo <= 0 <= hi
    res["K1"] = {"E1_ci_includes_0": bool(k1_ci), "R_ge_0.5": bool(R["R"] >= 0.5),
                 "verdict": "KILL" if (k1_ci or R["R"] >= 0.5) else "PASS"}
    s1 = E1[prim]
    res["S1"] = {"ratio": s1["S1_ratio"], "ratio_ci95": s1["S1_ratio_ci95"],
                 "claim_onset_not_stock": bool(s1["S1_ratio"] < 0.5 and s1["S1_ratio_ci95"][1] < 1)}
    cty = counties().set_index("fips")
    sh = cty.share20
    uc = np.unique(sel(fp))
    z_mu, z_sd = sh.loc[uc].mean(), sh.loc[uc].std()
    z = (pd.Series(sel(fp)).map(sh).values - z_mu) / z_sd
    S2 = e1_block(sel(y), {k: sel(mus[k]) for k in INSTR}, sel(on), sel(st), sel(ev), rng,
                  extra=[z, (sel(on) / 1e4) * z])
    res["S2"] = {"interaction_onset_x_share20z": S2[prim]["extra_coefs"][1], "ci95": S2[prim]["extra_ci95"][1],
                 "share20_mean": float(z_mu), "share20_sd": float(z_sd), "n_counties": int(len(uc)),
                 "claim_moderation": bool(not (S2[prim]["extra_ci95"][1][0] <= 0 <= S2[prim]["extra_ci95"][1][1])),
                 "all_instruments": {k: {"coef": S2[k]["extra_coefs"][1], "ci95": S2[k]["extra_ci95"][1]} for k in INSTR}}
    nonw, pv = warnings_nonweather(ar)
    m3 = np.isin(sel(ev), nonw)
    res["S3"] = {"non_weather_events": int(len(nonw)), "non_weather_event_ids": [int(x) for x in nonw],
                 "non_weather_events_with_rows": int(len(np.unique(sel(ev)[m3])))}
    if res["S3"]["non_weather_events_with_rows"] >= 10:
        S3 = e1_block(sel(y)[m3], {k: sel(mus[k])[m3] for k in INSTR}, sel(on)[m3], sel(st)[m3], sel(ev)[m3], rng)
        res["S3"]["E1"] = S3
        l3, h3 = S3[prim]["beta_on_ci95"]
        res["S3"]["verdict"] = "CLAIM" if not (l3 <= 0 <= h3) else "NO CLAIM (interval includes 0)"
    else:
        res["S3"]["verdict"] = "INSUFFICIENT (< 10 non-weather events)"
    res["CO"] = co_arm(pn, starts, rng)
    # development variants (decisions unchanged)
    on6, st6 = pn.onset6.values[idx].astype(float), pn.stock6.values[idx].astype(float)
    ok1 = ok & np.isfinite(on6) & np.isfinite(st6)
    res["V1_onset_lags_0_5"] = e1_block(y[ok1], {k: mus[k][ok1] for k in INSTR}, on6[ok1], st6[ok1], ev[ok1], rng)
    v2c = set(map(tuple, ar.loc[ar.eligible_v2, ["event_id", "fips"]].values))
    m2 = ok & np.array([(e, f) in v2c for e, f in zip(ev, fp)])
    res["V2_eligibility_ge25"] = e1_block(y[m2], {k: mus[k][m2] for k in INSTR}, on[m2], st[m2], ev[m2], rng)
    res["V3_placebo_radius_150km"] = placebo_R(pn, pr, starts, ar, prim, 150.0, rng)
    dump(res, "estimates.json")
    print(json.dumps(res, indent=1, default=str))


def smoke():
    """Execution-validity check 3: run every estimation component on one event with the fitted instruments."""
    rng = np.random.default_rng(SEED)
    ar = pd.read_parquet(os.path.join(SCR, "analysis_windows.parquet"))
    counts = ar.groupby("event_id").size().sort_values(ascending=False)
    eid = int(counts.index[0])
    ar1 = ar[ar.event_id == eid]
    cols = ["hour", "how", "y", "out", "frac", "nonout", "onset3", "stock", "onset6", "stock6", "eligible", "eligible_v2"]
    pn, pr, starts = panel_arrays(cols)
    idx, ev, fp = window_rows(ar1, starts)
    mus = {"T": pr.muT.values[idx].astype(float), "G": pr.muG.values[idx].astype(float), "L": pr.muL.values[idx].astype(float)}
    y = pn.y.values[idx].astype(float)
    on, st = pn.onset3.values[idx].astype(float), pn.stock.values[idx].astype(float)
    ok = np.isfinite(on) & np.isfinite(st) & np.all([np.isfinite(mus[k]) for k in INSTR], axis=0)
    X = np.column_stack([np.ones(ok.sum()), on[ok] / 1e4, st[ok] / 1e4])
    fin = {}
    for k in INSTR:
        b = np.linalg.lstsq(X, y[ok] - mus[k][ok], rcond=None)[0]
        fin[k] = bool(np.all(np.isfinite(b)))
    Rr = placebo_R(pn, pr, starts, ar1, "G", 250.0, rng)
    out = {"event_id": eid, "n_counties": int(len(ar1)), "n_rows": int(len(idx)), "n_rows_common": int(ok.sum()),
           "regression_finite": fin, "placebo_component_ran": bool(np.isfinite(Rr["outage_excess_per_100k_per_h"])),
           "pass": bool(all(fin.values()) and ok.sum() > 0),
           "note": "Only success flags and row counts are recorded; no estimate from the smoke run is used or reported."}
    f = os.path.join(DERIVED, "execution-validity.json")
    d = json.load(open(f)) if os.path.exists(f) else {}
    d["check3_smoke_run"] = out
    json.dump(d, open(f, "w"), indent=1, default=str)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    {"prep": prep, "run": run, "smoke": smoke}[sys.argv[1]]()
