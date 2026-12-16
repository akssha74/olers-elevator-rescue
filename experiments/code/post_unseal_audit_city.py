"""POST-UNSEAL AUDIT, task 3: county-level outage onsets in 24 city counties from EAGLE-I only, 2014-2025.

Exposure only; no NFIRS query and no outcome column is read. Hourly series: county x UTC-hour means (build_eaglei
method; 2019-2024 study scratch, 2025 exploratory build, 2014-2018 post_unseal_audit_hourly.py), national collection
gaps carried forward (common.load_hourly), each year loaded separately and then concatenated so episodes run across
year ends.

Onsets (strengthen.relaxed_episodes, i.e. events.episodes with explicit thresholds):
  a20k   hourly mean customers out >= 20,000 for >= 4 consecutive hours (the pilot's county size threshold)
  b5k    hourly mean customers out >= 5,000 for >= 4 consecutive hours (city scale)
  study  the study's episode rule (>= max(5,000; 10% of MCC customers) for >= 4 h) with peak >= 20,000
Episodes of one county whose onsets lie within 24 h of the previous onset are one onset (events.link's 24 h rule
within a county). Counts with a 2 h minimum duration are kept in the JSON.

Already used: the onset's candidate window (local onset -24 h .. +72 h) overlaps a window whose outcome was analysed
for that county: pilot E1 (scratch/analysis_windows.parquet), development item 3 (strengthen/windows3, select3),
development item 4 (strengthen/windows4), B1 and B2 (confirm/prep/*/windows3, select3), as outage (O) or placebo (P)
county, or an item-6 321/311 pull interval (development, B1, B2). Development E1-FE (estimate.e1_fe) used every hour of
eligible county-years 2022-2024, and G/L training and validation rows (instruments.split) include every non-outage
hour (fraction out < 0.5% within +/- 72 h) of eligible county-years 2020-2024; both are flagged separately.
fresh_window = in no analysed window; fresh = additionally in no 321 interval, E1-FE county-year or instrument row.

Writes the "task3" section of research/next-test-2019-audit.json.
"""
import json
import os
import sys
import time

import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import common  # noqa: E402
import strengthen as S  # noqa: E402
from post_unseal_audit_2019_contamination import update_audit  # noqa: E402
from post_unseal_audit_2019_feasibility import TMP, link_hourly, load_hourly_any  # noqa: E402
from post_unseal_audit_hourly import CITY, RAWSTATS  # noqa: E402

SCR = common.SCR
YEARS = list(range(2014, 2026))
DEFS = {"a20k": (20000.0, 0.0), "b5k": (5000.0, 0.0), "study": (5000.0, 0.10)}
PERIODS = {"2014_2018": (2014, 2018), "2019": (2019, 2019), "B1_2020_2021": (2020, 2021), "dev_2022_2024": (2022, 2024),
           "B2_2025": (2025, 2025)}
ELIG25 = os.path.join(SCR, "confirm", "B2", "eligibility_2025.csv")
BLOCK0 = {"dev": pd.Timestamp("2022-01-01"), "B1": pd.Timestamp("2020-01-01"), "B2": pd.Timestamp("2025-01-01")}
STATE = {6: "CA", 53: "WA", 36: "NY", 24: "MD", 39: "OH", 48: "TX", 25: "MA", 17: "IL", 15: "HI", 41: "OR", 8: "CO",
         27: "MN", 12: "FL", 42: "PA", 11: "DC"}


def hourly_city():
    link_hourly()
    parts, gaps = [], {}
    for y in YEARS:
        h, ng = load_hourly_any([y])
        parts.append(h[h.fips.isin(list(CITY))])
        gaps[y] = ng
        del h
    return pd.concat(parts, ignore_index=True).sort_values(["fips", "hour"]).reset_index(drop=True), gaps


def cluster(ep):
    ep = ep.sort_values(["fips", "onset"]).reset_index(drop=True)
    new = (ep.fips != ep.fips.shift()) | ((ep.onset - ep.onset.shift()) > pd.Timedelta(hours=24))
    ep["cl"] = new.cumsum()
    return ep.groupby("cl").agg(fips=("fips", "first"), onset=("onset", "min"), end=("end", "max"),
                                peak=("peak", "max"), n_episodes=("fips", "size")).reset_index(drop=True)


