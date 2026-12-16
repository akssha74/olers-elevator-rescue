"""Post hoc selection sensitivity for Test 1 NFIRS blocks (B1 2020-2021, B2 2025, Pooled B1+B2).

Run from study root:
    ../../.venv/bin/python -B paper-icccit/revision/selection-test1/run.py
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
STUDY = OUT.parents[2]
EXP = STUDY / "experiments"
CODE = EXP / "code"
sys.path.insert(0, str(CODE))

import confirm as C  # noqa: E402
import estimate as est  # noqa: E402
import events  # noqa: E402
import exploratory as xp  # noqa: E402
import strengthen as S  # noqa: E402

B1_SUM = EXP / "derived/confirm/B1/block-summary.json"
B2_SUM = EXP / "derived/confirm/B2/block-summary.json"
POOLED_JSON = EXP / "derived/confirm/pooled.json"


def load_block_static(name):
    """Load frozen panel outcomes, exposures, predictions, eligibility, and DQ table for B1 or B2."""
    cfg = C.block_cfg(name, str(OUT), str(OUT))
    S.set_block(**cfg)
    fips = S.panel_fips()
    cix = {int(f): i for i, f in enumerate(fips)}
    elig, _ = S.eligibility()
    elig_f = {}
    for (f, yy), (ok, _) in elig.items():
        if ok:
            elig_f.setdefault(int(yy), set()).add(int(f))
    dq = S.dq_table(fips).dq_pass
    ex = S.exposure(("out", "frac"))
    y = S.outcome353(fips)
    mu = S.preds(("muT", "muG", "muL"))
    return {
        "name": name,
        "cfg": cfg,
        "fips": fips,
        "cix": cix,
        "elig": elig,
        "elig_f": elig_f,
        "dq": dq,
        "ex": ex,
        "y": y,
        "mu": mu,
    }


def load_b2_completeness():
    """Load local Amendment A1.1 completeness counts and index which (fips, year) files exist."""
    cdir_ref = os.path.join(C.COMPLETE_X, "county")
    ndir_ref = os.path.join(C.COMPLETE_X, "national")
    cdir_25, ndir_25 = C.b2_completeness_dirs(os.path.join(C.XC, "B2"))
    cnt, nat = C.load_completeness((cdir_ref, cdir_25), (ndir_ref, ndir_25))
    avail = set()
    for d in (cdir_ref, cdir_25):
        if os.path.exists(d):
            for fn in os.listdir(d):
                if fn.endswith(".json"):
                    parts = fn[:-5].split("_")
                    avail.add((int(parts[0]), int(parts[1])))
    return cnt, nat, avail


def b2_has_comp_files(w, avail):
    """True iff all county-year A1.1 completeness files required for each B2 window exist locally."""
    d0 = pd.to_datetime(w.onset_local).dt.normalize()
    need23 = (d0 - pd.Timedelta(days=35)) < pd.Timestamp("2025-01-01")
    out = np.zeros(len(w), dtype=bool)
    for i, (f, n23) in enumerate(zip(w.fips.values, need23.values)):
        fi = int(f)
        ok = ((fi, 2024) in avail) and ((fi, 2025) in avail)
        if n23:
            ok = ok and ((fi, 2023) in avail)
        out[i] = ok
    return out


def build_windows(blk, ep, ev_qual, cty, radius):
    """Rebuild outage and placebo candidate windows for a block using frozen eligibility, DQ, and exposures."""
    S.set_block(**blk["cfg"])
    cix = blk["cix"]
    elig = blk["elig"]
    elig_f = blk["elig_f"]
    dq = blk["dq"]
    recs = []
    for e in ev_qual.itertuples():
        first = ep[ep.event_id == e.event_id].groupby("fips").onset.min()
        for f, on in first.items():
            f = int(f)
            if not elig.get((f, int(e.year)), (False, False))[0] or f not in cix:
                continue
            recs.append({
                "event_id": int(e.event_id), "year": int(e.year), "fips": f, "role": "O",
                "onset_utc": on, "alt_onset_utc": on, "dist_km": np.nan, "nearest_fips": f,
            })
        for f, dd, nf, non in S.placebo_candidates(e, first, elig_f, cix, cty, radius=radius):
            recs.append({
                "event_id": int(e.event_id), "year": int(e.year), "fips": int(f), "role": "P",
                "onset_utc": non, "alt_onset_utc": e.start, "dist_km": dd, "nearest_fips": int(nf),
            })
    if not recs:
        return pd.DataFrame(columns=["event_id", "year", "fips", "role", "onset_utc", "t0", "onset_local",
                                     "ci", "dq_pass", "peakfrac", "peak_out", "newly_out", "out0", "placebo_ok"])
    w = pd.DataFrame(recs)
    w["ci"] = w.fips.map(cix).astype(int)
    tz = cty.tzid
    w["t0"] = [S.local_index(o, tz[f]) for o, f in zip(w.onset_utc, w.fips)]
    w["onset_local"] = [str(est.to_local(o, tz[f]).floor("h")) for o, f in zip(w.onset_utc, w.fips)]
    w["dq_pass"] = w.fips.map(dq).fillna(False).astype(bool)
    S.window_exposure(w, blk["ex"], cols=(("", "t0"),))
    w["placebo_ok"] = (w.role == "P") & (w.peakfrac < 0.01)
    return w


def eval_did(ws, X, Sx, seed):
    """Evaluate unshifted event_rho L (primary) and eb_rho L (diagnostic) on selected windows."""
    n_o = int((ws.role == "O").sum())
    n_p = int((ws.role == "P").sum())
    n_ev = int(ws.loc[ws.role == "O", "event_id"].nunique())
    n_ctrl_ev = int(ws.loc[ws.role == "P", "event_id"].nunique())
    if n_ev == 0:
        return {
            "events": 0, "controlled_events": 0, "outages": 0, "controls": 0,
            "customers_out": 0.0, "est_L": np.nan, "ci95_lo": np.nan, "ci95_hi": np.nan,
            "total_excess_L": np.nan, "eb_est_L": np.nan, "eb_ci95_lo": np.nan, "eb_ci95_hi": np.nan,
        }
    W = S.boot_weights(n_ev, seed)
    names = list(X.keys())
    f_ev = S.did_fit(ws, X, Sx, W, mode="event_rho")
    rep_ev = S.did_report(f_ev, names)["L"]
    f_eb = S.did_fit(ws, X, Sx, W, mode="eb_rho")
    rep_eb = S.did_report(f_eb, names)["L"]
    return {
        "events": n_ev,
        "controlled_events": n_ctrl_ev,
        "outages": n_o,
        "controls": n_p,
        "customers_out": float(S.did_report(f_ev, names)["customers_out_peak_sum"]),
        "est_L": float(rep_ev["per_100k_customers_out"]["est"]),
        "ci95_lo": float(rep_ev["per_100k_customers_out"]["ci95"][0]),
        "ci95_hi": float(rep_ev["per_100k_customers_out"]["ci95"][1]),
        "total_excess_L": float(rep_ev["total_excess"]["est"]),
        "eb_est_L": float(rep_eb["per_100k_customers_out"]["est"]),
        "eb_ci95_lo": float(rep_eb["per_100k_customers_out"]["ci95"][0]),
        "eb_ci95_hi": float(rep_eb["per_100k_customers_out"]["ci95"][1]),
    }


def concat_sets(ws1, X1, Sx1, ws2, X2, Sx2):
    ws = pd.concat([ws1, ws2], ignore_index=True)
    X = {k: np.concatenate([X1[k], X2[k]]) for k in X1}
    Sx = {k: np.concatenate([Sx1[k], Sx2[k]]) for k in Sx1}
    assert not (set(ws1.event_id) & set(ws2.event_id)), "event_id collision between B1 and B2"
    return ws, X, Sx


def main():
    print("Loading static B1/B2 panels, predictions, counties, and completeness files...", flush=True)
    cty_df = C.counties()
    cty = cty_df.set_index("fips")
    cust = events.mcc()

    b1_blk = load_block_static("B1")
    b2_blk = load_block_static("B2")
    cnt_b2, nat_b2, avail_b2 = load_b2_completeness()

    print("Loading EAGLE-I hourly tables (B1: 2019-2024; B2: 2024-2025)...", flush=True)
    h_b1, _ = events.load_hourly([2019, 2020, 2021, 2022, 2023, 2024])
    h_b1 = h_b1.loc[h_b1.out >= 2500].copy()
    h_b2, _ = xp.load_hourly_2024_2025()
    h_b2 = h_b2.loc[h_b2.out >= 2500].copy()

    b1_ref = json.loads(B1_SUM.read_text())
    b2_ref = json.loads(B2_SUM.read_text())
    pool_ref = json.loads(POOLED_JSON.read_text())

    scenarios = [("baseline", {})]
    for key, levels in dict(
        absolute=[2500, 10000],
        fraction=[0.05, 0.15],
        duration=[2, 6],
        radius=[150, 350],
        peak=[15000, 30000],
        link=[150, 350],
    ).items():
        for level in levels:
            scenarios.append((f"{key}_{level}", {key: level}))

    rows = []
    for name, over in scenarios:
        params = dict(absolute=5000, fraction=0.10, duration=4, peak=20000, link=250, radius=250)
        params.update(over)
        events.ABS_THR = float(params["absolute"])
        events.FRAC_THR = float(params["fraction"])
        events.MIN_H = int(params["duration"])
        events.LINK_KM = float(params["link"])

        # --- B1 (2020-2021) ---
        ep1, ev1 = events.link(events.episodes(h_b1, cust), cty_df)
        ev1_blk = ev1[ev1.year.isin([2020, 2021])]
        assert ev1_blk.end.max() < pd.Timestamp("2022-12-30")
        ev1_q = ev1_blk[ev1_blk.max_peak >= params["peak"]]
        w1 = build_windows(b1_blk, ep1, ev1_q, cty, params["radius"])
        ws1 = S.select3(w1, radius=params["radius"])
        X1, Sx1, _, _ = S.window_values(ws1, b1_blk["y"], b1_blk["mu"])
        r_b1 = eval_did(ws1, X1, Sx1, C.SEED + 300)

        # --- B2 (2025) ---
        ep2, ev2 = events.link(events.episodes(h_b2, cust), cty_df)
        ep2["event_id"] = ep2.event_id + C.B2_ID_OFFSET
        ev2["event_id"] = ev2.event_id + C.B2_ID_OFFSET
        ev2_blk = ev2[ev2.year == 2025]
        ev2_q = ev2_blk[ev2_blk.max_peak >= params["peak"]]
        w2 = build_windows(b2_blk, ep2, ev2_q, cty, params["radius"])

        # B2 without A1.1 completeness rule (100% locally feasible across all 539 eligible counties)
        ws2_nr = S.select3(w2, radius=params["radius"])
        X2_nr, Sx2_nr, _, _ = S.window_values(ws2_nr, b2_blk["y"], b2_blk["mu"])
        r_b2_nr = eval_did(ws2_nr, X2_nr, Sx2_nr, C.SEED + 300)

        # B2 with A1.1 completeness rule (strictly verified local files only)
        has_comp = b2_has_comp_files(w2, avail_b2)
        keep_raw, _ = C.completeness_rule(w2, cnt_b2, nat_b2)
        keep_ver = keep_raw & has_comp

        # Count how many DQ-passing candidate outage/placebo windows lacked local A1.1 files
        cand_o = (w2.role == "O") & w2.dq_pass
        cand_p = w2.placebo_ok & (w2.dist_km <= params["radius"]) & w2.dq_pass & w2.event_id.isin(w2.loc[cand_o, "event_id"])
        miss_o = int((cand_o & ~has_comp).sum())
        miss_p = int((cand_p & ~has_comp).sum())
        miss_fips = int(w2.loc[(cand_o | cand_p) & ~has_comp, "fips"].nunique())

        ws2_r = S.select3(w2[keep_ver], radius=params["radius"])
        X2_r, Sx2_r, _, _ = S.window_values(ws2_r, b2_blk["y"], b2_blk["mu"])
        r_b2_r = eval_did(ws2_r, X2_r, Sx2_r, C.SEED + 300)

        # --- Pooled (B1 + B2) ---
        ws_p_r, X_p_r, Sx_p_r = concat_sets(ws1, X1, Sx1, ws2_r, X2_r, Sx2_r)
        r_pool_r = eval_did(ws_p_r, X_p_r, Sx_p_r, C.POOL_SEEDS["353"])

        ws_p_nr, X_p_nr, Sx_p_nr = concat_sets(ws1, X1, Sx1, ws2_nr, X2_nr, Sx2_nr)
        r_pool_nr = eval_did(ws_p_nr, X_p_nr, Sx_p_nr, C.POOL_SEEDS["353"])

        if name == "baseline":
            assert miss_o == 0 and miss_p == 0, f"Baseline B2 missing completeness files: o={miss_o}, p={miss_p}"
            np.testing.assert_allclose(r_b1["est_L"], b1_ref["primary_event_rho_L_per_100k_customers_out"]["est"], rtol=1e-12)
            np.testing.assert_allclose([r_b1["ci95_lo"], r_b1["ci95_hi"]], b1_ref["primary_ci95_percentile"], rtol=1e-12)
            np.testing.assert_allclose(r_b2_r["est_L"], b2_ref["with_completeness_rule"]["primary_event_rho_L_per_100k_customers_out"]["est"], rtol=1e-12)
            np.testing.assert_allclose([r_b2_r["ci95_lo"], r_b2_r["ci95_hi"]], b2_ref["with_completeness_rule"]["primary_ci95_percentile"], rtol=1e-12)
            np.testing.assert_allclose(r_b2_nr["est_L"], b2_ref["without_completeness_rule"]["primary_event_rho_L_per_100k_customers_out"]["est"], rtol=1e-12)
            np.testing.assert_allclose(r_pool_r["est_L"], pool_ref["primary_pooled_event_rho_L_per_100k_customers_out"]["est"], rtol=1e-12)
            np.testing.assert_allclose([r_pool_r["ci95_lo"], r_pool_r["ci95_hi"]], pool_ref["primary_pooled_A1"]["ci95_percentile"], rtol=1e-12)
            print("BASELINE VERIFIED EXACT (rtol=1e-12): "
                  f"B1={r_b1['est_L']:.6f}, B2(rule)={r_b2_r['est_L']:.6f}, "
                  f"B2(norule)={r_b2_nr['est_L']:.6f}, Pooled(rule)={r_pool_r['est_L']:.6f}", flush=True)

        common_meta = dict(
            scenario=name,
            absolute=params["absolute"],
            fraction=params["fraction"],
            hours=params["duration"],
            peak=params["peak"],
            link_km=params["link"],
            control_km=params["radius"],
        )
        for block_tag, rec, qual_n, mo, mp, mf in [
            ("B1", r_b1, len(ev1_q), 0, 0, 0),
            ("B2_rule", r_b2_r, len(ev2_q), miss_o, miss_p, miss_fips),
            ("B2_norule", r_b2_nr, len(ev2_q), 0, 0, 0),
            ("pooled_rule", r_pool_r, len(ev1_q) + len(ev2_q), miss_o, miss_p, miss_fips),
            ("pooled_norule", r_pool_nr, len(ev1_q) + len(ev2_q), 0, 0, 0),
        ]:
            rows.append({
                "block": block_tag,
                **common_meta,
                "qualified_events": int(qual_n),
                **rec,
                "b2_missing_comp_outage": mo,
                "b2_missing_comp_placebo": mp,
                "b2_missing_comp_counties": mf,
            })

        print(
            f"{name:16s} | B1={r_b1['est_L']:6.2f} (E={r_b1['events']:3d}) | "
            f"B2_rule={r_b2_r['est_L']:7.2f} (E={r_b2_r['events']:2d}, missO={miss_o}, missP={miss_p}) | "
            f"B2_nr={r_b2_nr['est_L']:7.2f} (E={r_b2_nr['events']:2d}) | "
            f"Pool_rule={r_pool_r['est_L']:6.2f} | Pool_nr={r_pool_nr['est_L']:6.2f}",
            flush=True,
        )

    df = pd.DataFrame(rows)
    base_map = df[df.scenario == "baseline"].set_index("block")["est_L"].to_dict()
    df["delta_est_L"] = df["est_L"] - df["block"].map(base_map)
    df.to_csv(OUT / "results.csv", index=False)
    print(f"\nWrote {OUT / 'results.csv'} ({len(df)} rows)", flush=True)


if __name__ == "__main__":
    main()
