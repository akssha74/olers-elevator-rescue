"""POST-UNSEAL AUDIT, task 2: feasibility of a 2019 block (exposure only; no NFIRS query, no outcome column read).

Same code paths as the study:
  events   frozen 2019-2024 build (scratch/events, events.episodes/link); 2019 block events = year 2019 with a county
           >= 20,000 customers out (the B1 rule of confirm.b1_events with the block's year). Sensitivity: rebuild of
           episodes/events with EAGLE-I 2018 context (2018 hourly from post_unseal_audit_hourly.py), for events that
           the 2019-01-01 left edge truncates.
  windows  strengthen.build_windows3 through strengthen.set_block (confirm.block_cfg('B1') with the 2019 block's
           years, hours and offsets; frozen development share20 cutpoints), DQ rule (MCC / ACS occupied >= 0.5),
           placebo rule (eligible, <= 250 km, peak fraction < 1%) and strengthen.select3. 2019 has no prior-year NFIRS
           layer, so eligibility is replaced by scenarios:
             S0_all_panel      every panel county eligible in 2019 (upper bound)
             S1_flag2020       the 2020 flag (2019 aggregates, incl. 2019 annual 353 counts: not outcome-blind)
             S2_flag2021       the 2021 flag (2020 aggregates; outcome-blind for 2019; stand-in for rule E19)
           Outputs of build_windows3 go to /tmp/post_unseal_audit/block2019/<scenario>/.
  instruments / weather / warnings
           finite shares of the frozen T, G, L predictions on 2019 panel rows (predictions.parquet) by month and at the
           2019 window hours; T lag coverage in Jan-Mar 2019; weather NaN shares on 2019 panel rows and the Open-Meteo
           mirror's 2019 files (HTTP HEAD); IEM VTEC table coverage and no-active-warning classification (confirm).

Writes the "task2" section of research/next-test-2019-audit.json.
"""
import json
import os
import sys
import time
import urllib.request

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common  # noqa: E402
import confirm as C  # noqa: E402
import events as evmod  # noqa: E402
from post_unseal_audit_2019_contamination import update_audit  # noqa: E402

S, est = C.S, C.est
TMP = "/tmp/post_unseal_audit"
TMP_SCR = os.path.join(TMP, "scr")
NHP = C.nhours("2019-01-01", "2025-01-01")
N19 = C.nhours("2019-01-01", "2020-01-01")
SCEN = ("S0_all_panel", "S1_flag2020", "S2_flag2021")


def link_hourly():
    """Symlink every EAGLE-I hourly year (study scratch 2019-2024, exploratory 2025, audit /tmp 2014-2018) into one
    folder so common.load_hourly (gap carry-forward unchanged) can load any span."""
    d = os.path.join(TMP_SCR, "eaglei_hourly")
    os.makedirs(d, exist_ok=True)
    src = {y: os.path.join(C.SCR, "eaglei_hourly") for y in range(2019, 2025)}
    src.update({y: os.path.join(TMP, "eaglei_hourly") for y in range(2014, 2019)})
    src[2025] = os.path.join(C.SCR, "exploratory", "eaglei_hourly")
    for y, s in src.items():
        for n in (f"eaglei_hourly_{y}.parquet", f"gaps_{y}.json"):
            dst = os.path.join(d, n)
            if not os.path.lexists(dst) and os.path.exists(os.path.join(s, n)):
                os.symlink(os.path.join(s, n), dst)
    return d


def load_hourly_any(years):
    old = common.SCR
    common.SCR = TMP_SCR
    try:
        return common.load_hourly(years)
    finally:
        common.SCR = old


def events_2019():
    ep, ev = est.load_events()
    ev = ev.copy()
    ev["pilot"] = (ev.year == 2019) & (ev.max_peak >= 20000)
    return ep, ev