def used_spans():
    """(fips, analysis, role) -> list of (local start, local end) spans whose outcome was analysed."""
    spans = []
    aw = pd.read_parquet(os.path.join(SCR, "analysis_windows.parquet"))
    for r in aw.itertuples():
        spans.append((int(r.fips), "dev_E1", "O", common_start() + pd.Timedelta(hours=int(r.w0)),
                      common_start() + pd.Timedelta(hours=int(r.w1))))
    for lab, p, b0, sel in (("dev_item3", os.path.join(SCR, "strengthen", "windows3.parquet"), BLOCK0["dev"], True),
                            ("dev_item4", os.path.join(SCR, "strengthen", "windows4.parquet"), BLOCK0["dev"], False),
                            ("B1", os.path.join(SCR, "confirm", "prep", "B1", "windows3.parquet"), BLOCK0["B1"], True),
                            ("B2", os.path.join(SCR, "confirm", "prep", "B2", "windows3.parquet"), BLOCK0["B2"], True)):
        w = pd.read_parquet(p)
        if sel:
            w = S.select3(w)
        for r in w.itertuples():
            spans.append((int(r.fips), lab, r.role, b0 + pd.Timedelta(hours=int(r.t0) - 24),
                          b0 + pd.Timedelta(hours=int(r.t0) + 72)))
    for lab, p in (("dev_item6_321", os.path.join(SCR, "strengthen", "med_intervals.parquet")),
                   ("B1_item6_321", os.path.join(SCR, "confirm", "prep", "B1", "med_intervals.parquet")),
                   ("B2_item6_321", os.path.join(SCR, "confirm", "prep", "B2", "med_intervals.parquet"))):
        iv = pd.read_parquet(p)
        for r in iv.itertuples():
            spans.append((int(r.fips), lab, "I", pd.Timestamp(r.a), pd.Timestamp(r.b)))
    sp = pd.DataFrame(spans, columns=["fips", "analysis", "role", "a", "b"])
    return sp[sp.fips.isin(list(CITY))]


def common_start():
    return pd.Timestamp("2019-01-01 00:00")


def flag(on, cty, sp, elig):
    tz = cty.tzid
    on = on.copy()
    on["onset_local"] = [pd.Timestamp(o).tz_localize("UTC").tz_convert(tz[f]).tz_localize(None).floor("h")
                         for o, f in zip(on.onset, on.fips)]
    on["year"] = on.onset.dt.year
    a = on.onset_local - pd.Timedelta(hours=24)
    b = on.onset_local + pd.Timedelta(hours=72)
    tags = []
    byf = {f: g for f, g in sp.groupby("fips")}
    for f, aa, bb in zip(on.fips, a, b):
        g = byf.get(f)
        if g is None:
            tags.append([])
            continue
        m = (g.a <= bb) & (g.b >= aa)
        tags.append(sorted({f"{x}:{r}" for x, r in zip(g.analysis[m], g.role[m])}))
    on["used_in"] = tags
    on["used_window"] = [any(not t.endswith(":I") for t in tg) for tg in tags]
    on["used_321_interval"] = [any(t.endswith(":I") for t in tg) for tg in tags]
    on["dev_E1FE_all_hours"] = [bool(elig.get((int(f), int(y)), False)) and 2022 <= y <= 2024
                                for f, y in zip(on.fips, on.year)]
    on["fresh"] = ~on.used_window & ~on.used_321_interval & ~on.dev_E1FE_all_hours
    return on


