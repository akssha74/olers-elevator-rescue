"""Post hoc CAD label-specificity (Reviewer 1 #5) and multi-year pooled onset-window (Reviewer 1 #4) checks.

Run from study root:
    ../../.venv/bin/python -B paper-icccit/revision/cad-and-pooled/run.py
"""
import hashlib
import json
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
import confirm_v2 as CV2  # noqa: E402
import post_unseal_diag_common as D  # noqa: E402
import strengthen as S  # noqa: E402
import v2_c2_analysis as A2  # noqa: E402
import v2_c2_baseline as B2  # noqa: E402
import v2_c2_calls as XC  # noqa: E402
import v2_c2_common as C2C  # noqa: E402
import v2_cal_common as V  # noqa: E402
import v2_measures as MS  # noqa: E402

C2_DIR = EXP / "derived/confirm-v2/C2"
C1_DIR = EXP / "derived/confirm-v2/C1"
CAL_DIR = EXP / "derived/confirm-v2/calibration"

# Agency classification from experiments/derived/confirm-v2/C2/crosswalk.json
AGENCY_CLASS = {
    "seattle": {
        "group": "explicit_entrapment_rescue",
        "strict_rescue": True,
        "primary_labels": ["Rescue Elevator"],
        "rationale": "Sole primary label explicitly specifies elevator rescue.",
    },
    "sf": {
        "group": "explicit_entrapment_rescue",
        "strict_rescue": True,
        "primary_labels": ["Elevator / Escalator Rescue"],
        "rationale": "Sole primary label explicitly specifies elevator/escalator rescue.",
    },
    "ramsey": {
        "group": "explicit_entrapment_rescue",
        "strict_rescue": True,
        "primary_labels": ["ELV - Elevator Rescue"],
        "rationale": "Sole primary label explicitly specifies elevator rescue (Medical/Fire).",
    },
    "nyc": {
        "group": "explicit_entrapment_rescue",
        "strict_rescue": False,
        "primary_labels": ["Elevator Emergency - Occupied", "Elevator Emergency - Undefined"],
        "rationale": "Explicitly separates Occupied and Undefined from Unoccupied (excluded to secondary).",
    },
    "cincinnati": {
        "group": "explicit_entrapment_rescue",
        "strict_rescue": False,
        "primary_labels": [
            "=STUCK",
            "STUCK",
            "STUCK* / TRAP* / INVEST* with IAED Fire Protocol 56 determinant",
        ],
        "rationale": "Legacy STUCK and IAED Protocol-56 (Elevator/Escalator Rescue) stuck/trap/invest codes.",
    },
    "montgomery": {
        "group": "general_malfunction_response",
        "strict_rescue": False,
        "primary_labels": [
            "ELEVATOR MALFUNCTION",
            "ELEVATOR MALFUNCTION W/ SICK PERSON",
            "ELEVATOR MALFUNCTION-FIRE ROUTINE RESPONSE",
            "ALS1 - ELEVATOR MALFUNCTION - SICK PERSON",
            "ESCALATOR ENTRAPMENT",
        ],
        "rationale": "Primary elevator labels are general ELEVATOR MALFUNCTION* (do not distinguish entrapment/occupancy); ELEVATOR ALARM* in secondary.",
    },
    "everett": {
        "group": "general_malfunction_response",
        "strict_rescue": False,
        "primary_labels": ["ELEV"],
        "rationale": "General ELEV ('ELEVATOR RESPONSE') code; no explicit entrapment/rescue wording (0 C2-confirm outage onsets).",
    },
}

EXPLICIT_5 = sorted(k for k, v in AGENCY_CLASS.items() if v["group"] == "explicit_entrapment_rescue")
STRICT_3 = sorted(k for k, v in AGENCY_CLASS.items() if v["strict_rescue"])


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(2**22), b""):
            h.update(chunk)
    return h.hexdigest()