def event_counts():
    ep, ev = events_2019()
    p = ev[ev.pilot]
    conus = ~p.states.str.contains(r"\b(?:AK|HI|PR|VI|GU)\b")
    epp = ep[ep.event_id.isin(p.event_id)]
    gaps = pd.to_datetime(json.load(open(os.path.join(C.SCR, "eaglei_hourly", "gaps_2019.json")))["gaps"])
    res = {"events_all_2019": int((ev.year == 2019).sum()), "events_pilot_definition_2019": int(len(p)),
           "events_pilot_definition_conus": int(conus.sum()),
           "events_pilot_definition_non_conus": p[~conus][["event_id", "start", "states"]].astype(str).values.tolist(),
           "by_month": {int(k): int(v) for k, v in p.groupby(p.start.dt.month).size().items()},
           "episodes_in_pilot_definition_events": int(len(epp)), "episode_counties": int(epp.fips.nunique()),
           "sum_event_max_peak_customers": float(p.max_peak.sum()),
           "median_event_max_peak_customers": float(p.max_peak.median()),
           "events_starting_first_24h_utc": int((p.start < pd.Timestamp("2019-01-02")).sum()),
           "events_starting_2019_12_31_utc": int((p.start >= pd.Timestamp("2019-12-31")).sum()),
           "eaglei_2019_gap_hours": int(len(gaps)),
           "eaglei_2019_gap_hours_on_2019_12_31": int((gaps >= pd.Timestamp("2019-12-31")).sum())}
    t0 = time.time()
    h, ng = load_hourly_any([2018, 2019, 2020])
    e2 = evmod.episodes(h, C.mcc())
    del h
    e2, v2 = evmod.link(e2, C.counties())
    v2["year"] = v2.start.dt.year
    p2 = v2[(v2.year == 2019) & (v2.max_peak >= 20000)]
    f_start = set(zip(p.start.astype(str), p.n_counties))
    s_start = set(zip(p2.start.astype(str), p2.n_counties))
    res["rebuild_with_2018_context"] = {
        "years_loaded": [2018, 2019, 2020], "gap_hours": ng,
        "events_pilot_definition_2019": int(len(p2)),
        "events_frozen_not_in_rebuild_(start,n_counties)": sorted(f_start - s_start),
        "events_rebuild_not_in_frozen_(start,n_counties)": sorted(s_start - f_start),
        "pilot_definition_events_starting_late_2018_spanning_into_2019": int(
            ((v2.year == 2018) & (v2.max_peak >= 20000) & (v2.end >= pd.Timestamp("2019-01-01"))).sum()),
        "secs": round(time.time() - t0, 1)}
    return res


def eligibility_scenario(name, fips):
    el = pd.read_csv(os.path.join(C.SCR, "eligibility.csv"))
    if name == "S0_all_panel":
        ok = {int(f): (True, True) for f in fips}
    else:
        yy = 2020 if name == "S1_flag2020" else 2021
        e = el[el.year == yy]
        ok = {int(r.fips): (bool(r.eligible), bool(r.eligible_v2)) for r in e.itertuples()}
    tab = pd.DataFrame([{"fips": f, "year": 2019, "eligible": v[0], "eligible_v2": v[1]} for f, v in ok.items()])
    return (lambda: ({(f, 2019): v for f, v in ok.items()}, tab)), int(sum(v[0] for v in ok.values()))


def windows(scen):
    fips = C.dev_panel_fips()
    elig_fn, n_elig = eligibility_scenario(scen, fips)
    out = os.path.join(TMP, "block2019", scen)
    cfg = C.block_cfg("B1", out, out, LABEL="POST-UNSEAL AUDIT 2019 feasibility (exposure only)",
                      H0=0, NH3=N19, T2022=pd.Timestamp("2019-01-01"), YEARS=(2019,), T_END=pd.Timestamp("2020-01-01"),
                      P0=pd.Timestamp("2019-01-01"), MED=os.path.join(out, "med"), DRIFT=os.path.join(out, "drift"),
                      DRIFT_DIRS=(os.path.join(out, "drift"),), EVENTS=events_2019, ELIGIBILITY=elig_fn)
    S.set_block(**cfg)
    S.build_windows3()
    w = pd.read_parquet(os.path.join(out, "windows3.parquet"))
    wj = json.load(open(os.path.join(out, "windows3.json")))
    ws = S.select3(w)
    O, P = ws[ws.role == "O"], ws[ws.role == "P"]
    return w, ws, {"eligible_counties_2019": n_elig,
                   "events_with_outage_window_any_dq": int(w[w.role == "O"].event_id.nunique()),
                   "outage_windows_before_dq": int((w.role == "O").sum()),
                   "outage_windows_dq_pass": int(len(O)), "events_with_dq_pass_outage_window": int(O.event_id.nunique()),
                   "outage_counties": int(O.fips.nunique()),
                   "placebo_windows_primary": int(len(P)), "events_with_placebo_window": int(P.event_id.nunique()),
                   "placebo_rejected_peakfrac_ge_1pct": wj["placebo_rejected_peakfrac_ge_1pct"],
                   "dq_outage_windows_excluded": wj["dq_rule"]["outage_windows_excluded"],
                   "dq_events_losing_all_counties": wj["dq_rule"]["outage_events_losing_all_counties"],
                   "customers_out_peak_sum_outage_windows": float(O.peak_out.sum()),
                   "customers_newly_out_sum_outage_windows_k-6_72": float(O.newly_out.sum()),
                   "median_peak_out_per_outage_window": float(O.peak_out.median()) if len(O) else None,
                   "outage_windows_by_month": {int(k): int(v) for k, v in
                                               pd.to_datetime(O.onset_local).dt.month.value_counts().sort_index().items()},
                   "outage_windows_k-24_before_2019": int((O.t0 < 24).sum()),
                   "outage_windows_k72_after_2019": int((O.t0 + 72 >= N19).sum())}


