"""EXPLORATORY, post-unseal; cannot change the verdict. D1: the five most influential events per block for the primary
(leave-one-event-out change of event_rho L per 100k customers out) in B1, B2 with and without the A1.1 completeness
rule, with dates, counties, customers out, active NWS warnings, observed and L-expected 353 counts by segment in the
outage and placebo windows, and the event's placebo ratio; and a forensic of B2 event 20250310.

Inputs: saved window matrices (pool_353_primary), item3_did.json, 2025 353 rows (rows_353_2025.parquet), 2025 daily
incident counts excluding INC_TYPE 321/353 (A1.1 pulls) and all-incident counts (L features), the 2023-2024 A1.1
references, the EAGLE-I hourly 2025 build and the IEM VTEC warnings table. No NFIRS query.
"""
import json
import os
import sys

import numpy as np
import pandas as pd
from scipy.stats import poisson

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import post_unseal_diag_common as D  # noqa: E402

C, S = D.C, D.S
BLOCKS = ("B1", "B2_rule", "B2_norule")
FOCUS = 20250310
iP = [S.SEGN.index(s) for s in S.POST]


def seg_table(f, i):
    """Per segment for event row i: outage O, E, placebo O, E, placebo relative excess used (rho), event tau."""
    XO, MO, XP, MP, evt = f["XO"][i, 0, :, 0], f["MO"][i, 0, :, 0], f["XP"][i, :, 0], f["MP"][i, :, 0], f["evt"][i, 0, :, 0]
    pool = np.nan_to_num(f["XP"][:, :, 0].sum(0) / np.where(f["MP"][:, :, 0].sum(0) > 0, f["MP"][:, :, 0].sum(0), np.nan))
    out = {}
    for j, s in enumerate(S.SEGN):
        fb = not MP[j] > 0
        rho = float(pool[j]) if fb else float(XP[j] / MP[j])
        out[s] = {"outage_observed": float(XO[j] + MO[j]), "outage_expected_L": float(MO[j]),
                  "placebo_observed": float(XP[j] + MP[j]), "placebo_expected_L": float(MP[j]),
                  "placebo_relative_excess_rho": rho, "rho_is_pooled_fallback": bool(fb),
                  "outage_expected_times_rho": float(MO[j] * rho), "event_tau": float(evt[j])}
    post = {k: float(sum(out[s][k] for s in S.POST)) for k in ("outage_observed", "outage_expected_L", "placebo_observed",
                                                              "placebo_expected_L", "outage_expected_times_rho", "event_tau")}
    out["post_-6_72"] = post
    return out


def event_detail(ws, f, i, e, meta, names, wt):
    g = ws[ws.event_id == e]
    O, P = g[g.role == "O"], g[g.role == "P"]
    cty = []
    for r in O.itertuples():
        on = pd.Timestamp(r.onset_utc)
        cty.append({"fips": int(r.fips), "county": names.get(int(r.fips)), "onset_utc": str(on), "onset_local": r.onset_local,
                    "peak_customers_out_0_72": float(r.peak_out), "customers_out_at_onset": float(r.out0),
                    "peak_fraction_out": float(r.peakfrac),
                    "warnings_pm12h": D.active_warnings(wt, int(r.fips), on - pd.Timedelta(hours=12), on + pd.Timedelta(hours=12))})
    plc = []
    for r in P.itertuples():
        on = pd.Timestamp(r.onset_utc)
        plc.append({"fips": int(r.fips), "county": names.get(int(r.fips)), "dist_km": float(r.dist_km),
                    "peak_fraction_out": float(r.peakfrac),
                    "warnings_pm12h": D.active_warnings(wt, int(r.fips), on - pd.Timedelta(hours=12), on + pd.Timedelta(hours=12))})
    return {"event_id": int(e), **meta.get(int(e), {}), "customers_out_peak_sum": float(f["N"][i, 0]),
            "outage_counties": cty, "placebo_counties": plc,
            "hazard_warned_any_outage_county": bool(any(c["warnings_pm12h"] for c in cty)),
            "event_rate_per_100k": float(1e5 * f["evt"][i, 0, iP, 0].sum() / f["N"][i, 0]) if f["N"][i, 0] > 0 else None,
            "segments": seg_table(f, i)}