def panel_flags(on):
    """Exposure/metadata columns of the development panel (nonout, eligible, heldout_week; no outcome): hours of the
    onset's candidate window (local -24 .. +72 h) that were G/L training rows (eligible, non-outage, 2020-2023,
    not held out), validation rows (eligible, non-outage, held-out 2020-2023 weeks or 2024; instrument validity and
    pseudo-onsets) or T-lag inputs (non-outage hour of a panel county: its y enters T 1-12 weeks later)."""
    fips = S.panel_fips()
    ix = {int(f): i for i, f in enumerate(fips)}
    nhp = S.NHP
    t = pq.read_table(S.PANEL, columns=["nonout", "eligible", "heldout_week"])
    rows = sorted(ix[f] for f in CITY if f in ix)
    col = {c: t.column(c).to_numpy(zero_copy_only=False).reshape(-1, nhp)[rows] for c in ("nonout", "eligible", "heldout_week")}
    del t
    pos = {f: k for k, f in enumerate(sorted((f for f in CITY if f in ix), key=lambda f: ix[f]))}
    H = pd.date_range("2019-01-01", periods=nhp, freq="h")
    yr = H.year.values
    y2023 = (yr >= 2020) & (yr <= 2023)
    train = col["eligible"] & col["nonout"] & y2023[None] & ~col["heldout_week"]
    val = col["eligible"] & col["nonout"] & ((y2023[None] & col["heldout_week"]) | (yr == 2024)[None])
    nt, nv, nn = [], [], []
    for f, ol in zip(on.fips, on.onset_local):
        k = pos.get(int(f))
        i0 = int((ol - pd.Timestamp("2019-01-01")) / pd.Timedelta(hours=1))
        if k is None or i0 + 72 < 0 or i0 - 24 >= nhp:
            nt.append(0), nv.append(0), nn.append(0)
            continue
        a, b = max(0, i0 - 24), min(nhp, i0 + 73)
        nt.append(int(train[k, a:b].sum())), nv.append(int(val[k, a:b].sum())), nn.append(int(col["nonout"][k, a:b].sum()))
    on["instr_train_hours"], on["instr_val_hours"], on["t_lag_input_hours"] = nt, nv, nn
    return on


def coverage():
    cov = pd.read_csv(os.path.join(common.KILLED_EAGLEI, "coverage_history.csv"))
    cov["year"] = pd.to_datetime(cov.year, format="%m/%d/%y").dt.year
    st = sorted(set(STATE.values()))
    ch = {s: {int(r.year): [float(r.min_pct_covered), float(r.max_pct_covered)] for r in g.itertuples()}
          for s, g in cov[cov.state.isin(st)].groupby("state")}
    rs = {}
    for y in YEARS:
        p = os.path.join(RAWSTATS, f"rawstats_{y}.json")
        if os.path.exists(p):
            rs[y] = json.load(open(p))
    nat = {y: {k: v for k, v in r["national"].items() if k not in ("by_month", "source")} for y, r in rs.items()}
    city = {str(f): {y: {k: r["city_counties"][str(f)][k] for k in ("rows", "rows_null_customers_out", "days_with_row",
                                                                    "days_with_nonnull_row", "max_customers_out_15min")}
                     for y, r in rs.items()} for f in CITY}
    return {"coverage_history_state_pct_min_max": ch, "coverage_history_years": sorted(int(y) for y in cov.year.unique()),
            "raw_national": nat, "raw_city": city}