def e19_queries(w_s0):
    """Rule E19 (outcome-blind 2019 eligibility): (a) in 2019 >= 95% of days with >= 1 NFIRS incident excluding
    INC_TYPE 321 and 353 (one county-polygon stats query grouped by INC_DATE on the 2019 layer, as the A1.1
    completeness pull) and (b) >= 12 AID-filtered type-353 incidents in 2020 (eligibility.csv, 2021 rows)."""
    el = pd.read_csv(os.path.join(C.SCR, "eligibility.csv"))
    n20 = el[el.year == 2021].set_index("fips").prev_n353
    fips = set(int(f) for f in C.dev_panel_fips())
    b_ok = {int(f) for f, v in n20.items() if v >= 12 and int(f) in fips}
    ws0 = S.select3(w_s0)
    cand = set(ws0.fips.astype(int))
    return {"rule": " ".join(e19_queries.__doc__.split()),
            "where_clause": C.EXCL_WHERE, "groupby": "INC_DATE", "layer": 2019,
            "queries_full_table_(panel_counties_passing_b)": len(b_ok),
            "queries_minimal_(S0_selected_window_counties_passing_b)": len(cand & b_ok),
            "optional_national_reference_query": 1,
            "note": "the existing 2019 daily all-incident pulls (1=1) include 353 and 321 and are not outcome-blind"}


def instruments(ws_by_scen):
    t = pq.read_table(C.PRED_DEV, columns=["muT", "muTf", "muG", "muL"])
    H = pd.date_range("2019-01-01", periods=NHP, freq="h")
    m19 = H.year == 2019
    res = {"by_month_2019_finite_share": {}, "finite_share_2019": {}, "finite_share_2020_reference": {}}
    arrs = {}
    for c in ("muT", "muTf", "muG", "muL"):
        a = np.isfinite(t.column(c).to_numpy().reshape(-1, NHP))
        arrs[c] = a
        res["finite_share_2019"][c] = float(a[:, m19].mean())
        res["finite_share_2020_reference"][c] = float(a[:, H.year == 2020].mean())
        res["by_month_2019_finite_share"][c] = {int(mo): round(float(a[:, (H.year == 2019) & (H.month == mo)].mean()), 4)
                                                for mo in range(1, 13)}
    del t
    wk = ((H[:N19] - pd.Timestamp("2019-01-01")).days // 7)
    res["T_lag_coverage_jan_mar_2019"] = [
        {"week": int(k), "from": str(pd.Timestamp("2019-01-01") + pd.Timedelta(weeks=int(k)))[:10],
         "lag_weeks_available_of_4": int(min(4, k)), "muT_finite_share": round(float(arrs["muT"][:, :N19][:, wk == k].mean()), 4)}
        for k in range(0, 13)]
    fips = C.dev_panel_fips()
    cix = {int(f): i for i, f in enumerate(fips)}
    ks = np.arange(-24, 73)
    res["at_2019_selected_windows"] = {}
    for scen, ws in ws_by_scen.items():
        O = ws[ws.role == "O"]
        out = {}
        for role, g in (("outage", O), ("placebo", ws[ws.role == "P"])):
            ci = g.fips.map(cix).values.astype(int)
            idx = g.t0.values.astype(int)[:, None] + ks[None, :]
            inr = (idx >= 0) & (idx < N19)
            ii = np.clip(idx, 0, NHP - 1)
            fin = {c: np.where(inr, arrs[c][ci[:, None], ii], False) for c in arrs}
            allf = fin["muT"] & fin["muG"] & fin["muL"]
            out[role] = {"windows": int(len(g)), "window_hours_in_2019": int(inr.sum()),
                         **{f"{c}_finite_share": float(fin[c][inr].mean()) if inr.any() else None for c in arrs},
                         "all_three_finite_share": float(allf[inr].mean()) if inr.any() else None}
        res["at_2019_selected_windows"][scen] = out
    res["notes"] = [
        "T for 2019-01-01..01-07 has no lag (no 2018 NFIRS); weeks 2-4 use 1-3 lag weeks instead of 4",
        "L features ai_lag7/ai_lag7_7d/ai_lag7_28d come from daily all-incident counts reindexed from 2018-12-01 with "
        "zeros (panel.py): zero-filled for dates before 2019-01-08 (ai_lag7) and partly zero until 2019-02-04 "
        "(ai_lag7_28d); they also include 353 and 321 counts of 2019 days (lag >= 7 days)",
        "trend (years since 2019-01-01) is 0-1 in 2019, outside the 2020-2023 training range of G and L "
        "(G extrapolates its linear trend term; L's trees treat it as the lowest training value)"]
    return res


def weather():
    cols = ["tmin", "tmax", "precip", "wind", "snow_depth"]
    t = pq.read_table(C.PANEL_DEV, columns=cols)
    H = pd.date_range("2019-01-01", periods=NHP, freq="h")
    res = {"panel_nan_share_2019": {}, "panel_nan_share_2020": {}}
    for c in cols:
        a = np.isnan(t.column(c).to_numpy().reshape(-1, NHP))
        res["panel_nan_share_2019"][c] = float(a[:, H.year == 2019].mean())
        res["panel_nan_share_2020"][c] = float(a[:, H.year == 2020].mean())
    del t
    wd = pd.read_parquet(C.WEATHER_DEV)
    wd["date"] = pd.to_datetime(wd.date)
    w19 = wd[wd.date.dt.year == 2019]
    res["weather_daily_parquet"] = {"min_date": str(wd.date.min())[:10], "max_date": str(wd.date.max())[:10],
                                    "rows_2019": int(len(w19)),
                                    "nonnull_rows_2019": int(w19[["tmin", "tmax", "precip", "wind"]].notna().all(axis=1).sum())
                                    if len(w19) else 0}
    head = {}
    for v, (dom, var, _) in (("t2m", ("copernicus_era5_land", "temperature_2m", 0.1)),
                             ("snow", ("copernicus_era5_land", "snow_depth", 0.1)),
                             ("pr", ("copernicus_era5", "precipitation", 0.25)),
                             ("u10", ("copernicus_era5", "wind_u_component_10m", 0.25)),
                             ("v10", ("copernicus_era5", "wind_v_component_10m", 0.25))):
        url = f"https://openmeteo.s3.amazonaws.com/data/{dom}/{var}/year_2019.om"
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30)
            head[v] = {"url": url, "status": r.status, "bytes": int(r.headers.get("Content-Length", 0))}
        except Exception as e:  # noqa: BLE001
            head[v] = {"url": url, "error": f"{type(e).__name__}: {e}"[:200]}
    res["open_meteo_mirror_year_2019"] = head
    res["weather_om_scope"] = "weather_om.sources() starts at 2020-01-01 (2019 was never needed), so 2019 was not fetched"
    return res