def block_d1(b, wt, names):
    ws, XL, SL = D.load_block(b)
    chk, W = D.check_reproduces(b, ws, XL, SL)
    f = D.fit(ws, XL, SL, W)
    ev = f["ev_ids"]
    E = len(ev)
    r_l, _, _ = S.rate_under(f, 1.0 - np.eye(E), 0)
    full = D.rate_full(f)
    infl = full - r_l
    top = np.argsort(-np.abs(infl))[:5]
    x3 = D.item3(b)
    frozen_top = [d["event_id"] for d in x3["event_rho"]["leverage_robust"]["L"]["most_influential_events"]]
    meta = {int(d["event_id"]): {k: d[k] for k in ("start_utc", "states", "max_peak")} for d in x3["per_event"]}
    rows = []
    for i in top:
        d = event_detail(ws, f, i, int(ev[i]), meta, names, wt)
        d.update(rate_without=float(r_l[i]), change_when_dropped=float(r_l[i] - full), influence=float(infl[i]),
                 customers_out_share=float(f["N"][i, 0] / f["N"][:, 0].sum()))
        rows.append(d)
    # placebo-ratio screen: events whose post-segment subtraction MO * rho is driven by a tiny placebo expected count
    scr = []
    for i, e in enumerate(ev):
        t = seg_table(f, i)
        for s in S.POST:
            q = t[s]
            if not q["rho_is_pooled_fallback"] and q["placebo_expected_L"] < 0.5 and abs(q["placebo_relative_excess_rho"]) >= 5:
                scr.append({"event_id": int(e), "segment": s, **{k: q[k] for k in ("placebo_observed", "placebo_expected_L",
                                                                                  "placebo_relative_excess_rho",
                                                                                  "outage_expected_L", "outage_expected_times_rho")},
                            "loeo_change": float(r_l[i] - full)})
    return {"block": b, "desc": D.BLOCKS[b]["desc"], "reproduces_frozen_primary": chk, "estimate": full,
            "n_events": int(E), "top5_matches_frozen_most_influential": [int(ev[i]) for i in top] == frozen_top,
            "top5": rows, "placebo_ratio_screen": {
                "rule": "post segment with own placebo expected count < 0.5 and |rho| >= 5 (rho = placebo O/E - 1)",
                "n_event_segments": len(scr), "n_events": len({d['event_id'] for d in scr}), "rows": scr}}, (ws, XL, SL, f, W)


def daily(path):
    return C._daily(path) if os.path.exists(path) else pd.Series(dtype=float)


