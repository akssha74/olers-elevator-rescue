"""Post hoc EAGLE-I missingness sensitivity for Test 1 (B1 2020-2021, B2 2025, Pooled) and Dispatch C2.

Run from study root:
    ../../.venv/bin/python -B paper-icccit/revision/missing-other-blocks/replay.py
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow
import pyarrow as pa
import pyarrow.csv as pacsv

OUT = Path(__file__).resolve().parent
STUDY = OUT.parents[2]
EXP = STUDY / "experiments"
CODE = EXP / "code"
sys.path.insert(0, str(CODE))

import common  # noqa: E402
import confirm as C  # noqa: E402
import strengthen as S  # noqa: E402
import v2_c2_analysis as C2A  # noqa: E402

RAW_LOCAL = EXP / "raw/eaglei"
RAW_SIB = STUDY.parent / "disaster-power-telecom-restoration/experiments/raw/external/eaglei"

B1_POOL = EXP / "scratch/confirm/B1/block/pool_353_primary"
B2_POOL = EXP / "scratch/confirm/B2/block_rule/pool_353_primary"
B1_SUM = EXP / "derived/confirm/B1/block-summary.json"
B2_SUM = EXP / "derived/confirm/B2/block-summary.json"
POOLED_JSON = EXP / "derived/confirm/pooled.json"

C2_DIR = EXP / "derived/confirm-v2/C2"
C2_RES = C2_DIR / "results.json"


def eaglei_path(year):
    p = (RAW_LOCAL if year <= 2021 else RAW_SIB) / f"eaglei_outages_{year}.csv"
    if not p.exists():
        raise FileNotFoundError(f"Missing raw EAGLE-I file for {year}: {p}")
    return p


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(2**22), b""):
            h.update(chunk)
    return h.hexdigest()


def read_year_raw(year, counties_set):
    """Stream one raw EAGLE-I CSV -> regular 15-min + observed off-grid UTC slot arrays for `counties_set`.

    Returns:
      counties: pd.Index of int32 FIPS
      slot_secs: int64 UTC epoch seconds of each slot (sorted)
      grid: (C, T) float64 sum of customers_out (NaN -> 0)
      present: (C, T) bool county row present at slot
      null: (C, T) bool county row had null customers_out at slot
      national: (T,) bool slot observed nationally (after dropping invalid fips_code, matching build_eaglei.py)
      hours: pd.DatetimeIndex of all UTC hours in `year`
    """
    path = eaglei_path(year)
    hdr = path.open("r", encoding="utf-8", errors="ignore").readline().strip().split(",")
    val_col = "customers_out" if "customers_out" in hdr else "sum"
    types = {"fips_code": pa.string(), val_col: pa.string(), "run_start_time": pa.timestamp("s")}
    stream = pacsv.open_csv(
        path,
        read_options=pacsv.ReadOptions(block_size=2**24),
        convert_options=pacsv.ConvertOptions(
            include_columns=["fips_code", val_col, "run_start_time"],
            column_types=types,
            strings_can_be_null=True,
        ),
    )

    t0 = int(pd.Timestamp(f"{year}-01-01 00:00:00").value // 10**9)
    t1 = int(pd.Timestamp(f"{year + 1}-01-01 00:00:00").value // 10**9)
    n_reg = (t1 - t0) // 900
    reg_nat = np.zeros(n_reg, dtype=bool)
    extra_nat = set()

    counties = pd.Index(sorted(int(f) for f in counties_set), dtype=np.int32)
    c_map = {int(f): i for i, f in enumerate(counties)}
    reg_grid = np.zeros((len(counties), n_reg), dtype=np.float64)
    reg_pres = np.zeros((len(counties), n_reg), dtype=bool)
    reg_null = np.zeros((len(counties), n_reg), dtype=bool)
    extra_rows = []  # (ci, sec, val_float_or_nan)

    for batch in stream:
        f_s = pd.to_numeric(batch.column("fips_code").to_pandas(), errors="coerce")
        valid_f = f_s.notna().to_numpy()
        if not valid_f.any():
            continue
        f_arr = f_s.to_numpy()[valid_f].astype(np.int32)
        secs = batch.column("run_start_time").to_numpy().astype("datetime64[s]").astype(np.int64)[valid_f]
        in_yr = (secs >= t0) & (secs < t1)
        if not in_yr.all():
            f_arr = f_arr[in_yr]
            secs = secs[in_yr]
        rel = secs - t0
        on_grid = (rel % 900) == 0
        if on_grid.any():
            reg_nat[rel[on_grid] // 900] = True
        if (~on_grid).any():
            extra_nat.update(secs[~on_grid].tolist())

        # Filter to target counties
        idx = counties.get_indexer(f_arr)
        keep = idx >= 0
        if not keep.any():
            continue
        ci = idx[keep]
        s_k = secs[keep]
        r_k = rel[keep]
        og_k = on_grid[keep]
        v_raw = batch.column(val_col).to_pandas().to_numpy()[valid_f]
        if not in_yr.all():
            v_raw = v_raw[in_yr]
        v_k = pd.to_numeric(pd.Series(v_raw[keep]), errors="coerce").to_numpy(dtype=np.float64)

        if og_k.any():
            q = r_k[og_k] // 900
            c_og = ci[og_k]
            v_og = v_k[og_k]
            reg_pres[c_og, q] = True
            np.logical_or.at(reg_null, (c_og, q), np.isnan(v_og))
            np.add.at(reg_grid, (c_og, q), np.nan_to_num(v_og))
        if (~og_k).any():
            for c_i, sec_i, val_i in zip(ci[~og_k], s_k[~og_k], v_k[~og_k]):
                extra_rows.append((int(c_i), int(sec_i), float(val_i)))

    reg_secs = t0 + np.arange(n_reg, dtype=np.int64) * 900
    if not extra_nat:
        slot_secs = reg_secs
        grid, present, null, national = reg_grid, reg_pres, reg_null, reg_nat
    else:
        ex_secs = np.array(sorted(extra_nat), dtype=np.int64)
        slot_secs = np.sort(np.concatenate([reg_secs, ex_secs]))
        pos_reg = np.searchsorted(slot_secs, reg_secs)
        T = len(slot_secs)
        grid = np.zeros((len(counties), T), dtype=np.float64)
        present = np.zeros((len(counties), T), dtype=bool)
        null = np.zeros((len(counties), T), dtype=bool)
        national = np.zeros(T, dtype=bool)
        grid[:, pos_reg] = reg_grid
        present[:, pos_reg] = reg_pres
        null[:, pos_reg] = reg_null
        national[pos_reg] = reg_nat
        national[np.searchsorted(slot_secs, ex_secs)] = True
        for c_i, sec_i, val_i in extra_rows:
            q = int(np.searchsorted(slot_secs, sec_i))
            present[c_i, q] = True
            if np.isnan(val_i):
                null[c_i, q] = True
            else:
                grid[c_i, q] += val_i

    hours = pd.date_range(f"{year}-01-01 00:00:00", f"{year}-12-31 23:00:00", freq="h")
    h_idx = (slot_secs - t0) // 3600
    starts = np.searchsorted(h_idx, np.arange(len(hours)))
    n_snap = np.add.reduceat(national.astype(np.int32), starts)
    print(
        f"  Year {year}: snaps={int(national.sum())}, extra_ts={len(extra_nat)}, "
        f"empty_h={int((n_snap == 0).sum())}, partial_h={int(((n_snap > 0) & (n_snap < 4)).sum())}",
        flush=True,
    )
    return {
        "year": year,
        "counties": counties,
        "slot_secs": slot_secs,
        "grid": grid,
        "present": present,
        "null": null,
        "national": national,
        "hours": hours,
        "n_snap": n_snap,
    }


def concat_years(year_dicts, target_counties):
    """Concatenate consecutive year dicts along the slot/hour axis for `target_counties`."""
    counties = pd.Index(sorted(int(f) for f in target_counties), dtype=np.int32)
    slot_secs = np.concatenate([d["slot_secs"] for d in year_dicts])
    national = np.concatenate([d["national"] for d in year_dicts])
    hours = pd.DatetimeIndex(np.concatenate([d["hours"].values for d in year_dicts]))
    t0 = int(hours[0].value // 10**9)
    h_idx = (slot_secs - t0) // 3600
    starts = np.searchsorted(h_idx, np.arange(len(hours)))

    C_n = len(counties)
    T = len(slot_secs)
    grid = np.zeros((C_n, T), dtype=np.float64)
    present = np.zeros((C_n, T), dtype=bool)
    null = np.zeros((C_n, T), dtype=bool)
    off = 0
    for d in year_dicts:
        n_t = len(d["slot_secs"])
        idx = d["counties"].get_indexer(counties)
        assert (idx >= 0).all(), f"Missing county in year {d['year']}"
        grid[:, off:off + n_t] = d["grid"][idx]
        present[:, off:off + n_t] = d["present"][idx]
        null[:, off:off + n_t] = d["null"][idx]
        off += n_t

    return {
        "counties": counties,
        "slot_secs": slot_secs,
        "national": national,
        "hours": hours,
        "starts": starts,
        "grid": grid,
        "present": present,
        "null": null,
    }


def county_utc_hourly(cat, ci):
    """Build UTC hourly DataFrame for one county index `ci` in concatenated slot catalog `cat`."""
    starts = cat["starts"]
    nat = cat["national"]
    n = np.add.reduceat(nat.astype(np.int32), starts)
    slots = np.add.reduceat(np.ones(len(nat), dtype=np.int32), starts)

    x = cat["grid"][ci]
    seen = cat["present"][ci]
    bad = cat["null"][ci]
    valid = seen & ~bad

    def hourly(a, denom=n):
        s = np.add.reduceat(a, starts)
        with np.errstate(divide="ignore", invalid="ignore"):
            v = s / np.where(denom > 0, denom, np.nan)
        return pd.Series(v, index=cat["hours"]).astype("float32").ffill().fillna(0.0)

    carry = pd.Series(x).where(seen).ffill(limit=4).fillna(0.0).to_numpy()
    reports = np.add.reduceat(valid.astype(np.int32), starts)
    seen_h = np.add.reduceat(seen.astype(np.int32), starts)
    bad_h = np.add.reduceat(bad.astype(np.int32), starts)

    return pd.DataFrame(
        {
            "baseline": hourly(x),
            "county_carry4": hourly(carry * nat),
            "reported_mean": hourly(x, np.where(n > 0, np.maximum(1, reports), 0)),
            "numeric": reports,
            "absent": n - seen_h,
            "null": bad_h,
            "gap": slots - n,
            "slots": slots,
        },
        index=cat["hours"],
    )


def build_test1_audit(ws, cat, tz_map, mcc_map):
    """Reconstruct per-window local exposures (-24..+72) and audit counts for Test 1 block `ws`."""
    rows = []
    for f, grp in ws.groupby("fips"):
        ci = cat["counties"].get_loc(int(f))
        utc_df = county_utc_hourly(cat, ci)
        tz = tz_map[int(f)]
        loc_idx = utc_df.index.tz_localize("UTC").tz_convert(tz).tz_localize(None)
        # Local wall-clock hourly exposure (average repeated DST fall-back hours, ffill spring skip)
        exp_cols = ["baseline", "county_carry4", "reported_mean"]
        exp_loc = utc_df[exp_cols].set_index(loc_idx).groupby(level=0).mean()
        loc_grid = pd.date_range(exp_loc.index.min(), exp_loc.index.max(), freq="h")
        exp_loc = exp_loc.reindex(loc_grid).ffill()

        cnt_cols = ["numeric", "absent", "null", "gap", "slots"]
        cnt_utc = utc_df[cnt_cols].copy()
        cnt_utc["loc"] = loc_idx

        cust = float(mcc_map[int(f)])
        for r in grp.itertuples():
            on_l = pd.Timestamp(r.onset_local)
            h = pd.date_range(on_l - pd.Timedelta(hours=24), periods=97, freq="h")
            a = exp_loc.loc[h]
            b = cnt_utc[cnt_utc["loc"].isin(h)]
            d = {
                "row_idx": r.Index,
                "customers": cust,
                "k0_base": float(a["baseline"].iloc[24]),
            }
            for col in exp_cols:
                d[f"{col}_peak"] = float(a[col].max())
                d[f"{col}_peakfrac"] = float(a[col].max()) / cust
                d[f"{col}_dose"] = float(a[col].iloc[24:].max())
            for col in cnt_cols:
                d[f"full_{col}"] = int(b[col].sum())
            rows.append(d)
    return pd.DataFrame(rows).set_index("row_idx").sort_index()


def eval_test1(ws_base, X_base, Sx_base, aud, block_name, seed, policy, dose_col, keep_mask, restrict_common=False):
    """Evaluate Test 1 primary (event_rho, L) and secondary (eb_rho, L) under a policy."""
    is_o = (ws_base.role == "O").to_numpy()
    keep_p = (~is_o) & keep_mask.to_numpy()
    ws = ws_base.copy()
    ws["peak_out"] = np.where(is_o, aud[dose_col].to_numpy(), ws["peak_out"].to_numpy())

    if restrict_common:
        ctrl_evs = set(ws.loc[keep_p, "event_id"].unique())
        sel = (is_o & ws.event_id.isin(ctrl_evs).to_numpy()) | keep_p
    else:
        sel = is_o | keep_p

    ws_s = ws.loc[sel].reset_index(drop=True)
    X_s = {k: v[sel] for k, v in X_base.items()}
    Sx_s = {k: v[sel] for k, v in Sx_base.items()}

    n_ev = int(ws_s.loc[ws_s.role == "O", "event_id"].nunique())
    n_o = int((ws_s.role == "O").sum())
    n_p = int((ws_s.role == "P").sum())
    n_ctrl_ev = int(ws_s.loc[ws_s.role == "P", "event_id"].nunique())
    n_sum = float(ws_s.loc[ws_s.role == "O", "peak_out"].sum())

    if n_ev == 0 or n_p == 0:
        return {
            "block": block_name, "policy": policy, "events": n_ev, "control_events": n_ctrl_ev,
            "outages": n_o, "controls": n_p, "customers_out_peak_sum": n_sum,
            "est": np.nan, "ci95_pct_lo": np.nan, "ci95_pct_hi": np.nan,
            "ci95_bca_lo": np.nan, "ci95_bca_hi": np.nan,
            "offset_shift": np.nan, "est_shifted": np.nan,
            "rule_method": "", "rule_ci95_lo": np.nan, "rule_ci95_hi": np.nan,
            "eb_est": np.nan, "eb_ci95_lo": np.nan, "eb_ci95_hi": np.nan,
        }

    W = S.boot_weights(n_ev, seed)
    names = list(X_s.keys())
    m_L = names.index("L")
    method = C.interval_method(block_name)
    shift = C.offset_shift(block_name, n_ev) if block_name in ("B1", "pooled") else 0.0

    f_ev = S.did_fit(ws_s, X_s, Sx_s, W, mode="event_rho")
    rs = C.rate_stats(f_ev, m_L, method=method, shift=shift)
    f_eb = S.did_fit(ws_s, X_s, Sx_s, W, mode="eb_rho")
    eb_rep = S.did_report(f_eb, names)["L"]["per_100k_customers_out"]

    return {
        "block": block_name,
        "policy": policy,
        "events": n_ev,
        "control_events": n_ctrl_ev,
        "outages": n_o,
        "controls": n_p,
        "customers_out_peak_sum": n_sum,
        "est": rs["est"],
        "ci95_pct_lo": rs["ci95_percentile"][0],
        "ci95_pct_hi": rs["ci95_percentile"][1],
        "ci95_bca_lo": rs["ci95_bca"][0],
        "ci95_bca_hi": rs["ci95_bca"][1],
        "offset_shift": rs["offset_shift"],
        "est_shifted": rs["est_shifted"],
        "rule_method": method,
        "rule_ci95_lo": rs["ci95"][0],
        "rule_ci95_hi": rs["ci95"][1],
        "eb_est": eb_rep["est"],
        "eb_ci95_lo": eb_rep["ci95"][0],
        "eb_ci95_hi": eb_rep["ci95"][1],
    }


def build_c2_audit(on_u, ct_u, on_meta, ct_meta, cat):
    """Reconstruct UTC exposures and audit counts for C2 usable outage onsets and controls."""
    utc_cache = {}
    for f in sorted(set(on_u.fips.astype(int)) | set(ct_u.fips.astype(int))):
        ci = cat["counties"].get_loc(int(f))
        utc_cache[int(f)] = county_utc_hourly(cat, ci)

    exp_cols = ["baseline", "county_carry4", "reported_mean"]
    cnt_cols = ["numeric", "absent", "null", "gap", "slots"]

    on_rows = []
    for r in on_u.itertuples():
        m = on_meta.loc[r.onset_id]
        o_utc = pd.Timestamp(m.onset_utc)
        e_utc = pd.Timestamp(m.end_utc)
        df = utc_cache[int(r.fips)]
        pre_span = df.loc[o_utc - pd.Timedelta(hours=24): o_utc - pd.Timedelta(hours=3)]
        ep_span = df.loc[o_utc: e_utc]
        full_span = df.loc[o_utc - pd.Timedelta(hours=24): o_utc + pd.Timedelta(hours=24)]
        d = {
            "onset_id": r.onset_id,
            "kind": "outage",
            "fips": int(r.fips),
            "source": r.source,
            "onset_utc": o_utc,
            "end_utc": e_utc,
            "frozen_peak": float(m.peak),
            "frozen_pre": float(m.max_out_pre_m24_m3),
            "dose_share": float(m.dose_share),
        }
        for col in exp_cols:
            d[f"{col}_peak"] = float(ep_span[col].max())
            d[f"{col}_D"] = float(ep_span[col].max()) * float(m.dose_share)
            d[f"{col}_pre"] = float(pre_span[col].max())
        for col in cnt_cols:
            d[f"pm24_{col}"] = int(full_span[col].sum())
        on_rows.append(d)

    ct_rows = []
    for r in ct_u.itertuples():
        m = ct_meta.loc[r.onset_id]
        o_utc = pd.Timestamp(m.onset_utc)
        df = utc_cache[int(r.fips)]
        span = df.loc[o_utc - pd.Timedelta(hours=24): o_utc + pd.Timedelta(hours=24)]
        d = {
            "onset_id": r.onset_id,
            "kind": "control",
            "fips": int(r.fips),
            "source": r.source,
            "onset_utc": o_utc,
            "end_utc": pd.NaT,
            "frozen_peak": np.nan,
            "frozen_pre": float(m.max_out_m24_p24),
            "dose_share": np.nan,
        }
        for col in exp_cols:
            d[f"{col}_peak"] = np.nan
            d[f"{col}_D"] = np.nan
            d[f"{col}_pre"] = float(span[col].max())
        for col in cnt_cols:
            d[f"pm24_{col}"] = int(span[col].sum())
        ct_rows.append(d)

    return pd.DataFrame(on_rows).set_index("onset_id"), pd.DataFrame(ct_rows).set_index("onset_id")


def eval_c2(on_u, ct_u, policy, on_D, keep_on, keep_ct, seed):
    """Evaluate C2 A_CAD_per_100k and SR_CAD using frozen v2_c2_analysis.stats."""
    on_s = on_u.loc[keep_on].copy().reset_index(drop=True)
    on_s["D"] = on_D.loc[on_u.loc[keep_on, "onset_id"]].to_numpy()
    ct_s = ct_u.loc[keep_ct].copy().reset_index(drop=True)

    miss = sorted(set(on_s.source) - set(ct_s.source))
    if len(on_s) == 0 or len(ct_s) == 0 or miss:
        return {
            "policy": policy, "outage_onsets": len(on_s), "controls": len(ct_s),
            "sum_D": float(on_s.D.sum()) if len(on_s) else 0.0,
            "outage_O": float(on_s.O4.sum()), "outage_E": float(on_s.E4.sum()),
            "control_O": float(ct_s.O4.sum()), "control_E": float(ct_s.E4.sum()),
            "A_CAD": np.nan, "A_lo": np.nan, "A_hi": np.nan, "A_bca_lo": np.nan, "A_bca_hi": np.nan,
            "SR_CAD": np.nan, "SR_lo": np.nan, "SR_hi": np.nan,
            "note": f"non-estimable: missing controls for sources {miss}",
        }

    st = C2A.stats(on_s, ct_s, seed, nb=C2A.NB, bca=True)
    return {
        "policy": policy,
        "outage_onsets": st["outage_onsets"],
        "controls": st["controls"],
        "sum_D": st["sum_D"],
        "outage_O": st["outage_O"],
        "outage_E": st["outage_E"],
        "control_O": st["control_O"],
        "control_E": st["control_E"],
        "A_CAD": st["A_CAD_per_100k"]["est"],
        "A_lo": st["A_CAD_per_100k"]["ci95"][0],
        "A_hi": st["A_CAD_per_100k"]["ci95"][1],
        "A_bca_lo": st["A_CAD_per_100k"]["ci95_bca"][0],
        "A_bca_hi": st["A_CAD_per_100k"]["ci95_bca"][1],
        "SR_CAD": st["SR_CAD"]["est"],
        "SR_lo": st["SR_CAD"]["ci95"][0],
        "SR_hi": st["SR_CAD"]["ci95"][1],
        "note": "",
    }


def main():
    print("Loading frozen Test 1 and C2 tables...", flush=True)
    ws_b1, X_b1, Sx_b1 = C.load_windows(str(B1_POOL))
    ws_b2, X_b2, Sx_b2 = C.load_windows(str(B2_POOL))

    cty = common.counties().set_index("fips")
    tz_map = cty.tzid.to_dict()
    mcc_map = common.mcc()

    c2_hourly = pd.read_csv(C2_DIR / "confirm-hourly.csv", parse_dates=["onset_local"])
    c2_u = C2A.unit_sums(c2_hourly)
    c2_on_u, c2_ct_u = C2A.split_units(c2_u)

    c2_on_raw = pd.read_csv(C2_DIR / "onsets.csv", parse_dates=["onset_utc", "onset_local", "end_utc"])
    c2_on_raw["onset_id"] = [f"outage|{r.fips}|{r.onset_local:%Y-%m-%dT%H:%M}" for r in c2_on_raw.itertuples()]
    c2_on_meta = c2_on_raw.set_index("onset_id")

    c2_ct_raw = pd.read_csv(C2_DIR / "controls.csv", parse_dates=["onset_utc", "onset_local"])
    c2_ct_raw["onset_id"] = [f"control|{r.fips}|{r.onset_local:%Y-%m-%dT%H:%M}" for r in c2_ct_raw.itertuples()]
    c2_ct_meta = c2_ct_raw.set_index("onset_id")

    # Determine required counties per raw EAGLE-I year (each CSV read at most once)
    b1_fips = set(ws_b1.fips.astype(int).unique())
    b2_fips = set(ws_b2.fips.astype(int).unique())
    c2_fips = set(c2_on_u.fips.astype(int).unique()) | set(c2_ct_u.fips.astype(int).unique())

    year_counties = {}
    for y in range(2015, 2026):
        s = set(c2_fips)
        if y in (2020, 2021, 2022):
            s |= b1_fips
        if y == 2025:
            s |= b2_fips
        year_counties[y] = s

    print("Streaming raw EAGLE-I CSVs (2015-2025)...", flush=True)
    yr_data = {y: read_year_raw(y, year_counties[y]) for y in range(2015, 2026)}

    # --- Reconstruct exposures ---
    print("Reconstructing B1 (2020-2021) exposures...", flush=True)
    cat_b1 = concat_years([yr_data[2020], yr_data[2021], yr_data[2022]], b1_fips)
    aud_b1 = build_test1_audit(ws_b1, cat_b1, tz_map, mcc_map)

    print("Reconstructing B2 (2025) exposures...", flush=True)
    cat_b2 = concat_years([yr_data[2025]], b2_fips)
    aud_b2 = build_test1_audit(ws_b2, cat_b2, tz_map, mcc_map)

    print("Reconstructing C2 (2015-2025) exposures...", flush=True)
    cat_c2 = concat_years([yr_data[y] for y in range(2015, 2026)], c2_fips)
    aud_c2_on, aud_c2_ct = build_c2_audit(c2_on_u, c2_ct_u, c2_on_meta, c2_ct_meta, cat_c2)

    # --- Verify baseline exposures ---
    for tag, ws, aud in [("B1", ws_b1, aud_b1), ("B2", ws_b2, aud_b2)]:
        np.testing.assert_allclose(aud["k0_base"], ws["out0"], rtol=1e-6, atol=1e-4)
        np.testing.assert_allclose(aud["baseline_dose"], ws["peak_out"], rtol=1e-6, atol=1e-4)
        np.testing.assert_allclose(aud["baseline_peakfrac"], ws["peakfrac"], rtol=1e-6, atol=1e-6)
        print(f"  {tag} baseline exposures verified exact (max dose diff = {np.max(np.abs(aud['baseline_dose'] - ws['peak_out'])):.2e})", flush=True)

    np.testing.assert_allclose(aud_c2_on["baseline_peak"], aud_c2_on["frozen_peak"], rtol=1e-6, atol=1e-4)
    np.testing.assert_allclose(aud_c2_on["baseline_pre"], aud_c2_on["frozen_pre"], rtol=1e-6, atol=1e-4)
    np.testing.assert_allclose(aud_c2_ct["baseline_pre"], aud_c2_ct["frozen_pre"], rtol=1e-6, atol=1e-4)
    print(
        f"  C2 baseline exposures verified exact (max peak diff = {np.max(np.abs(aud_c2_on['baseline_peak'] - aud_c2_on['frozen_peak'])):.2e}, "
        f"max ctrl pre diff = {np.max(np.abs(aud_c2_ct['baseline_pre'] - aud_c2_ct['frozen_pre'])):.2e})",
        flush=True,
    )

    # --- Verify & run Test 1 (B1, B2, Pooled) ---
    b1_ref = json.loads(B1_SUM.read_text())
    b2_ref = json.loads(B2_SUM.read_text())["with_completeness_rule"]
    pool_ref = json.loads(POOLED_JSON.read_text())

    ws_pool = pd.concat([ws_b1, ws_b2], ignore_index=True)
    X_pool = {k: np.concatenate([X_b1[k], X_b2[k]]) for k in X_b1}
    Sx_pool = {k: np.concatenate([Sx_b1[k], Sx_b2[k]]) for k in Sx_b1}
    aud_pool = pd.concat([aud_b1, aud_b2], ignore_index=True)

    t1_rows = []
    block_specs = [
        ("B1", ws_b1, X_b1, Sx_b1, aud_b1, C.SEED + 300, b1_ref),
        ("B2", ws_b2, X_b2, Sx_b2, aud_b2, C.SEED + 300, b2_ref),
        ("pooled", ws_pool, X_pool, Sx_pool, aud_pool, C.POOL_SEEDS["353"], pool_ref),
    ]

    for bname, ws, X, Sx, aud, seed, ref in block_specs:
        policies = [
            ("baseline", "baseline_dose", aud["baseline_peakfrac"] < 0.01),
            ("county_carry4", "county_carry4_dose", aud["county_carry4_peakfrac"] < 0.01),
            ("reported_mean", "reported_mean_dose", aud["reported_mean_peakfrac"] < 0.01),
            ("no_national_gap", "baseline_dose", aud["full_gap"] == 0),
        ]
        base_row = None
        for pol, dcol, kmask in policies:
            r = eval_test1(ws, X, Sx, aud, bname, seed, pol, dcol, kmask, restrict_common=False)
            t1_rows.append(r)
            if pol == "baseline":
                base_row = r
                # Verify against frozen JSON
                if bname in ("B1", "B2"):
                    np.testing.assert_allclose(r["est"], ref["primary_event_rho_L_per_100k_customers_out"]["est"], rtol=1e-12)
                    np.testing.assert_allclose([r["ci95_pct_lo"], r["ci95_pct_hi"]], ref["primary_ci95_percentile"], rtol=1e-12)
                    np.testing.assert_allclose([r["ci95_bca_lo"], r["ci95_bca_hi"]], ref["primary_ci95_bca"], rtol=1e-12)
                    np.testing.assert_allclose([r["rule_ci95_lo"], r["rule_ci95_hi"]], ref["primary_ci95_used"], rtol=1e-12)
                    np.testing.assert_allclose(r["eb_est"], ref["A1_3_bounds"]["eb_rho_L_per_100k"]["est"], rtol=1e-12)
                else:
                    pa_ref = ref["primary_pooled_A1"]
                    np.testing.assert_allclose(r["est"], pa_ref["est"], rtol=1e-12)
                    np.testing.assert_allclose([r["ci95_pct_lo"], r["ci95_pct_hi"]], pa_ref["ci95_percentile"], rtol=1e-12)
                    np.testing.assert_allclose([r["ci95_bca_lo"], r["ci95_bca_hi"]], pa_ref["ci95_bca"], rtol=1e-12)
                    np.testing.assert_allclose([r["rule_ci95_lo"], r["rule_ci95_hi"]], pa_ref["ci95"], rtol=1e-12)
                print(f"  {bname} baseline estimates & CIs verified exact (rtol=1e-12)", flush=True)
            else:
                if r["control_events"] < base_row["control_events"]:
                    r_pair = eval_test1(ws, X, Sx, aud, bname, seed, pol + "_paired", dcol, kmask, restrict_common=True)
                    t1_rows.append(r_pair)

    # --- Verify & run Dispatch C2 ---
    c2_ref = json.loads(C2_RES.read_text())
    c2_seed = c2_ref["seed"]
    all_on = pd.Series(True, index=c2_on_u.index)
    all_ct = pd.Series(True, index=c2_ct_u.index)

    c2_rows = []
    c2_base = eval_c2(c2_on_u, c2_ct_u, "baseline", aud_c2_on["baseline_D"], all_on, all_ct, c2_seed)
    c2_rows.append(c2_base)
    p = c2_ref["primary"]
    np.testing.assert_allclose(c2_base["A_CAD"], p["A_CAD_per_100k"]["est"], rtol=1e-12)
    np.testing.assert_allclose([c2_base["A_lo"], c2_base["A_hi"]], p["A_CAD_per_100k"]["ci95"], rtol=1e-12)
    np.testing.assert_allclose([c2_base["A_bca_lo"], c2_base["A_bca_hi"]], p["A_CAD_per_100k"]["ci95_bca"], rtol=1e-12)
    np.testing.assert_allclose(c2_base["SR_CAD"], p["SR_CAD"]["est"], rtol=1e-12)
    np.testing.assert_allclose([c2_base["SR_lo"], c2_base["SR_hi"]], p["SR_CAD"]["ci95"], rtol=1e-12)
    print("  C2 baseline estimates & CIs verified exact (rtol=1e-12)", flush=True)

    # C2 variants
    for pol in ("county_carry4", "reported_mean"):
        keep_ct = (aud_c2_ct.loc[c2_ct_u.onset_id, f"{pol}_pre"].to_numpy() < 1000.0)
        keep_on = (aud_c2_on.loc[c2_on_u.onset_id, f"{pol}_pre"].to_numpy() < 1000.0)
        c2_rows.append(eval_c2(c2_on_u, c2_ct_u, pol, aud_c2_on[f"{pol}_D"], all_on, pd.Series(keep_ct, index=c2_ct_u.index), c2_seed))
        if not keep_on.all():
            c2_rows.append(eval_c2(c2_on_u, c2_ct_u, pol + "_full_recheck", aud_c2_on[f"{pol}_D"],
                                   pd.Series(keep_on, index=c2_on_u.index), pd.Series(keep_ct, index=c2_ct_u.index), c2_seed))

    keep_ct_nogap = (aud_c2_ct.loc[c2_ct_u.onset_id, "pm24_gap"].to_numpy() == 0)
    c2_rows.append(eval_c2(c2_on_u, c2_ct_u, "no_national_gap", aud_c2_on["baseline_D"],
                           all_on, pd.Series(keep_ct_nogap, index=c2_ct_u.index), c2_seed))

    df_t1 = pd.DataFrame(t1_rows)
    df_c2 = pd.DataFrame(c2_rows)

    print("\n=== TEST 1 (B1 2020-2021, B2 2025, Pooled) ===")
    print(df_t1.round(6).to_string(index=False))
    print("\n=== DISPATCH C2 ===")
    print(df_c2.round(6).to_string(index=False))

    # Save outputs
    df_t1.to_csv(OUT / "effects_test1.csv", index=False)
    df_c2.to_csv(OUT / "effects_c2.csv", index=False)
    ws_b1.join(aud_b1).to_csv(OUT / "audit_b1.csv", index=False)
    ws_b2.join(aud_b2).to_csv(OUT / "audit_b2.csv", index=False)
    pd.concat([aud_c2_on, aud_c2_ct]).to_csv(OUT / "audit_c2.csv")

    # Manifest of inputs
    in_paths = (
        [eaglei_path(y) for y in range(2015, 2026)]
        + [B1_POOL.with_suffix(".parquet"), B1_POOL.with_suffix(".npz"), B1_SUM,
           B2_POOL.with_suffix(".parquet"), B2_POOL.with_suffix(".npz"), B2_SUM, POOLED_JSON,
           C2_DIR / "confirm-hourly.csv", C2_DIR / "onsets.csv", C2_DIR / "controls.csv", C2_RES]
    )
    manifest = {
        "python": sys.version,
        "pandas": pd.__version__,
        "numpy": np.__version__,
        "pyarrow": pyarrow.__version__,
        "sha256": {str(p.relative_to(STUDY.parent)): digest(p) for p in in_paths},
    }
    (OUT / "inputs.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("\nWrote outputs to", OUT, flush=True)


if __name__ == "__main__":
    main()