def warnings(ws_by_scen):
    c = C.load_warnings()
    c19 = c[(c.utc_issue >= pd.Timestamp("2019-01-01")) & (c.utc_issue < pd.Timestamp("2020-01-01"))]
    res = {"vtec_rows_issued_2019": int(len(c19)),
           "vtec_county_rows_by_month_2019": {int(k): int(v) for k, v in c19.groupby(c19.utc_issue.dt.month).size().items()}}
    ep, _ = events_2019()
    for scen, ws in ws_by_scen.items():
        try:
            wb = C.warning_block(ws, ep, c)
            res[scen] = {"events": wb["events"], "n_no_active_warning": wb["n_no_active_warning"],
                         "n_no_active_warning_red_flag_ignored": wb["A1_9_red_flag_ignored"]["n_no_active_warning"],
                         "coverage": wb["coverage"]}
        except AssertionError as e:
            res[scen] = {"error": str(e)[:300]}
    return res


def main():
    t0 = time.time()
    link_hourly()
    res = {"label": "POST-UNSEAL AUDIT task 2 (exposure only; no NFIRS query; no outcome column read)",
           "events": event_counts()}
    print(json.dumps(res["events"], indent=1, default=str), flush=True)
    wins, sel = {}, {}
    for scen in SCEN:
        w, ws, r = windows(scen)
        wins[scen], sel[scen] = w, ws
        res.setdefault("windows", {})[scen] = r
        print(scen, json.dumps(r, default=str), flush=True)
    res["windows"]["cutpoints_frozen_from_development"] = C.dev_cut()
    res["eligibility_rule_E19"] = e19_queries(wins["S0_all_panel"])
    print(json.dumps(res["eligibility_rule_E19"], indent=1), flush=True)
    res["instruments"] = instruments(sel)
    print(json.dumps(res["instruments"]["finite_share_2019"]), flush=True)
    res["weather"] = weather()
    print(json.dumps(res["weather"], indent=1), flush=True)
    res["warnings"] = warnings(sel)
    print(json.dumps(res["warnings"], indent=1, default=str), flush=True)
    res["secs"] = round(time.time() - t0, 1)
    update_audit("task2", res)


if __name__ == "__main__":
    main()