def forensic(fit_rule, fit_norule, wt, names):
    ws, XL, SL, f, W = fit_rule
    g = ws[ws.event_id == FOCUS]
    i = int(np.where(f["ev_ids"] == FOCUS)[0][0])
    fips_o = [int(x) for x in g[g.role == "O"].fips]
    fips_p = [int(x) for x in g[g.role == "P"].fips]
    on_local = pd.Timestamp(g[g.role == "O"].onset_local.min())
    res = {"event_id": FOCUS, "outage_counties": {f_: names.get(f_) for f_ in fips_o},
           "placebo_counties": {f_: names.get(f_) for f_ in fips_p}}
    # (1) hourly placebo and outage observed / expected in the window; where the placebo 353s fall
    rows = g.index.values
    Y = XL[rows] + SL[rows]
    hr = {}
    for j, r in enumerate(g.itertuples()):
        o, m = Y[j], SL[rows[j]]
        hit = [int(k) for k, v in zip(S.KS, o) if np.isfinite(v) and v > 0]
        hr[f"{r.role}_{int(r.fips)}"] = {"hours_with_353_k": hit, "counts": [float(o[S.KS == k][0]) for k in hit],
                                          "expected_L_by_segment": {s: float(np.nansum(m[S.K2S == S.SEGN.index(s)]))
                                                                    for s in S.SEGN},
                                          "observed_by_segment": {s: float(np.nansum(o[S.K2S == S.SEGN.index(s)]))
                                                                  for s in S.SEGN}}
    res["hourly_window"] = hr
    seg = seg_table(f, i)
    res["segments"] = seg
    # (2) Poisson plausibility of the placebo counts under L; the blow-up arithmetic
    pl = {}
    for s in S.SEGN:
        q = seg[s]
        pl[s] = {"placebo_observed": q["placebo_observed"], "placebo_expected_L": q["placebo_expected_L"],
                 "P_poisson_ge_observed": float(poisson.sf(q["placebo_observed"] - 1, q["placebo_expected_L"]))
                 if q["placebo_observed"] > 0 else 1.0}
    res["placebo_poisson"] = pl
    # (3) 353 rows in the four counties, onset -24 h .. +72 h (local), and a duplicate check
    r25 = pd.read_parquet(os.path.join(C.XC, "B2", "rows_353_2025.parquet"))
    r25 = r25[r25.fips.notna()].assign(fips=lambda d: d.fips.astype(int))
    a, b = on_local - pd.Timedelta(hours=26), on_local + pd.Timedelta(hours=74)
    sub = r25[r25.fips.isin(fips_o + fips_p) & (r25.hour >= a) & (r25.hour <= b)].sort_values("alarm_local")
    dup_keys = ["FDID", "alarm_local", "ZIP5", "PROP_USE"]
    res["rows_353_window"] = {"n": int(len(sub)), "by_county": sub.groupby("fips").size().astype(int).to_dict(),
                              "duplicate_rows_same_FDID_alarm_ZIP_PROPUSE": int(sub.duplicated(dup_keys).sum()),
                              "duplicate_OBJECTID": int(sub.OBJECTID.duplicated().sum()),
                              "aid_codes": sub.AID.value_counts().to_dict(),
                              "rows": sub[["OBJECTID", "fips", "FDID", "ZIP5", "PROP_USE", "AID", "alarm_local"]].astype(str)
                              .to_dict("records")}
    yr = r25[r25.fips.isin(fips_o + fips_p)]
    res["rows_353_2025_county_totals"] = yr.groupby("fips").size().astype(int).to_dict()
    res["rows_353_2025_duplicates_same_FDID_alarm_ZIP_PROPUSE_in_these_counties"] = int(yr.duplicated(dup_keys).sum())
    # (4) NFIRS reporting completeness: daily counts excluding INC_TYPE 321/353 (A1.1 pulls) and all-incident counts
    comp = {}
    days = pd.date_range(on_local.normalize() - pd.Timedelta(days=35), on_local.normalize() + pd.Timedelta(days=10))
    for f_ in fips_o + fips_p:
        c25 = daily(os.path.join(C.XC, "B2", "completeness", "county", f"{f_}_2025.json"))
        c24 = daily(os.path.join(C.COMPLETE_X, "county", f"{f_}_2024.json"))
        ai = daily(os.path.join(C.XC, "B2", "allinc", f"{f_}_2025.json"))
        x = c25.reindex(days, fill_value=0.0)
        base = x[(x.index >= on_local.normalize() - pd.Timedelta(days=35)) &
                 (x.index <= on_local.normalize() - pd.Timedelta(days=8))]
        win = x[(x.index >= on_local.normalize() - pd.Timedelta(days=1)) &
                (x.index <= on_local.normalize() + pd.Timedelta(days=3))]
        prior = c24.reindex(win.index - pd.DateOffset(years=1), fill_value=0.0)
        comp[f_] = {"county": names.get(f_), "median_daily_excl_321_353_days_-35_-8": float(base.median()),
                    "daily_excl_321_353_days_-1_+3": {str(k.date()): float(v) for k, v in win.items()},
                    "same_days_2024": [float(v) for v in prior.values],
                    "min_ratio_window_day_to_baseline_median": float(win.min() / base.median()) if base.median() > 0 else None,
                    "days_-35_+10_with_zero": int((x == 0).sum()),
                    "all_incident_daily_days_-1_+3": {str(k.date()): float(ai.get(k, 0.0)) for k in win.index}}
    res["reporting_completeness"] = comp
    # (5) EAGLE-I hourly records (2025 build): duplicates, missing hours, series around onset
    eh = pd.read_parquet(os.path.join(C.SCR, "exploratory", "eaglei_hourly", "eaglei_hourly_2025.parquet"),
                         filters=[("fips", "in", fips_o + fips_p)])
    eh["hour"] = pd.to_datetime(eh.hour)
    on_utc = pd.Timestamp(g[g.role == "O"].onset_utc.min())
    wa, wb = on_utc - pd.Timedelta(hours=24), on_utc + pd.Timedelta(hours=72)
    gaps = json.load(open(os.path.join(C.SCR, "exploratory", "eaglei_hourly", "gaps_2025.json")))["gaps"]
    ea = {}
    for f_ in fips_o + fips_p:
        h = eh[(eh.fips == f_) & (eh.hour >= wa) & (eh.hour <= wb)]
        full_h = pd.date_range(wa, wb, freq="h")
        ea[f_] = {"county": names.get(f_), "rows": int(len(h)), "hours_in_window": int(len(full_h)),
                  "duplicate_fips_hour": int(h.duplicated(["fips", "hour"]).sum()),
                  "hours_without_record": int(len(full_h.difference(h.hour))),
                  "max_out": float(h.out.max()) if len(h) else 0.0,
                  "first_hour_ge_5000": str(h[h.out >= 5000].hour.min()) if (h.out >= 5000).any() else None,
                  "out_at_onset_-2_to_+3": {str(int((t - on_utc) / pd.Timedelta(hours=1))): float(v)
                                            for t, v in zip(h.hour, h.out) if -2 <= (t - on_utc) / pd.Timedelta(hours=1) <= 3}}
    res["eaglei_hourly"] = {"counties": ea, "national_gap_hours_2025": gaps,
                            "national_gaps_in_window": [x for x in gaps if wa <= pd.Timestamp(x) <= wb]}
    # (6) what-if (exploratory): the event's placebo ratio replaced by the block's pooled ratio; eb_rho; drop it
    MP2 = f["MP"].copy()
    XP2 = f["XP"].copy()
    MP2[i], XP2[i] = 0.0, 0.0
    ff = S.fit_arrays(f["ev_ids"], f["XO"], f["MO"], XP2, MP2, f["N"], f["NN"], f["has"], W)
    rep_pool = S.did_report(ff, ["L"])["L"]["per_100k_customers_out"]
    keep = f["ev_ids"] != FOCUS
    fd = D.fit(ws[ws.event_id != FOCUS].reset_index(drop=True), XL[ws.event_id.values != FOCUS],
               SL[ws.event_id.values != FOCUS], S.boot_weights(int(keep.sum()), D.SEED + 300))
    rep_drop = S.did_report(fd, ["L"])["L"]["per_100k_customers_out"]
    fe = D.fit(ws, XL, SL, W, mode="eb_rho")
    res["what_if_B2_rule"] = {
        "frozen_estimate": D.rate_full(f),
        "event_uses_pooled_placebo_ratio": {"est": rep_pool["est"], "ci95_percentile": rep_pool["ci95"]},
        "event_dropped": {"est": rep_drop["est"], "ci95_percentile": rep_drop["ci95"],
                          "note": "bootstrap weights redrawn for 38 events (seed SEED + 300)"},
        "event_tau": {"event_rho": float(f["evt"][i, 0, iP, 0].sum()), "eb_rho": float(fe["evt"][i, 0, iP, 0].sum()),
                      "observed_minus_expected_no_placebo": float(f["XO"][i, 0, iP, 0].sum())}}
    res["L_calibration_by_county"] = county_calibration(fips_o + fips_p, names)
    ws2, _, _, f2, _ = fit_norule
    i2 = int(np.where(f2["ev_ids"] == FOCUS)[0][0])
    res["same_event_in_B2_norule"] = {"segments": seg_table(f2, i2),
                                      "placebo_counties": [int(x) for x in ws2[(ws2.event_id == FOCUS) & (ws2.role == "P")].fips]}
    return res


