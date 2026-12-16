"""Post hoc 2019 C1 fixed-window sensitivity. Run without -O."""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as csv

OUT = Path(__file__).resolve().parent
EXP = OUT.parents[2] / "experiments"
C1 = EXP / "derived/confirm-v2/C1"
RAW = EXP / "raw/eaglei/eaglei_outages_2019.csv"
MCC = EXP.parents[1] / "disaster-power-telecom-restoration/experiments/raw/external/eaglei/MCC.csv"
ROWS = EXP / "scratch/nfirs/rows_353.parquet"
REF = json.loads((C1 / "results.json").read_text())
UTC = pd.date_range("2019-01-01", periods=8760, freq="h")
EXTRA = int((pd.Timestamp("2019-07-17 00:35") - UTC[0]).total_seconds())
STARTS = np.arange(8760)*4 + (np.arange(8760)*3600 > EXTRA)


def sums(a):
    return np.add.reduceat(a, STARTS)


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for part in iter(lambda: handle.read(2**22), b""):
            h.update(part)
    return h.hexdigest()


def raw_grid(counties):
    """All valid national timestamps; accumulate duplicate rows before averaging."""
    grid = np.zeros((len(counties), 35041))
    present = np.zeros_like(grid, bool)
    null = np.zeros_like(grid, bool)
    national = np.zeros(35041, bool)
    types = {"fips_code": pa.int32(), "customers_out": pa.float64(),
             "run_start_time": pa.timestamp("s")}
    stream = csv.open_csv(RAW, read_options=csv.ReadOptions(block_size=2**24),
                          convert_options=csv.ConvertOptions(include_columns=list(types), column_types=types))
    for batch in stream:
        secs = batch[2].to_numpy().astype("int64") - 1546300800
        assert ((secs % 900 == 0) | (secs == EXTRA)).all() and secs.min() >= 0 and secs.max() < 31536000
        q = secs // 900 + (secs >= EXTRA)
        assert batch[0].null_count == 0
        national[q] = True
        i = counties.get_indexer(batch[0].to_numpy())
        k = i >= 0
        pos = i[k], q[k]
        x = batch[1].to_numpy(zero_copy_only=False)[k]
        present[pos] = True
        np.logical_or.at(null, pos, np.isnan(x))
        np.add.at(grid, pos, np.nan_to_num(x))
    return grid, present, null, national


def exposure(w):
    counties = pd.Index(w.fips.unique())
    grid, present, null, national = raw_grid(counties)
    n = sums(national)
    slots = sums(np.ones_like(national))
    print("National snapshots", national.sum(), "empty, partial hours", (n == 0).sum(),
          ((n > 0) & (n < 4)).sum(), flush=True)
    assert (n == 0).sum() == 29 and ((n > 0) & (n < 4)).sum() == 9
    pieces = []
    for f, group in w.groupby("fips"):
        i = counties.get_loc(f)
        x, seen, bad = grid[i], present[i], null[i]
        valid = seen & ~bad
        loc = UTC.tz_localize("UTC").tz_convert(group.tz.iloc[0]).tz_localize(None)

        def hourly(a, denom=n):
            return pd.Series(sums(a) / np.where(denom, denom, np.nan)).astype("float32").ffill()

        carry = pd.Series(x).where(seen).ffill(limit=4).fillna(0).to_numpy()
        reports = sums(valid)
        hours = pd.DataFrame({
            "baseline": hourly(x), "county_carry4": hourly(carry * national),
            "reported_mean": hourly(x, np.where(n, np.maximum(1, reports), 0)),
            "national_zero": hourly(x, slots),
            "national_carry": hourly(pd.Series(x).where(national).ffill().to_numpy(), slots),
            "numeric": reports, "absent": n - sums(seen),
            "null": sums(bad), "gap": slots - n,
        })
        hours.index = loc
        counts = hours.iloc[:, 5:]
        hours = hours.groupby(level=0).mean().reindex(UTC).ffill()
        for row in group.itertuples():
            h = pd.date_range(pd.Timestamp(row.onset_local) - pd.Timedelta(hours=24), periods=97, freq="h")
            assert len(loc[loc.isin(h)].unique()) == 97
            a = hours.loc[h]
            assert a[["numeric", "absent", "null", "gap"]].sum(axis=1).eq(4).all()
            d = {"window_id": row.Index, "k0": a.baseline.iloc[24]}
            for col in hours.columns[:5]:
                d[col + "_peak"] = a[col].max()
                d[col + "_dose"] = a[col].iloc[24:].max()
            for tag, span in [("full", h), ("onset", h[22:26])]:
                b = counts[loc.isin(span)]
                d[tag+"_slots"] = len(b)*4
                assert tag != "onset" or len(b) == 4
                for col in hours.columns[5:]:
                    d[tag + "_" + col] = int(b[col].sum())
                d[tag + "_hours_numeric"] = int((b.numeric > 0).sum())
            pieces.append(d)
    return pd.DataFrame(pieces).set_index("window_id").sort_index()