def nyc_label_hourly(e_nyc: pd.DataFrame, keep_labels: tuple[str, ...]) -> pd.DataFrame:
    """Compute C2-confirm hourly E (sealed level x shape) and O (unsealed) for NYC restricted to `keep_labels`."""
    d = C2C.raw_rows("nyc")
    lab = C2C.SOURCES["nyc"]["label"]
    iid = C2C.SOURCES["nyc"]["iid"]
    d = d.assign(fips=XC.geography("nyc", d), ts=XC.timestamps("nyc", d))
    d = d[d[lab].isin(keep_labels) & d.fips.notna() & d.ts.notna()]
    d = d.sort_values([iid, "ts"]).drop_duplicates(iid, keep="first")
    d = d.assign(fips=d.fips.astype(int), hour=d.ts.dt.floor("h"))
    bad = set()
    for tz in {C2C.TZ[f] for f in C2C.SOURCES["nyc"]["fips"]}:
        bad |= set(XC.dst_bad_hours(tz, d.hour.min(), d.hour.max() + pd.Timedelta(hours=1)))
    d = d[~d.hour.isin(bad)][["fips", iid, "ts", "hour", lab]].rename(columns={iid: "iid", lab: "label"}).reset_index(drop=True)
    seal = XC.load_seal()
    d_sealed = XC.drop_sealed(d, seal)

    # Sealed baseline E (identical to v2_c2_baseline.Source)
    cnt_s, excl, elig = {}, {}, {}
    for f in C2C.SOURCES["nyc"]["fips"]:
        f = int(f)
        cnt_s[f], _ = B2.county_counts("nyc", f, d_sealed, seal)
        excl[f] = B2.outage_exclusion(f).union(XC.sealed_hours(seal, f))
        elig[f] = B2.eligible(cnt_s[f], excl[f])

    shape_cache = {}

    def get_shape(year: int):
        if year not in shape_cache:
            shape_cache[year] = B2.shape_profile(list(elig.values()), (year - 1, year, year + 1))
        return shape_cache[year]

    ny = e_nyc.copy()
    e_map = {}
    for oid, g in ny.groupby("onset_id"):
        f = int(g.fips.iloc[0])
        on_l = pd.Timestamp(g.onset_local.iloc[0])
        e_vec, _, _ = B2.expected_ls(cnt_s[f], on_l, excl[f], get_shape(on_l.year))
        e_map[oid] = e_vec
    ny["E"] = [e_map[oid][int(k) + 24] for oid, k in zip(ny.onset_id, ny.k)]

    # Unsealed observed O (identical to confirm_v2.c2_observed)
    meta = json.loads((C2_DIR / "onsets-meta.json").read_text())
    a, b = (pd.Timestamp(x) for x in meta["cad_coverage_local"]["nyc"])
    hours = pd.date_range(a, b + pd.Timedelta(hours=23), freq="h")
    parts = []
    for f, g in ny.groupby("fips"):
        f = int(f)
        masked = XC.dst_bad_hours(C2C.TZ[f], hours[0], hours[-1] + pd.Timedelta(hours=1)).union(
            B2.unusable_hours("nyc", hours[0], hours[-1])
        )
        cnt = XC.bin_counts(d, f, hours, masked)
        parts.append(g.assign(O=cnt.reindex(pd.DatetimeIndex(g.hour_local)).values))
    return pd.concat(parts, ignore_index=True)