def county_calibration(fl, names):
    """Observed 353 (panel y) and summed L-expected per calendar year, development panel (2019-2024) and B2 panel (2025)."""
    import pyarrow.parquet as pq
    out = {}
    for panel, pred, p0 in ((C.PANEL_DEV, C.PRED_DEV, "2019-01-01"),
                            (os.path.join(C.XC, "B2", "panel.parquet"), os.path.join(C.XC, "B2", "predictions.parquet"),
                             "2024-06-01")):
        fp = pq.read_table(panel, columns=["fips"]).column("fips").to_numpy()
        uf, first = np.unique(fp, return_index=True)
        nhp = D.panel_nhp(panel)
        hrs = pd.date_range(p0, periods=nhp, freq="h")
        y = pq.read_table(panel, columns=["y"]).column("y").to_numpy()
        mu = pq.read_table(pred, columns=["muL"]).column("muL").to_numpy()
        for f_ in fl:
            j = np.where(uf == f_)[0]
            if not len(j):
                continue
            a = int(first[j[0]])
            yy, mm = y[a:a + nhp].astype(float), mu[a:a + nhp].astype(float)
            for yr in sorted(set(hrs.year)):
                sel = hrs.year == yr
                if panel != C.PANEL_DEV and yr != 2025:
                    continue
                out.setdefault(int(f_), {"county": names.get(int(f_))})[str(yr)] = {
                    "observed_353": float(np.nansum(yy[sel])), "expected_L": float(np.nansum(mm[sel])),
                    "hours_with_finite_L": int(np.isfinite(mm[sel]).sum())}
    return out