def estimate(w, policy, dose, keep):
    o = w.role.eq("outage")
    mask = keep & ~o
    events = w.loc[mask, "event_id"].unique()
    d = dict(policy=policy, control_events=len(events), controls=int(mask.sum()),
             outages=int(o.sum()), events=w.event_id.nunique())
    s = pd.DataFrame(dict(O=w.Y*o, E=w.E*o, P=w.Y*mask, Q=w.E*mask, N=dose*o))
    by = s.groupby(w.event_id, sort=True).sum()
    d.update(by.sum().to_dict())
    if not d["Q"]:
        return d
    g = len(by)
    draws = np.random.default_rng(REF["seeds"]["main"]).integers(g, size=(2000, g))
    O, E, P, Q, N = np.vstack([by.sum(), by.to_numpy()[draws].sum(1)]).T
    with np.errstate(divide="ignore", invalid="ignore"):
        rho = P / Q
        for name, values in [("SR", O / E / rho), ("A", 1e5*(O-E*rho)/N)]:
            boot = values[1:]
            good = boot[np.isfinite(boot)]
            d[name] = values[0]
            d[name+"_finite"] = len(good)
            if len(good):
                d[name+"_lo"], d[name+"_hi"] = np.percentile(good, [2.5, 97.5])
    return d


def main():
    w = pd.read_csv(C1 / "windows.csv").set_index("window_id")
    e = pd.read_csv(C1 / "windows-expected.csv").set_index("window_id")
    for key in ["event_id", "fips", "role", "onset_local"]:
        assert w[key].equals(e[key])
    w["E"] = e["E_L_k-2_+1"].clip(lower=0.01)
    y = pd.read_parquet(ROWS, columns=["fips", "hour"]).groupby(["fips", "hour"]).size()
    w["Y"] = [sum(y.get((r.fips, pd.Timestamp(r.onset_local)+pd.Timedelta(hours=j)), 0)
                  for j in range(-2, 2)) for r in w.itertuples()]
    m = pd.read_csv(MCC)
    m["fips"] = pd.to_numeric(m.County_FIPS, errors="coerce")
    w["customers"] = w.fips.map(m.drop_duplicates("fips", keep="last").set_index("fips").Customers)
    w = w.join(exposure(w))
    assert (w.customers > 0).all()
    for x, ref in [(w.k0, w.customers_out_k0), (w.baseline_dose, w.peak_customers_out_k0_72),
                   (w.baseline_peak/w.customers, w["peak_frac_out_k-24_72"])]:
        np.testing.assert_allclose(x, ref, rtol=1e-7)
    results = []
    for policy in ["baseline", "county_carry4", "reported_mean", "national_zero", "national_carry"]:
        keep = w[policy+"_peak"] < .01*w.customers
        w["keep_"+policy] = keep
        results.append(estimate(w, policy, w[policy+"_dose"], keep))
    base = results[0]
    h = REF["headline"]
    assert (base["events"], base["outages"], base["controls"]) == (26, 62, 222)
    for key, field in zip("OEPQN", ["outage_O", "outage_E", "placebo_O", "placebo_E", "customers_out"]):
        np.testing.assert_allclose(base[key], h[field], rtol=1e-12)
    for key, field in [("SR", "SR"), ("A", "A_per_100k")]:
        np.testing.assert_allclose([base[key+s] for s in ("", "_lo", "_hi")],
                                   [h[field]["est"], *h[field]["ci95"]], rtol=1e-12)
    for policy, keep in {
        "no_national_gap": w.full_gap.eq(0), "no_null": w.full_null.eq(0),
        "any_numeric": w.onset_numeric.gt(0), "each_hour_numeric": w.onset_hours_numeric.eq(4),
        "all_16_numeric": w.onset_numeric.eq(16), "all_full_numeric": w.full_numeric.eq(w.full_slots),
    }.items():
        w["keep_"+policy] = keep
        results.append(estimate(w, policy, w.baseline_dose, keep))
    for d in results.copy():
        if not 0 < d["control_events"] < 26:
            continue
        # Identify retained controls from the same rule for common support.
        policy = d["policy"]
        keep = w["keep_"+policy]
        sub = w[w.event_id.isin(w.loc[keep & w.role.eq("placebo"), "event_id"])]
        dose = policy+"_dose" if policy+"_dose" in w else "baseline_dose"
        results.append(estimate(sub, policy+"_paired", sub[dose], keep.loc[sub.index]))
    res = pd.DataFrame(results)
    print(res.round(6).to_string(index=False))
    res.to_csv(OUT / "effects.csv", index=False)
    w.to_csv(OUT / "audit.csv")
    paths = [RAW, MCC, ROWS, C1/"windows.csv", C1/"windows-expected.csv", C1/"results.json"]
    manifest = {"python": sys.version, "pandas": pd.__version__, "numpy": np.__version__,
                "pyarrow": pa.__version__, "sha256": {str(p.relative_to(EXP.parents[1])): digest(p) for p in paths}}
    (OUT/"inputs.json").write_text(json.dumps(manifest, indent=2)+"\n")


if __name__ == "__main__":
    main()
