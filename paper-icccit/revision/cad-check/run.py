"""Post hoc dispatch sensitivity; run with -B from the study environment."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
EXP = OUT.parents[2] / "experiments"
C2 = EXP / "derived/confirm-v2/C2"
sys.path.insert(0, str(OUT.parent / "missing-other-blocks"))
import replay  # noqa: E402

A = replay.C2A


def exposures(on):
    meta = pd.read_csv(C2 / "onsets.csv", parse_dates=["onset_local", "onset_utc"])
    keys = ["source", "fips", "onset_local", "role"]
    audit = on.merge(meta[keys + ["onset_utc", "peak_0_24"]], on=keys,
                     how="left", validate="1:1")
    rows = []
    for year, group in audit.groupby(audit.onset_utc.dt.year):
        counties = set(group.fips)
        root = EXP / "scratch"
        if year == 2025:
            root /= "exploratory"
        folder = root / "eaglei_hourly"
        path = folder / f"eaglei_hourly_{year}.parquet"
        if path.exists():
            h = pd.read_parquet(path, filters=[("fips", "in", sorted(counties))])
            gaps = pd.to_datetime(json.loads((folder / f"gaps_{year}.json").read_text())["gaps"])
            hours = pd.date_range(f"{year}-01-01", f"{year}-12-31 23:00", freq="h")
            hourly = h.pivot(index="hour", columns="fips", values="out").reindex(hours).fillna(0)
            hourly.loc[gaps] = np.nan
            hourly = hourly.ffill()
        else:
            cat = replay.concat_years([replay.read_year_raw(year, counties)], counties)
            hourly = pd.DataFrame({f: replay.county_utc_hourly(cat, i).baseline
                                   for i, f in enumerate(sorted(counties))})
        for r in group.itertuples():
            values = hourly.loc[pd.date_range(r.onset_utc, periods=25, freq="h"), r.fips]
            np.testing.assert_allclose(values.max(), r.peak_0_24, rtol=1e-6)
            rows.append([r.Index, *values.iloc[:8]])
    cols = [f"h{k}" for k in range(8)]
    audit = audit.join(pd.DataFrame(rows, columns=["index", *cols]).set_index("index"))
    if not np.isfinite(audit[cols]).all().all() or audit[cols[:4]].min().min() < 5000:
        raise ValueError("Incomplete or inconsistent baseline exposures")
    return audit


def main():
    ref = json.loads((C2 / "results.json").read_text())
    hourly = pd.read_csv(C2 / "confirm-hourly.csv", parse_dates=["onset_local"])
    on, ct = A.split_units(A.unit_sums(hourly))
    results = []

    def evaluate(label, outages, controls):
        stats = A.stats(outages, controls, ref["seed"], nb=2000, bca=False)
        row = {"scenario": label}
        for key in ("outage_onsets", "outage_clusters", "controls", "sum_D", "outage_O", "outage_E"):
            row[key] = stats[key]
            if label == "baseline":
                np.testing.assert_allclose(row[key], ref["primary"][key], rtol=1e-12)
        for key, short in [("A_CAD_per_100k", "A"), ("SR_CAD", "SR")]:
            metric = stats[key]
            row[short], (row[short+"_lo"], row[short+"_hi"]) = metric["est"], metric["ci95"]
            row[short+"_nonfinite"] = (~np.isfinite(stats["_boot"][short])).sum()
            if label == "baseline":
                for field in ("est", "ci95"):
                    np.testing.assert_allclose(metric[field], ref["primary"][key][field], rtol=1e-12)
        results.append(row)

    evaluate("baseline", on, ct)
    audit = exposures(on)
    for count, duration in [(10000, 4), (5000, 8), (10000, 8)]:
        label = f"{count}_{duration}h"
        audit[label] = audit[[f"h{k}" for k in range(duration)]].ge(count).all(axis=1)
        evaluate(label, on.loc[audit[label]], ct)
    for source in sorted(set(on.source) | set(ct.source)):
        evaluate("omit_" + source, on[on.source != source], ct[ct.source != source])
    audit.to_csv(OUT / "exposures.csv", index=False)
    pd.DataFrame(results).to_csv(OUT / "results.csv", index=False)


if __name__ == "__main__":
    main()