def run_cad_check():
    print("=== CHECK 1: CAD LABEL-SPECIFICITY & NYC BREAKDOWN ===", flush=True)
    c2_ref = json.loads((C2_DIR / "results.json").read_text())
    c2_seed = int(c2_ref["seed"])
    hourly = pd.read_csv(C2_DIR / "confirm-hourly.csv", parse_dates=["onset_local", "hour_local"])
    e_exp = pd.read_csv(C2_DIR / "confirm-expected.csv", parse_dates=["onset_local", "hour_local"])

    on_all, ct_all = A2.split_units(A2.unit_sums(hourly))

    # Verify baseline C2 exactly
    st_base = A2.stats(on_all, ct_all, c2_seed, nb=A2.NB, bca=True)
    p_ref = c2_ref["primary"]
    np.testing.assert_allclose(st_base["A_CAD_per_100k"]["est"], p_ref["A_CAD_per_100k"]["est"], rtol=1e-12)
    np.testing.assert_allclose(st_base["A_CAD_per_100k"]["ci95"], p_ref["A_CAD_per_100k"]["ci95"], rtol=1e-12)
    np.testing.assert_allclose(st_base["SR_CAD"]["est"], p_ref["SR_CAD"]["est"], rtol=1e-12)
    np.testing.assert_allclose(st_base["SR_CAD"]["ci95"], p_ref["SR_CAD"]["ci95"], rtol=1e-12)
    print(
        f"  [VERIFIED] Baseline C2: A_CAD = {st_base['A_CAD_per_100k']['est']:.4f} "
        f"[{st_base['A_CAD_per_100k']['ci95'][0]:.4f}, {st_base['A_CAD_per_100k']['ci95'][1]:.4f}], "
        f"SR_CAD = {st_base['SR_CAD']['est']:.4f} [{st_base['SR_CAD']['ci95'][0]:.4f}, {st_base['SR_CAD']['ci95'][1]:.4f}]",
        flush=True,
    )

    # Per-source unit summary
    source_summary = []
    for s in sorted(AGENCY_CLASS):
        on_s = on_all[on_all.source == s]
        ct_s = ct_all[ct_all.source == s]
        source_summary.append({
            "source": s,
            "group": AGENCY_CLASS[s]["group"],
            "strict_rescue": AGENCY_CLASS[s]["strict_rescue"],
            "outage_onsets": int(len(on_s)),
            "controls": int(len(ct_s)),
            "outage_O": float(on_s.O4.sum()),
            "outage_E": float(on_s.E4.sum()),
            "control_O": float(ct_s.O4.sum()),
            "control_E": float(ct_s.E4.sum()),
            "sum_D": float(on_s.D.sum()),
            "primary_labels": "; ".join(AGENCY_CLASS[s]["primary_labels"]),
            "rationale": AGENCY_CLASS[s]["rationale"],
        })

    # Compute NYC sub-classes via frozen NYC snapshot
    e_nyc = e_exp[e_exp.source == "nyc"].copy()
    nyc_unocc_h = nyc_label_hourly(e_nyc, ("Elevator Emergency - Unoccupied",))
    on_ny_u, ct_ny_u = A2.split_units(A2.unit_sums(nyc_unocc_h))
    st_ny_u = A2.stats(on_ny_u, ct_ny_u, c2_seed + 50, nb=A2.NB, bca=False)
    ref_u = c2_ref["secondaries"]["nyc_unoccupied_class"]
    np.testing.assert_allclose(st_ny_u["A_CAD_per_100k"]["est"], ref_u["A_CAD_per_100k"]["est"], rtol=1e-12)
    np.testing.assert_allclose(st_ny_u["A_CAD_per_100k"]["ci95"], ref_u["A_CAD_per_100k"]["ci95"], rtol=1e-12)
    np.testing.assert_allclose(st_ny_u["SR_CAD"]["est"], ref_u["SR_CAD"]["est"], rtol=1e-12)
    print(
        f"  [VERIFIED] NYC Unoccupied: A_CAD = {st_ny_u['A_CAD_per_100k']['est']:.4f} "
        f"[{st_ny_u['A_CAD_per_100k']['ci95'][0]:.4f}, {st_ny_u['A_CAD_per_100k']['ci95'][1]:.4f}], "
        f"SR_CAD = {st_ny_u['SR_CAD']['est']:.4f}",
        flush=True,
    )

    nyc_occ_h = nyc_label_hourly(e_nyc, ("Elevator Emergency - Occupied",))
    on_ny_occ, ct_ny_occ = A2.split_units(A2.unit_sums(nyc_occ_h))
    st_ny_occ = A2.stats(on_ny_occ, ct_ny_occ, c2_seed, nb=A2.NB, bca=True)

    nyc_undef_h = nyc_label_hourly(e_nyc, ("Elevator Emergency - Undefined",))
    on_ny_und, ct_ny_und = A2.split_units(A2.unit_sums(nyc_undef_h))
    st_ny_und = A2.stats(on_ny_und, ct_ny_und, c2_seed, nb=A2.NB, bca=True)

    nyc_prim_h = nyc_label_hourly(e_nyc, ("Elevator Emergency - Occupied", "Elevator Emergency - Undefined"))
    on_ny_pr, ct_ny_pr = A2.split_units(A2.unit_sums(nyc_prim_h))
    # Verify NYC primary O and E match confirm-hourly.csv
    ny_ref_on = on_all[on_all.source == "nyc"].sort_values("onset_id").reset_index(drop=True)
    ny_got_on = on_ny_pr.sort_values("onset_id").reset_index(drop=True)
    np.testing.assert_allclose(ny_got_on.O4.values, ny_ref_on.O4.values, rtol=1e-12)
    np.testing.assert_allclose(ny_got_on.E4.values, ny_ref_on.E4.values, rtol=1e-12)
    st_ny_pr = A2.stats(on_ny_pr, ct_ny_pr, c2_seed, nb=A2.NB, bca=True)

    # Subset analyses
    def pack_c2(name: str, desc: str, st: dict) -> dict:
        return {
            "subset": name,
            "description": desc,
            "agencies": sorted(st["rho_groups"].keys()),
            "n_agencies_with_controls": len(st["rho_groups"]),
            "outage_onsets": st["outage_onsets"],
            "outage_clusters": st["outage_clusters"],
            "controls": st["controls"],
            "sum_D": st["sum_D"],
            "outage_O": st["outage_O"],
            "outage_E": st["outage_E"],
            "control_O": st["control_O"],
            "control_E": st["control_E"],
            "A_CAD": st["A_CAD_per_100k"]["est"],
            "A_ci95_lo": st["A_CAD_per_100k"]["ci95"][0],
            "A_ci95_hi": st["A_CAD_per_100k"]["ci95"][1],
            "A_bca_lo": st["A_CAD_per_100k"].get("ci95_bca", [np.nan, np.nan])[0],
            "A_bca_hi": st["A_CAD_per_100k"].get("ci95_bca", [np.nan, np.nan])[1],
            "SR_CAD": st["SR_CAD"]["est"],
            "SR_ci95_lo": st["SR_CAD"]["ci95"][0],
            "SR_ci95_hi": st["SR_CAD"]["ci95"][1],
            "SR_bca_lo": st["SR_CAD"].get("ci95_bca", [np.nan, np.nan])[0],
            "SR_bca_hi": st["SR_CAD"].get("ci95_bca", [np.nan, np.nan])[1],
        }

    cad_rows = [
        pack_c2("baseline_all_7", "All 7 C2 agencies (6 with outage onsets; frozen baseline)", st_base)
    ]

    # 5 explicit agencies (drop montgomery & everett)
    on_exp5 = on_all[on_all.source.isin(EXPLICIT_5)].reset_index(drop=True)
    ct_exp5 = ct_all[ct_all.source.isin(EXPLICIT_5)].reset_index(drop=True)
    st_exp5 = A2.stats(on_exp5, ct_exp5, c2_seed, nb=A2.NB, bca=True)
    cad_rows.append(
        pack_c2(
            "explicit_5_agencies",
            "Explicit entrapment/occupied-car/rescue agencies (cincinnati, nyc, ramsey, seattle, sf)",
            st_exp5,
        )
    )

    # 5 explicit agencies with NYC restricted strictly to Occupied (excluding Undefined)
    on_exp5_nyocc = pd.concat(
        [on_exp5[on_exp5.source != "nyc"], on_ny_occ], ignore_index=True
    ).sort_values(["source", "onset_id"]).reset_index(drop=True)
    ct_exp5_nyocc = pd.concat(
        [ct_exp5[ct_exp5.source != "nyc"], ct_ny_occ], ignore_index=True
    ).sort_values(["source", "onset_id"]).reset_index(drop=True)
    st_exp5_nyocc = A2.stats(on_exp5_nyocc, ct_exp5_nyocc, c2_seed, nb=A2.NB, bca=True)
    cad_rows.append(
        pack_c2(
            "explicit_5_nyc_occupied_only",
            "Explicit 5 agencies with NYC restricted strictly to Occupied (excl. Undefined)",
            st_exp5_nyocc,
        )
    )

    # Strict 3 rescue-only agencies (ramsey, seattle, sf)
    on_str3 = on_all[on_all.source.isin(STRICT_3)].reset_index(drop=True)
    ct_str3 = ct_all[ct_all.source.isin(STRICT_3)].reset_index(drop=True)
    st_str3 = A2.stats(on_str3, ct_str3, c2_seed, nb=A2.NB, bca=True)
    cad_rows.append(
        pack_c2(
            "strict_rescue_3_agencies",
            "Agencies whose sole primary label literally specifies Rescue (ramsey, seattle, sf)",
            st_str3,
        )
    )

    # Strict 3 + NYC Occupied only
    on_str3_nyocc = pd.concat(
        [on_str3, on_ny_occ], ignore_index=True
    ).sort_values(["source", "onset_id"]).reset_index(drop=True)
    ct_str3_nyocc = pd.concat(
        [ct_str3, ct_ny_occ], ignore_index=True
    ).sort_values(["source", "onset_id"]).reset_index(drop=True)
    st_str3_nyocc = A2.stats(on_str3_nyocc, ct_str3_nyocc, c2_seed, nb=A2.NB, bca=True)
    cad_rows.append(
        pack_c2(
            "strict_rescue_3_plus_nyc_occupied",
            "Rescue-only 3 agencies + NYC Occupied-only (ramsey, seattle, sf, nyc-occupied)",
            st_str3_nyocc,
        )
    )

    # NYC breakdown rows
    nyc_rows = [
        pack_c2("nyc_primary_occ_plus_undef", "NYC C2 primary (Occupied + Undefined; NYC controls only)", st_ny_pr),
        pack_c2("nyc_occupied_only", "NYC Occupied only (Elevator Emergency - Occupied)", st_ny_occ),
        pack_c2("nyc_undefined_only", "NYC Undefined only (Elevator Emergency - Undefined)", st_ny_und),
        pack_c2("nyc_unoccupied_only", "NYC Unoccupied (C2 negative-control secondary)", st_ny_u),
    ]

    # Audit exact labels firing in outage onset windows (-2..+1) for NYC, Cincinnati, Montgomery
    label_audits = {}
    for src, classes in (("nyc", ("primary", "unoccupied")), ("cincinnati", ("primary",)), ("montgomery", ("primary", "elevator_alarm"))):
        d = XC.prepared(src, classes=classes)
        h_src = hourly[(hourly.source == src) & (hourly.kind == "outage") & (hourly.k.isin(A2.ONSET))]
        pairs = set(zip(h_src.fips.astype(int), pd.DatetimeIndex(h_src.hour_local)))
        in_on = [((int(f), pd.Timestamp(hr)) in pairs) for f, hr in zip(d.fips, d.hour)]
        d_on = d[in_on]
        h_ct = hourly[(hourly.source == src) & (hourly.kind == "control") & (hourly.k.isin(A2.ONSET))]
        cpairs = set(zip(h_ct.fips.astype(int), pd.DatetimeIndex(h_ct.hour_local)))
        in_ct = [((int(f), pd.Timestamp(hr)) in cpairs) for f, hr in zip(d.fips, d.hour)]
        d_ct = d[in_ct]
        label_audits[src] = {
            "outage_onset_label_counts": {str(k): int(v) for k, v in d_on.label.value_counts().items()},
            "control_onset_label_counts": {str(k): int(v) for k, v in d_ct.label.value_counts().items()},
            "overall_snapshot_label_counts": {str(k): int(v) for k, v in d.label.value_counts().items()},
        }

    return source_summary, cad_rows, nyc_rows, label_audits