def main():
    t0 = time.time()
    h, gaps = hourly_city()
    cust = common.mcc()
    cty = common.counties().set_index("fips")
    el = pd.read_csv(os.path.join(SCR, "eligibility.csv"))
    elig = {(int(r.fips), int(r.year)): bool(r.eligible) for r in el.itertuples()}
    elig_all = dict(elig)
    elig_all.update({(int(r.fips), 2025): bool(r.eligible) for r in pd.read_csv(ELIG25).itertuples()})
    panel = set(int(f) for f in S.panel_fips())
    sp = used_spans()
    res = {"label": "POST-UNSEAL AUDIT task 3 (EAGLE-I exposure only; no NFIRS query, no outcome column read)",
           "counties": {str(f): {"name": n, "mcc_customers": cust.get(f), "study_threshold_customers":
                                 max(5000.0, 0.1 * cust.get(f, 0.0)), "in_study_panel": f in panel,
                                 "eligible_years_2020_2025": [y for y in range(2020, 2026) if elig_all.get((f, y))]}
                         for f, n in CITY.items()},
           "gap_hours_by_year": gaps, "definitions": __doc__.split("Onsets")[1].split("Writes")[0].strip()}
    onsets = {}
    for key, (thr, frac) in DEFS.items():
        for min_h in (4, 2):
            ep = S.relaxed_episodes(h, cust, abs_thr=thr, frac_thr=frac, min_h=min_h)
            if key == "study":
                ep = ep[ep.peak >= 20000]
            on = flag(cluster(ep), cty, sp, elig)
            on["county_year_eligible"] = [elig_all.get((int(f), int(y))) if 2020 <= y <= 2025 else None
                                          for f, y in zip(on.fips, on.year)]
            on = panel_flags(on)
            on["used_instruments"] = (on.instr_train_hours > 0) | (on.instr_val_hours > 0)
            on["fresh_window"] = ~on.used_window
            on["fresh"] = on.fresh & ~on.used_instruments
            onsets[(key, min_h)] = on
    tab = {}
    for (key, min_h), on in onsets.items():
        t = {}
        for f in CITY:
            g = on[on.fips == f]
            t[str(f)] = {"by_year_all": {y: int((g.year == y).sum()) for y in YEARS},
                         "by_year_fresh_window": {y: int(((g.year == y) & g.fresh_window).sum()) for y in YEARS},
                         "by_year_fresh": {y: int(((g.year == y) & g.fresh).sum()) for y in YEARS},
                         "used_instruments": int(g.used_instruments.sum()),
                         "used_instruments_not_window": int((g.used_instruments & ~g.used_window).sum()),
                         "t_lag_input_onsets": int((g.t_lag_input_hours > 0).sum()),
                         "used_window": int(g.used_window.sum()), "used_321_interval_only": int((~g.used_window & g.used_321_interval).sum()),
                         "dev_E1FE_all_hours_only": int((~g.used_window & ~g.used_321_interval & g.dev_E1FE_all_hours).sum()),
                         "used_by_analysis": pd.Series([an for tg in g.used_in for an in {x.split(":")[0] for x in tg}],
                                                       dtype=object).value_counts().to_dict(),
                         "total": int(len(g)), "fresh_total": int(g.fresh.sum()),
                         "by_period": {p: {"all": int(g.year.between(a_, b_).sum()),
                                           "fresh_window": int((g.year.between(a_, b_) & g.fresh_window).sum()),
                                           "fresh": int((g.year.between(a_, b_) & g.fresh).sum()),
                                           "used": int((g.year.between(a_, b_) & ~g.fresh).sum()),
                                           "eligible_county_year": int((g.year.between(a_, b_) &
                                                                        (g.county_year_eligible == True)).sum())}  # noqa: E712
                                       for p, (a_, b_) in PERIODS.items()}}
        tab[f"{key}_min{min_h}h"] = t
    res["onsets"] = tab
    detail = onsets[("b5k", 4)]
    res["onset_list_b5k_min4h"] = [{"fips": int(r.fips), "onset_utc": str(r.onset), "onset_local": str(r.onset_local),
                                    "peak": float(r.peak), "ge20k_4h": None, "used_in": r.used_in,
                                    "dev_E1FE_all_hours": bool(r.dev_E1FE_all_hours), "fresh": bool(r.fresh),
                                    "county_year_eligible": r.county_year_eligible,
                                    "instr_train_hours": int(r.instr_train_hours), "instr_val_hours": int(r.instr_val_hours),
                                    "t_lag_input_hours": int(r.t_lag_input_hours)}
                                   for r in detail.itertuples()]
    a = onsets[("a20k", 4)]
    for rec in res["onset_list_b5k_min4h"]:
        f, o = rec["fips"], pd.Timestamp(rec["onset_utc"])
        g = a[a.fips == f]
        rec["ge20k_4h"] = bool(((g.onset >= o - pd.Timedelta(hours=24)) & (g.onset <= o + pd.Timedelta(hours=72))).any())
    res["coverage"] = coverage()
    res["secs"] = round(time.time() - t0, 1)
    update_audit("task3", res)
    for k in ("a20k_min4h", "b5k_min4h", "study_min4h"):
        print(k)
        for f, v in tab[k].items():
            print(f"  {f:>6} {CITY[int(f)]:<28} panel {int(f) in panel:d} total {v['total']:4d} fresh {v['fresh_total']:4d} "
                  f"used_window {v['used_window']:3d} | " + " ".join(f"{v['by_year_all'][y]}" for y in YEARS) + " | "
                  + " ".join(f"{p}:{d['fresh']}/{d['fresh_window']}/{d['all']}" for p, d in v["by_period"].items()))
    print("secs", res["secs"])


if __name__ == "__main__":
    main()