def md(out):
    L = ["## D1. Most influential events (leave-one-event-out) and the forensic of B2 event 20250310", "",
         f"*{D.LABEL}.*", "",
         "Influence = full-block primary minus the primary with the event dropped (frozen LOEO: bootstrap-free deletion "
         "weights). Counts are NFIRS 353 (aid given excluded) in the event's primary windows; E = L-expected; "
         "rho = the event's own placebo relative excess (placebo O/E − 1) in that segment, which event_rho multiplies by "
         "the outage expected count and subtracts. Warnings: VTEC W active within ±12 h of each county's onset.", ""]
    for b in BLOCKS:
        r = out["blocks"][b]
        L += [f"### {b}: {r['desc']}", "",
              f"Primary {r['estimate']:.4f} over {r['n_events']} events (loaded matrices reproduce the frozen estimate and "
              f"interval exactly: {r['reproduces_frozen_primary']['exact']}; top five equal the frozen "
              f"`most_influential_events`: {r['top5_matches_frozen_most_influential']}).", "",
              "| event | start (UTC) | outage counties (peak customers out) | customers out | warnings (outage) | "
              "placebo counties | rate without | change if dropped | event rate /100k |",
              "|---|---|---|---|---|---|---|---|---|"]
        for d in r["top5"]:
            oc = "; ".join(f"{c['county']} ({c['peak_customers_out_0_72']:,.0f})" for c in d["outage_counties"])
            wn = ",".join(sorted({p for c in d["outage_counties"] for p in c["warnings_pm12h"]})) or "none"
            pc = f"{len(d['placebo_counties'])}" + (f" ({d['placebo_counties'][0]['county']})" if len(d["placebo_counties"]) == 1 else "")
            L.append(f"| {d['event_id']} | {d['start_utc'][:16]} | {oc} | {d['customers_out_peak_sum']:,.0f} | {wn} | {pc} | "
                     f"{d['rate_without']:.2f} | {d['change_when_dropped']:+.2f} | {D.f2(d['event_rate_per_100k'])} |")
        L += ["", "Segments (outage O / E; placebo O / E; rho; subtraction E×rho; event tau):", ""]
        for d in r["top5"]:
            L.append(f"- **{d['event_id']}**: " + "; ".join(
                f"{s} {q['outage_observed']:.0f}/{q['outage_expected_L']:.2f}, P {q['placebo_observed']:.0f}/"
                f"{q['placebo_expected_L']:.3f}, rho {q['placebo_relative_excess_rho']:.2f}"
                f"{'*' if q['rho_is_pooled_fallback'] else ''}, E×rho {q['outage_expected_times_rho']:.2f}, "
                f"tau {q['event_tau']:.2f}" for s, q in d["segments"].items() if s != "post_-6_72")
                + f"; **post −6..72**: O {d['segments']['post_-6_72']['outage_observed']:.0f}, E "
                f"{d['segments']['post_-6_72']['outage_expected_L']:.2f}, tau {d['segments']['post_-6_72']['event_tau']:.2f}")
        sc = r["placebo_ratio_screen"]
        L += ["", f"(* = pooled-rho fallback.) Placebo-ratio screen ({sc['rule']}): {sc['n_event_segments']} event-segments "
                  f"in {sc['n_events']} events: " + ("; ".join(
                      f"{q['event_id']} {q['segment']} (placebo {q['placebo_observed']:.0f}/{q['placebo_expected_L']:.3f}, "
                      f"rho {q['placebo_relative_excess_rho']:.1f}, E×rho {q['outage_expected_times_rho']:.1f}, "
                      f"change if dropped {q['loeo_change']:+.2f})" for q in sc["rows"]) or "none") + ".", ""]
    fz = out["forensic_20250310"]
    s = fz["segments"]
    wi = fz["what_if_B2_rule"]
    comp = fz["reporting_completeness"]
    ea = fz["eaglei_hourly"]
    L += ["### Forensic: B2 event 20250310 (OK/TX, 2025-03-04)", "",
          f"Outage counties: {', '.join(fz['outage_counties'].values())}; the only primary placebo county: "
          f"{', '.join(fz['placebo_counties'].values())}.", "",
          "| segment | outage O | outage E | placebo O | placebo E | P(Poisson ≥ placebo O) | rho | E×rho | tau |",
          "|---|---|---|---|---|---|---|---|---|"]
    for k in S.SEGN:
        q, p = s[k], fz["placebo_poisson"][k]
        L.append(f"| {k} | {q['outage_observed']:.0f} | {q['outage_expected_L']:.3f} | {q['placebo_observed']:.0f} | "
                 f"{q['placebo_expected_L']:.4f} | {p['P_poisson_ge_observed']:.3g} | {q['placebo_relative_excess_rho']:.2f} | "
                 f"{q['outage_expected_times_rho']:.2f} | {q['event_tau']:.2f} |")
    L += ["",
          f"- **353 rows** in the four counties, onset −26..+74 h: {fz['rows_353_window']['n']} "
          f"(by county {fz['rows_353_window']['by_county']}); duplicate rows (same FDID, alarm time, ZIP, property use): "
          f"{fz['rows_353_window']['duplicate_rows_same_FDID_alarm_ZIP_PROPUSE']}; duplicate OBJECTID: "
          f"{fz['rows_353_window']['duplicate_OBJECTID']}. Placebo hours with a 353: "
          + "; ".join(f"{k}: k={v['hours_with_353_k']}" for k, v in fz["hourly_window"].items() if k.startswith("P_")) + ".",
          "- **NFIRS reporting (daily counts excluding 321/353)**, window days −1..+3 vs the day −35..−8 median: "
          + "; ".join(f"{v['county']}: median {v['median_daily_excl_321_353_days_-35_-8']:.0f}, window "
                      f"{list(v['daily_excl_321_353_days_-1_+3'].values())}, min ratio {D.f2(v['min_ratio_window_day_to_baseline_median'])}"
                      for v in comp.values()) + ".",
          "- **EAGLE-I hourly (2025 build)**, onset −24..+72 h: " + "; ".join(
              f"{v['county']}: {v['rows']}/{v['hours_in_window']} hours with a record, duplicates {v['duplicate_fips_hour']}, "
              f"max out {v['max_out']:,.0f}" for v in ea["counties"].values())
          + f". National collection-gap hours in the window: {ea['national_gaps_in_window'] or 'none'}.",
          "- **L calibration by county** (observed 353 / summed L-expected per year): " + "; ".join(
              f"{v['county']}: " + ", ".join(f"{yr} {q['observed_353']:.0f}/{q['expected_L']:.2f}"
                                           for yr, q in v.items() if yr != "county")
              for v in fz["L_calibration_by_county"].values()) + ".",
          f"- **What-if (exploratory)**: B2 (rule) primary {wi['frozen_estimate']:.4f}; with this event's placebo ratio "
          f"replaced by the block's pooled ratio {wi['event_uses_pooled_placebo_ratio']['est']:.4f} "
          f"{D.fci(wi['event_uses_pooled_placebo_ratio']['ci95_percentile'])}; event dropped "
          f"{wi['event_dropped']['est']:.4f} {D.fci(wi['event_dropped']['ci95_percentile'])}. Event tau: event_rho "
          f"{wi['event_tau']['event_rho']:.2f}, eb_rho {wi['event_tau']['eb_rho']:.2f}, observed − expected "
          f"{wi['event_tau']['observed_minus_expected_no_placebo']:.2f}.",
          f"- **Verdict of the forensic**: {out['forensic_conclusion']}", ""]
    return "\n".join(L)