def run_nfirs_pooled_check():
    print("\n=== CHECK 2: MULTI-YEAR NFIRS 4-HOUR ONSET WINDOW (2019-2025) ===", flush=True)
    F = 0.01

    # Load C1 (2019) via frozen confirm_v2 path
    ws_c1, fl_c1, _ = CV2.c1_windows()
    mu_c1, _ = CV2.c1_mu(fl_c1)
    y_c1 = CV2.c1_y(fl_c1)
    X_c1, Sx_c1 = MS.window_matrices(ws_c1, y_c1, mu_c1["L"], 0)

    # Verify C1 baseline against experiments/derived/confirm-v2/C1/results.json
    c1_ref = json.loads((C1_DIR / "results.json").read_text())
    W_c1 = CV2.W_for(ws_c1, CV2.C1_SEEDS["main"])
    res_c1 = MS.sr_and_abs(ws_c1, X_c1, Sx_c1, W_c1, F)
    np.testing.assert_allclose(res_c1["SR"]["est"], c1_ref["primary"]["SR"]["est"], rtol=1e-12)
    np.testing.assert_allclose(res_c1["SR"]["ci95"], c1_ref["primary"]["SR"]["ci95"], rtol=1e-12)
    np.testing.assert_allclose(res_c1["A_per_100k"]["est"], c1_ref["primary"]["A_per_100k"]["est"], rtol=1e-12)
    np.testing.assert_allclose(res_c1["A_per_100k"]["ci95"], c1_ref["primary"]["A_per_100k"]["ci95"], rtol=1e-12)
    print(
        f"  [VERIFIED] C1 (2019): SR = {res_c1['SR']['est']:.4f} "
        f"[{res_c1['SR']['ci95'][0]:.4f}, {res_c1['SR']['ci95'][1]:.4f}], "
        f"A = {res_c1['A_per_100k']['est']:.4f} "
        f"[{res_c1['A_per_100k']['ci95'][0]:.4f}, {res_c1['A_per_100k']['ci95'][1]:.4f}]",
        flush=True,
    )

    # Load Dev (2022-2024), B1 (2020-2021), B2_rule (2025), B2_norule (2025)
    ws_dev, X_dev, Sx_dev = D.load_block("DEV")
    ws_b1, X_b1, Sx_b1 = D.load_block("B1")
    ws_b2, X_b2, Sx_b2 = D.load_block("B2_rule")
    ws_b2n, X_b2n, Sx_b2n = D.load_block("B2_norule")

    # Verify Dev baseline against experiments/derived/confirm-v2/calibration/dev-secondaries.json
    dev_ref = json.loads((CAL_DIR / "dev-secondaries.json").read_text())
    W_dev = CV2.W_for(ws_dev, CV2.DEV_SEEDS["main"])
    res_dev = MS.sr_and_abs(ws_dev, X_dev, Sx_dev, W_dev, F)
    np.testing.assert_allclose(res_dev["SR"]["est"], dev_ref["headline"]["SR"]["est"], rtol=1e-12)
    np.testing.assert_allclose(res_dev["SR"]["ci95"], dev_ref["headline"]["SR"]["ci95"], rtol=1e-12)
    np.testing.assert_allclose(res_dev["A_per_100k"]["est"], dev_ref["headline"]["A_per_100k"]["est"], rtol=1e-12)
    np.testing.assert_allclose(res_dev["A_per_100k"]["ci95"], dev_ref["headline"]["A_per_100k"]["ci95"], rtol=1e-12)
    print(
        f"  [VERIFIED] Dev (2022-2024): SR = {res_dev['SR']['est']:.4f} "
        f"[{res_dev['SR']['ci95'][0]:.4f}, {res_dev['SR']['ci95'][1]:.4f}], "
        f"A = {res_dev['A_per_100k']['est']:.4f} "
        f"[{res_dev['A_per_100k']['ci95'][0]:.4f}, {res_dev['A_per_100k']['ci95'][1]:.4f}]",
        flush=True,
    )

    def prep_ws(ws: pd.DataFrame, tag: str) -> pd.DataFrame:
        out = ws[["event_id", "role", "peak_out"]].copy()
        out["event_id"] = tag + ":" + out["event_id"].astype(str)
        return out

    def stack_blocks(items):
        ws_p = pd.concat([prep_ws(w, t) for t, w, _, _ in items], ignore_index=True)
        X_p = np.concatenate([x for _, _, x, _ in items], axis=0)
        Sx_p = np.concatenate([s for _, _, _, s in items], axis=0)
        return ws_p, X_p, Sx_p

    # Deterministic seeds for B1, B2, Pooled (using V.SEED offsets cleanly documented)
    SEEDS = {
        "C1_2019": CV2.C1_SEEDS["main"],       # 20279929 (frozen C1 seed)
        "B1_2020_2021": V.SEED + 300,          # 20261229 (same offset as Test 1)
        "Dev_2022_2024": CV2.DEV_SEEDS["main"],  # 20270529 (frozen Dev seed)
        "B2_2025_rule": V.SEED + 300,          # 20261229
        "B2_2025_norule": V.SEED + 300,        # 20261229
        "Pooled_2019_2025": V.SEED + 9900,     # 20270829
        "Pooled_OOS_excl_Dev": V.SEED + 9901,  # 20270830
        "Pooled_2019_2025_b2norule": V.SEED + 9902,  # 20270831
    }

    ws_pool, X_pool, Sx_pool = stack_blocks([
        ("C1", ws_c1, X_c1, Sx_c1),
        ("B1", ws_b1, X_b1, Sx_b1),
        ("DEV", ws_dev, X_dev, Sx_dev),
        ("B2", ws_b2, X_b2, Sx_b2),
    ])
    ws_oos, X_oos, Sx_oos = stack_blocks([
        ("C1", ws_c1, X_c1, Sx_c1),
        ("B1", ws_b1, X_b1, Sx_b1),
        ("B2", ws_b2, X_b2, Sx_b2),
    ])
    ws_pool_n, X_pool_n, Sx_pool_n = stack_blocks([
        ("C1", ws_c1, X_c1, Sx_c1),
        ("B1", ws_b1, X_b1, Sx_b1),
        ("DEV", ws_dev, X_dev, Sx_dev),
        ("B2n", ws_b2n, X_b2n, Sx_b2n),
    ])

    specs = [
        ("C1_2019", "2019 (C1, confirmatory)", ws_c1, X_c1, Sx_c1),
        ("B1_2020_2021", "2020-2021 (B1)", ws_b1, X_b1, Sx_b1),
        ("Dev_2022_2024", "2022-2024 (Dev)", ws_dev, X_dev, Sx_dev),
        ("B2_2025_rule", "2025 (B2, A1.1 completeness rule)", ws_b2, X_b2, Sx_b2),
        ("Pooled_2019_2025", "Pooled 2019-2025 (C1 + B1 + Dev + B2_rule)", ws_pool, X_pool, Sx_pool),
        ("Pooled_OOS_excl_Dev", "Pooled out-of-sample 2019, 2020-2021, 2025 (excl. Dev)", ws_oos, X_oos, Sx_oos),
        ("B2_2025_norule", "2025 (B2, without A1.1 rule; sensitivity)", ws_b2n, X_b2n, Sx_b2n),
        ("Pooled_2019_2025_b2norule", "Pooled 2019-2025 (with B2_norule; sensitivity)", ws_pool_n, X_pool_n, Sx_pool_n),
    ]

    rows = []
    for key, label, ws, X, Sx in specs:
        seed = SEEDS[key]
        W = CV2.W_for(ws, seed)
        r = MS.sr_and_abs(ws, X, Sx, W, F)
        rho_pl = r["placebo_O"] / r["placebo_E"] if r["placebo_E"] > 0 else np.nan
        rows.append({
            "block": key,
            "label": label,
            "seed": seed,
            "resamples": V.NB,
            "events": int(r["events_with_outage_window"]),
            "outage_windows": int((ws.role == "O").sum()),
            "placebo_windows": int((ws.role == "P").sum()),
            "outage_O": float(r["outage_O"]),
            "outage_E": float(r["outage_E"]),
            "placebo_O": float(r["placebo_O"]),
            "placebo_E": float(r["placebo_E"]),
            "rho_pl": float(rho_pl),
            "customers_out": float(r["customers_out"]),
            "SR": float(r["SR"]["est"]),
            "SR_ci95_lo": float(r["SR"]["ci95"][0]),
            "SR_ci95_hi": float(r["SR"]["ci95"][1]),
            "SR_bca_lo": float(r["SR"]["ci95_bca"][0]),
            "SR_bca_hi": float(r["SR"]["ci95_bca"][1]),
            "A_per_100k": float(r["A_per_100k"]["est"]),
            "A_ci95_lo": float(r["A_per_100k"]["ci95"][0]),
            "A_ci95_hi": float(r["A_per_100k"]["ci95"][1]),
            "A_bca_lo": float(r["A_per_100k"]["ci95_bca"][0]),
            "A_bca_hi": float(r["A_per_100k"]["ci95_bca"][1]),
        })
    return rows


