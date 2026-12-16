"""POST-UNSEAL EXECUTION CHECKS for CONFIRM-v2 (exploratory; the confirmatory estimates and the verdict in
derived/confirm-v2/verdict-v2.json are fixed and are not re-estimated here). Point estimates only.

C1 (2019 NFIRS; the 2019 counts are rebuilt through the same frozen path and the access is logged):
  reproduction of the primary SR and A point estimates; per-event contributions to the onset-window (-2..+1) outage
  count and excess; leave-one-event-out SR and A; hourly pooled outage and placebo O/E over hours -24..+24
  (alignment); duplicate incident records, reporting departments and property-use classes of the rescues in the
  outage onset windows (against the placebo onset windows).
C2 (dispatch; from derived/confirm-v2/C2/confirm-hourly.csv written by unseal_C2, no second read of the call files):
  reproduction of the A_CAD and SR_CAD point estimates; per-source contributions; leave-one-source-out A_CAD and
  SR_CAD; largest single-onset share of the outage calls; hourly pooled O / (E x rho_ctrl) for outage onsets and
  O / E for controls over hours -24..+72.

Output: derived/confirm-v2/post-unseal/checks.json, checks.md
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import confirm_v2 as CV  # noqa: E402
import v2_c2_analysis as A2  # noqa: E402

MS, V, C, S = CV.MS, CV.V, CV.C, CV.S
OUT = os.path.join(CV.OUT, "post-unseal")
LABEL = ("POST-UNSEAL EXECUTION CHECKS (exploratory; the confirmatory estimates and verdict are fixed and are not "
         "re-estimated)")


def pooled(oo, eo, op, ep, N):
    rho = op.sum() / ep.sum()
    return (oo.sum() / eo.sum()) / rho, 1e5 * (oo.sum() - eo.sum() * rho) / N.sum()


def c1_checks(res):
    ws, fl, _ = CV.c1_windows()
    mu, _ = CV.c1_mu(fl)
    with open(CV.ACCESS, "a") as f:
        f.write(json.dumps({"layer": 2019, "kind": "local", "source": CV.rel(C.ROWS353_DEV),
                            "purpose": "POST-UNSEAL CHECK v2 C1 (exploratory): per-event contributions, "
                                       "leave-one-event-out, hourly alignment, duplicate records; no re-estimation",
                            "t_utc": CV.now()}) + "\n")
    y = CV.c1_y(fl)
    X, Sx = MS.window_matrices(ws, y, mu["L"], 0)
    s = MS.sums(ws, X, Sx, MS.ONSET, CV.F)
    sr, a = pooled(s["oo"], s["eo"], s["op"], s["ep"], s["N"])
    pr = res["primary"]
    out = {"reproduction": {"SR": sr, "SR_results": pr["SR"]["est"], "A": a, "A_results": pr["A_per_100k"]["est"],
                            "equal": bool(abs(sr - pr["SR"]["est"]) < 1e-9 and abs(a - pr["A_per_100k"]["est"]) < 1e-9)}}

    _, _, flags = CV.c1_windows()
    keep = ~flags["null_flag_pm24"]
    both = set(ws[keep & (ws.role == "O").values].event_id) & set(ws[keep & (ws.role == "P").values].event_id)
    keep19 = keep & ws.event_id.isin(both).values
    w19, X19, S19 = MS.drop_windows(ws, X, Sx, keep19)
    s19 = MS.sums(w19, X19, S19, MS.ONSET, CV.F)
    sr19, a19 = pooled(s19["oo"], s19["eo"], s19["op"], s19["ep"], s19["N"])
    out["null_record_protocol_text_count"] = {
        "note": "Protocol text counted events keeping both an outage and a comparison window (19 events, 43 outage "
                "windows); the frozen runner keeps every event with an outage window (20 events, 44 outage windows). "
                "Point estimates for the protocol-text set.",
        "events": int(w19[w19.role == "O"].event_id.nunique()), "outage_windows": int((w19.role == "O").sum()),
        "placebo_windows": int((w19.role == "P").sum()), "SR": float(sr19), "A": float(a19)}

    rho = s["op"].sum() / s["ep"].sum()
    ev = pd.DataFrame({"event_id": s["ev"], "outage_O": s["oo"], "outage_E": s["eo"], "placebo_O": s["op"],
                       "placebo_E": s["ep"], "customers_out": s["N"]})
    ev["excess"] = ev.outage_O - ev.outage_E * rho
    nO = ws[ws.role == "O"].groupby("event_id").size()
    ev["outage_windows"] = ev.event_id.map(nO).values
    ev = ev.sort_values("outage_O", ascending=False).reset_index(drop=True)
    tot_o, tot_x = ev.outage_O.sum(), ev.excess.sum()
    out["per_event"] = {
        "events": int(len(ev)), "events_with_any_outage_rescue": int((ev.outage_O > 0).sum()),
        "top1_share_outage_O": float(ev.outage_O.iloc[0] / tot_o),
        "top3_share_outage_O": float(ev.outage_O.iloc[:3].sum() / tot_o),
        "top1_share_excess": float(ev.sort_values("excess", ascending=False).excess.iloc[0] / tot_x),
        "top3_share_excess": float(ev.sort_values("excess", ascending=False).excess.iloc[:3].sum() / tot_x),
        "table": ev.round(4).to_dict(orient="records")}

    loo = []
    for j in range(len(s["ev"])):
        m = np.arange(len(s["ev"])) != j
        r_j, a_j = pooled(s["oo"][m], s["eo"][m], s["op"][m], s["ep"][m], s["N"][m])
        loo.append({"event_id": str(s["ev"][j]), "SR": float(r_j), "A": float(a_j)})
    lo = pd.DataFrame(loo)
    out["leave_one_event_out"] = {
        "SR_min": float(lo.SR.min()), "SR_min_event": lo.loc[lo.SR.idxmin(), "event_id"],
        "SR_max": float(lo.SR.max()), "A_min": float(lo.A.min()), "A_min_event": lo.loc[lo.A.idxmin(), "event_id"],
        "A_max": float(lo.A.max()), "all": loo}

    isO = (ws.role == "O").values
    O = X + Sx
    prof = []
    for k in range(-24, 25):
        i = int(np.where(S.KS == k)[0][0])
        oo, eo = np.nansum(O[isO, i]), np.nansum(Sx[isO, i])
        op, ep = np.nansum(O[~isO, i]), np.nansum(Sx[~isO, i])
        prof.append({"k": k, "outage_O": float(oo), "outage_E": float(eo), "outage_OE": float(oo / eo),
                     "placebo_O": float(op), "placebo_E": float(ep), "placebo_OE": float(op / ep)})
    pf = pd.DataFrame(prof)
    pre = pf[pf.k.between(-24, -3)]
    out["hourly_alignment"] = {
        "peak_hour_outage_OE": int(pf.loc[pf.outage_OE.idxmax(), "k"]),
        "pre_onset_-24_-3": {"outage_O": float(pre.outage_O.sum()), "outage_E": float(pre.outage_E.sum()),
                             "outage_OE": float(pre.outage_O.sum() / pre.outage_E.sum()),
                             "placebo_OE": float(pre.placebo_O.sum() / pre.placebo_E.sum())},
        "profile": prof}

    rows = pq.read_table(C.ROWS353_DEV, columns=["OBJECTID", "layer", "STATE", "FDID", "ZIP5", "PROP_USE", "fips",
                                                 "alarm_local", "hour"],
                         filters=[("hour", ">=", pd.Timestamp(CV.H19[0])),
                                  ("hour", "<=", pd.Timestamp(CV.H19[-1]))]).to_pandas()
    rows = rows.dropna(subset=["fips", "hour"])
    rows["fips"] = rows.fips.astype(int)
    rows["hidx"] = CV.H19.get_indexer(pd.DatetimeIndex(rows.hour))
    wanted = []
    for role in ("O", "P"):
        w = ws[ws.role == role]
        for r in w.itertuples():
            for k in MS.ONSET:
                wanted.append((role, fl[r.ci], r.t0 + k, r.event_id))
    key = pd.DataFrame(wanted, columns=["role", "fips", "hidx", "event_id"]).drop_duplicates(["role", "fips", "hidx"])
    hit = rows.merge(key, on=["fips", "hidx"])
    dup = {}
    for role, g in hit.groupby("role"):
        pu = g.PROP_USE.fillna("").str[:1].replace("", "unknown")
        cls = {"4": "residential", "5": "mercantile_business", "3": "health_care_detention", "1": "assembly",
               "2": "educational", "6": "industrial_utility", "7": "manufacturing", "8": "storage",
               "9": "outside_special", "0": "other", "N": "none", "U": "unknown", "unknown": "unknown"}
        multi = g.PROP_USE.astype(str).str[:2].isin(["42", "43"]) | g.PROP_USE.astype(str).isin(["429"])
        dup[{"O": "outage_onset_windows", "P": "placebo_onset_windows"}[role]] = {
            "rescues": int(len(g)), "unique_objectid_layer": int(g[["OBJECTID", "layer"]].drop_duplicates().shape[0]),
            "same_dept_alarm_time_duplicates": int(g.duplicated(["STATE", "FDID", "alarm_local"]).sum()),
            "same_dept_alarm_zip_duplicates": int(g.duplicated(["STATE", "FDID", "alarm_local", "ZIP5"]).sum()),
            "departments": int(g[["STATE", "FDID"]].drop_duplicates().shape[0]),
            "largest_department_share": float(g.groupby(["STATE", "FDID"]).size().max() / len(g)),
            "counties": int(g.fips.nunique()),
            "property_use_major_class": {cls.get(k, k): int(v) for k, v in pu.value_counts().items()},
            "multifamily_residential_share_42x_43x": float(multi.mean())}
    out["incident_records"] = dup
    g = hit[hit.role == "O"]
    top = g.groupby(["STATE", "FDID"]).size().sort_values(ascending=False)
    st, fd = top.index[0]
    d = g[(g.STATE == st) & (g.FDID == fd)]
    am = pd.to_datetime(d.alarm_local)
    wv = pd.read_csv(os.path.join(CV.C1D, "windows.csv"))
    big = ev.event_id.iloc[0]
    bw = wv[(wv.event_id == big) & (wv.role == "outage")]
    out["largest_contributors"] = {
        "department": {"STATE": st, "FDID": fd, "rescues": int(len(d)), "events": sorted(map(str, d.event_id.unique())),
                       "counties": sorted(map(int, d.fips.unique())), "distinct_alarm_minutes": int(am.nunique()),
                       "alarm_first": str(am.min()), "alarm_last": str(am.max()),
                       "max_rescues_same_alarm_minute": int(am.value_counts().max()),
                       "property_use": {str(k): int(v) for k, v in d.PROP_USE.value_counts().items()}},
        "event": {"event_id": str(big), "outage_windows": int(len(bw)), "onset_utc": sorted(bw.onset_utc.astype(str).unique().tolist()),
                  "counties": sorted(map(int, bw.fips.unique())),
                  "peak_customers_out": {str(int(r.fips)): float(r.peak_customers_out_k0_72) for r in bw.itertuples()},
                  "outage_O": float(ev.outage_O.iloc[0]), "outage_E": float(ev.outage_E.iloc[0])}}
    if "outage_onset_windows" in dup:
        out["incident_records"]["outage_rescues_equal_primary_O"] = bool(
            dup["outage_onset_windows"]["rescues"] == int(round(pr["outage_O"])))
    return out


def c2_checks(res):
    h = pd.read_csv(os.path.join(CV.C2D, "confirm-hourly.csv"), parse_dates=["onset_local"])
    on, ct = A2.split_units(A2.unit_sums(h))
    grp = A2.rho_groups(ct)
    one = lambda n: np.ones((1, n))  # noqa: E731
    A0, SR0, rho = A2.estimate(on, ct, one(len(on)), one(len(ct)), grp)
    p = res["primary"]
    out = {"reproduction": {"A_CAD": float(A0[0]), "A_CAD_results": p["A_CAD_per_100k"]["est"],
                            "SR_CAD": float(SR0[0]), "SR_CAD_results": p["SR_CAD"]["est"],
                            "equal": bool(abs(A0[0] - p["A_CAD_per_100k"]["est"]) < 1e-9)}}
    r = on.source.map({s: float(v[0]) for s, v in rho.items()})
    on = on.assign(adjE=on.E4 * r, excess=on.O4 - on.E4 * r)
    src = on.groupby("source").agg(onsets=("onset_id", "size"), O=("O4", "sum"), adjE=("adjE", "sum"),
                                   excess=("excess", "sum"), D=("D", "sum")).reset_index()
    src["share_of_excess"] = src.excess / src.excess.sum()
    out["per_source"] = src.round(4).to_dict(orient="records")
    out["largest_onset_share_of_outage_calls"] = float(on.O4.max() / on.O4.sum())
    out["onsets_with_any_call_-2_+1"] = int((on.O4 > 0).sum())
    loso = []
    for s_ in sorted(on.source.unique()):
        o2, c2 = on[on.source != s_].reset_index(drop=True), ct[ct.source != s_].reset_index(drop=True)
        g2 = A2.rho_groups(c2)
        a2, r2, _ = A2.estimate(o2, c2, one(len(o2)), one(len(c2)), g2)
        loso.append({"left_out": s_, "A_CAD": float(a2[0]), "SR_CAD": float(r2[0]), "onsets": int(len(o2))})
    out["leave_one_source_out"] = loso

    hk = h[h.k.between(-24, 72)].copy()
    hk = hk[np.isfinite(hk.O) & np.isfinite(hk.E)]
    keep_on, keep_ct = set(on.onset_id), set(ct.onset_id)
    ho = hk[hk.onset_id.isin(keep_on)].copy()
    ho["adjE"] = ho.E * ho.source.map({s: float(v[0]) for s, v in rho.items()})
    hc = hk[hk.onset_id.isin(keep_ct)]
    po = ho.groupby("k").agg(O=("O", "sum"), adjE=("adjE", "sum"))
    pc = hc.groupby("k").agg(O=("O", "sum"), E=("E", "sum"))
    prof = pd.DataFrame({"k": po.index, "outage_O": po.O.values, "outage_adjE": po.adjE.values,
                         "outage_ratio": (po.O / po.adjE).values}).merge(
        pd.DataFrame({"k": pc.index, "control_O": pc.O.values, "control_E": pc.E.values,
                      "control_OE": (pc.O / pc.E).values}), on="k")
    pre = prof[prof.k.between(-24, -3)]
    post = prof[prof.k.between(2, 72)]
    out["hourly_alignment"] = {
        "peak_hour_outage_ratio": int(prof.loc[prof.outage_ratio.idxmax(), "k"]),
        "pre_onset_-24_-3_outage_ratio": float(pre.outage_O.sum() / pre.outage_adjE.sum()),
        "post_+2_+72_outage_ratio": float(post.outage_O.sum() / post.outage_adjE.sum()),
        "pre_onset_-24_-3_control_OE": float(pre.control_O.sum() / pre.control_E.sum()),
        "profile": prof.round(4).to_dict(orient="records")}
    return out


def md(o):
    c1, c2 = o["C1"], o["C2"]
    pe, lo, ha, ir = c1["per_event"], c1["leave_one_event_out"], c1["hourly_alignment"], c1["incident_records"]
    oo, pp = ir.get("outage_onset_windows", {}), ir.get("placebo_onset_windows", {})
    L = [f"# CONFIRM-v2 post-unseal execution checks\n\n*{LABEL}.* Written {o['written_utc']}.\n",
         "## C1 (2019 NFIRS)\n",
         f"- Reproduction of the primary point estimates: {c1['reproduction']['equal']} (SR "
         f"{c1['reproduction']['SR']:.4f}, A {c1['reproduction']['A']:.4f}).",
         f"- {pe['events_with_any_outage_rescue']} of {pe['events']} events have ≥ 1 rescue in an outage onset window. "
         f"Largest event: {pe['top1_share_outage_O']:.0%} of outage-window rescues and {pe['top1_share_excess']:.0%} "
         f"of the excess; largest three: {pe['top3_share_outage_O']:.0%} and {pe['top3_share_excess']:.0%}.",
         f"- Leave one event out: SR {lo['SR_min']:.2f} (without {lo['SR_min_event']}) to {lo['SR_max']:.2f}; "
         f"A {lo['A_min']:.3f} (without {lo['A_min_event']}) to {lo['A_max']:.3f}.",
         f"- Hourly alignment: outage O/E peaks at hour {ha['peak_hour_outage_OE']}; hours −24 to −3 outage O/E "
         f"{ha['pre_onset_-24_-3']['outage_OE']:.2f} (O {ha['pre_onset_-24_-3']['outage_O']:.0f}, E "
         f"{ha['pre_onset_-24_-3']['outage_E']:.2f}), placebo {ha['pre_onset_-24_-3']['placebo_OE']:.2f}.",
         f"- Incident records, outage onset windows: {oo.get('rescues')} rescues (equal to the primary O: "
         f"{ir.get('outage_rescues_equal_primary_O')}); {oo.get('unique_objectid_layer')} unique record ids; "
         f"{oo.get('same_dept_alarm_time_duplicates')} share a department and alarm time with another; "
         f"{oo.get('departments')} departments (largest {oo.get('largest_department_share', 0):.0%}) in "
         f"{oo.get('counties')} counties; multi-family residential (NFIRS 42x–43x) "
         f"{oo.get('multifamily_residential_share_42x_43x', 0):.0%} against {pp.get('multifamily_residential_share_42x_43x', 0):.0%} "
         f"in placebo onset windows ({pp.get('rescues')} rescues).",
         f"- Property-use classes, outage onset windows: {json.dumps(oo.get('property_use_major_class'))}; placebo: "
         f"{json.dumps(pp.get('property_use_major_class'))}.",
         f"- Null-record sensitivity, protocol-text count: {json.dumps(c1['null_record_protocol_text_count'])}.",
         f"- Largest event: {json.dumps(c1['largest_contributors']['event'])}.",
         f"- Largest department: {json.dumps(c1['largest_contributors']['department'])}.\n",
         "## C2 (city dispatch)\n",
         f"- Reproduction of A_CAD: {c2['reproduction']['equal']} ({c2['reproduction']['A_CAD']:.4f}).",
         f"- {c2['onsets_with_any_call_-2_+1']} onsets have ≥ 1 call in hours −2 to +1; the largest single onset holds "
         f"{c2['largest_onset_share_of_outage_calls']:.0%} of the outage calls.",
         "- Per source (onsets, O, E × ρ, excess, share of excess): " + "; ".join(
             f"{r['source']} {r['onsets']}, {r['O']:.0f}, {r['adjE']:.2f}, {r['excess']:.2f}, {r['share_of_excess']:.0%}"
             for r in c2["per_source"]) + ".",
         "- Leave one source out (A_CAD, SR_CAD): " + "; ".join(
             f"without {r['left_out']} {r['A_CAD']:.2f}, {r['SR_CAD']:.2f}" for r in c2["leave_one_source_out"]) + ".",
         f"- Hourly alignment: outage O/(E × ρ) peaks at hour {c2['hourly_alignment']['peak_hour_outage_ratio']}; "
         f"hours −24 to −3 {c2['hourly_alignment']['pre_onset_-24_-3_outage_ratio']:.2f}; hours +2 to +72 "
         f"{c2['hourly_alignment']['post_+2_+72_outage_ratio']:.2f}; controls −24 to −3 O/E "
         f"{c2['hourly_alignment']['pre_onset_-24_-3_control_OE']:.2f}."]
    return "\n".join(L) + "\n"


def main():
    t = time.time()
    r1 = json.load(open(os.path.join(CV.OUT, "C1", "results.json")))
    r2 = json.load(open(os.path.join(CV.OUT, "C2", "results.json")))
    o = {"label": LABEL, "written_utc": CV.now(), "C1": c1_checks(r1), "C2": c2_checks(r2),
         "secs": round(time.time() - t, 1)}
    os.makedirs(OUT, exist_ok=True)
    V.dump(o, os.path.join(OUT, "checks.json"))
    open(os.path.join(OUT, "checks.md"), "w").write(md(o))
    print(md(o))


if __name__ == "__main__":
    main()