def conclusion(fz):
    s = fz["segments"]
    worst = min(S.POST, key=lambda k: s[k]["event_tau"])
    q = s[worst]
    comp_ok = all((v["min_ratio_window_day_to_baseline_median"] or 0) >= 0.5 for v in fz["reporting_completeness"].values())
    dup = fz["rows_353_window"]["duplicate_rows_same_FDID_alarm_ZIP_PROPUSE"] + fz["rows_353_window"]["duplicate_OBJECTID"]
    ea_dup = sum(v["duplicate_fips_hour"] for v in fz["eaglei_hourly"]["counties"].values())
    pf = int(list(fz["placebo_counties"])[0])
    cal = fz["L_calibration_by_county"].get(pf, {})
    obs = sum(v["observed_353"] for k, v in cal.items() if k != "county")
    exp_ = sum(v["expected_L"] for k, v in cal.items() if k != "county")
    c25 = cal.get("2025", {})
    return (f"placebo-ratio blow-up, not a data defect found here. In {worst} the single placebo county has "
            f"{q['placebo_observed']:.0f} observed 353 against L-expected {q['placebo_expected_L']:.4f} (rho "
            f"{q['placebo_relative_excess_rho']:.1f}); multiplied by the outage expected count {q['outage_expected_L']:.3f} "
            f"this subtracts {q['outage_expected_times_rho']:.1f}, against {s['post_-6_72']['outage_observed']:.0f} observed and "
            f"{s['post_-6_72']['outage_expected_L']:.2f} expected rescues in the outage counties over −6..72. The tiny "
            f"placebo expectation is partly an L miscalibration in that county: {cal.get('county')} has "
            f"{c25.get('observed_353', float('nan')):.0f} observed vs {c25.get('expected_L', float('nan')):.2f} L-expected 353 in "
            f"2025 and {obs:.0f} vs {exp_:.2f} over 2019-2025 (ratio {obs / exp_:.1f}). "
            f"Reporting gap in the window days (every county's daily non-321/353 count ≥ 50% of its baseline median): "
            f"{'none found' if comp_ok else 'FOUND (see table)'}; duplicated 353 rows: {dup}; duplicated EAGLE-I county-hours: {ea_dup}.")


def main():
    wt = D.warnings_table()
    names = D.county_names()
    out = {"question": "D1: most influential events per block (primary LOEO) and the forensic of B2 event 20250310",
           "method": " ".join(__doc__.split()), "blocks": {}}
    fits = {}
    for b in BLOCKS:
        out["blocks"][b], fits[b] = block_d1(b, wt, names)
        print(b, "done", flush=True)
    fz = forensic(fits["B2_rule"], fits["B2_norule"], wt, names)
    out["forensic_20250310"] = fz
    out["forensic_conclusion"] = conclusion(fz)
    D.write_section("D1", out, md(out))


if __name__ == "__main__":
    main()