def main():
    source_summary, cad_rows, nyc_rows, label_audits = run_cad_check()
    nfirs_rows = run_nfirs_pooled_check()

    df_src = pd.DataFrame(source_summary)
    df_cad = pd.DataFrame(cad_rows)
    df_nyc = pd.DataFrame(nyc_rows)
    df_nfirs = pd.DataFrame(nfirs_rows)

    print("\n--- CAD Agency Classification ---")
    print(df_src[["source", "group", "outage_onsets", "controls", "outage_O", "outage_E", "sum_D"]].to_string(index=False))
    print("\n--- CAD Subsets ---")
    print(df_cad[["subset", "outage_onsets", "controls", "outage_O", "A_CAD", "A_ci95_lo", "A_ci95_hi", "SR_CAD", "SR_ci95_lo", "SR_ci95_hi"]].round(4).to_string(index=False))
    print("\n--- NYC Breakdown ---")
    print(df_nyc[["subset", "outage_onsets", "controls", "outage_O", "outage_E", "control_O", "control_E", "A_CAD", "A_ci95_lo", "A_ci95_hi", "SR_CAD", "SR_ci95_lo", "SR_ci95_hi"]].round(4).to_string(index=False))
    print("\n--- Label Audits (Outage Onset Windows -2..+1) ---")
    print(json.dumps(label_audits, indent=2))
    print("\n--- Multi-Year NFIRS 4-Hour Onset Window ---")
    print(df_nfirs[["block", "events", "outage_windows", "outage_O", "SR", "SR_ci95_lo", "SR_ci95_hi", "A_per_100k", "A_ci95_lo", "A_ci95_hi"]].round(4).to_string(index=False))

    # Save CSVs and JSON
    df_src.to_csv(OUT / "cad_agency_classification.csv", index=False)
    df_cad.to_csv(OUT / "cad_label_specificity.csv", index=False)
    df_nyc.to_csv(OUT / "cad_nyc_breakdown.csv", index=False)
    df_nfirs.to_csv(OUT / "nfirs_onset_by_block.csv", index=False)

    results = {
        "cad_agency_classification": source_summary,
        "cad_label_specificity": cad_rows,
        "cad_nyc_breakdown": nyc_rows,
        "cad_label_audits": label_audits,
        "nfirs_onset_by_block": nfirs_rows,
    }
    (OUT / "results.json").write_text(json.dumps(results, indent=2) + "\n")

    # Input manifest
    in_paths = [
        C2_DIR / "crosswalk.json",
        C2_DIR / "confirm-hourly.csv",
        C2_DIR / "confirm-expected.csv",
        C2_DIR / "onsets.csv",
        C2_DIR / "controls.csv",
        C2_DIR / "results.json",
        EXP / "raw/cad/nyc/elev_rows_20260930.csv.gz",
        EXP / "raw/cad/cincinnati/elev_rows_20260930.csv.gz",
        EXP / "raw/cad/montgomery/elev_rows_20260930.csv.gz",
        C1_DIR / "windows.csv",
        C1_DIR / "results.json",
        EXP / "scratch/confirm-v2/C1/panel_2019/predictions.parquet",
        EXP / "raw/nfirs/nfirs_353_2019.jsonl.gz",
        EXP / "scratch/confirm/B1/block/pool_353_primary.parquet",
        EXP / "scratch/confirm/B1/block/pool_353_primary.npz",
        EXP / "scratch/confirm/dryrun/pool_353_primary.parquet",
        EXP / "scratch/confirm/dryrun/pool_353_primary.npz",
        EXP / "scratch/confirm/B2/block_rule/pool_353_primary.parquet",
        EXP / "scratch/confirm/B2/block_rule/pool_353_primary.npz",
        EXP / "scratch/confirm/B2/block/pool_353_primary.parquet",
        EXP / "scratch/confirm/B2/block/pool_353_primary.npz",
    ]
    manifest = {
        "python": sys.version,
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "sha256": {str(p.relative_to(STUDY)): digest(p) for p in in_paths},
    }
    (OUT / "inputs.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"\nWrote outputs to {OUT}", flush=True)


if __name__ == "__main__":
    main()
