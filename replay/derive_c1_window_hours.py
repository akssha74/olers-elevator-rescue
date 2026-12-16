"""Extract the compact C1 replay inputs from the original (unshipped) 2019 panel files.

This is a BUILD-SIDE step. It needs pandas and pyarrow and the original study tree, so it cannot be run from the
evidence supplement alone. It writes two small CSV tables and a provenance record next to this script (directory
``derived/``). ``build_evidence_package.py`` ships them as ``replay/inputs/*`` and ``replay/olers_replay.py`` reads them.

What it extracts (read-only on every study file):

  c1_window_hours_2019.csv   one row per (C1 window, hour k = -24..+72 around the recorded onset):
                             y    = AID-filtered type-353 count in the window county's local hour, counted exactly as
                                    confirm.b2_y does from experiments/scratch/nfirs/rows_353.parquet (the table the
                                    frozen unseal step read);
                             muL  = frozen learned expectation for that county-hour, from the 2019 prediction panel
                                    (experiments/scratch/confirm-v2/C1/panel_2019/predictions.parquet); empty = not finite.
  c1_window_shift7d_2019.csv the same for hours k = -2..+1 with the onset moved 168 h earlier (secondary measure 1), plus
                             nonout = 1 when the county had no outage exposure in that hour (exposure.parquet).

The window list, county order and local-hour indices are those of the frozen C1 tables (windows.csv and
predictions-2019-index.json). Nothing here estimates anything.

Inside the evidence supplement this file is documentation of how replay/inputs were produced: it cannot be run there
because two of its sources (the 2019 prediction and exposure panels) are not shipped. The counts (column y) could be
re-extracted by anyone with pandas and pyarrow from the shipped rows_353.parquet using the few lines marked "outcome counts"
below.

Usage:  <python with pandas+pyarrow> derive_c1_window_hours.py [--study STUDY_ROOT]
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
OUT = HERE / "derived"
KS = np.arange(-24, 73)
K4 = np.arange(-2, 2)
SHIFT = -168

SRC = {
    "windows": "experiments/derived/confirm-v2/C1/windows.csv",
    "index": "experiments/derived/confirm-v2/C1/predictions-2019-index.json",
    "rows353": "experiments/scratch/nfirs/rows_353.parquet",
    "predictions": "experiments/scratch/confirm-v2/C1/panel_2019/predictions.parquet",
    "exposure": "experiments/scratch/confirm-v2/C1/panel_2019/exposure.parquet",
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
    return h.hexdigest()


def num(x):
    return "" if not np.isfinite(x) else repr(float(x))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--study", type=Path, default=HERE.parents[2], help="study root (default: inferred from this file)")
    a = ap.parse_args()
    study = a.study.resolve()
    src = {k: study / v for k, v in SRC.items()}
    for k, p in src.items():
        if not p.is_file():
            sys.exit(f"missing source ({k}): {p}")

    idx = json.loads(src["index"].read_text())
    fl = [int(f) for f in idx["counties"]]
    nh = int(idx["hours_per_county"])
    assert idx["first_local_hour"] == "2019-01-01 00:00:00" and nh == 8928
    cix = {f: i for i, f in enumerate(fl)}
    w = pd.read_csv(src["windows"])
    assert (w.window_id.values == np.arange(len(w))).all()
    assert w.fips.isin(cix).all()

    # outcome counts: confirm.b2_y on the assigned rows (dropna on fips/hour, group by county and local hour)
    rows = pq.read_table(src["rows353"], columns=["fips", "hour"]).to_pandas().dropna(subset=["fips", "hour"])
    hours = pd.date_range("2019-01-01 00:00", periods=nh, freq="h")
    cnt = rows.assign(fips=rows.fips.astype(int)).groupby(["fips", "hour"]).size()
    y = np.zeros((len(fl), nh))
    for f, g in cnt.groupby(level=0):
        if f not in cix:
            continue
        s = g.droplevel(0)
        j = hours.get_indexer(s.index)
        ok = j >= 0
        y[cix[f], j[ok]] = s.values[ok]

    pred = pq.read_table(src["predictions"], columns=["muL"]).to_pandas()
    assert len(pred) == nh * len(fl)
    mu = pred.muL.values.reshape(len(fl), nh).astype(np.float64)
    ex = pq.read_table(src["exposure"], columns=["fips", "hour", "nonout"]).to_pandas()
    assert (ex.fips.values.reshape(len(fl), nh)[:, 0] == np.array(fl)).all()
    assert pd.Timestamp(ex.hour.iloc[0]) == hours[0]
    nonout = ex.nonout.values.reshape(len(fl), nh)

    OUT.mkdir(exist_ok=True)
    main_csv, shift_csv = OUT / "c1_window_hours_2019.csv", OUT / "c1_window_shift7d_2019.csv"
    with open(main_csv, "w", newline="\n") as f:
        f.write("window_id,k,y,muL\n")
        for r in w.itertuples():
            ci, t0 = cix[r.fips], int(r.t0_local_hour_index_from_2019_01_01)
            assert t0 + KS[0] >= 0 and t0 + KS[-1] < nh
            for k in KS:
                f.write(f"{r.window_id},{k},{int(y[ci, t0 + k])},{num(mu[ci, t0 + k])}\n")
    with open(shift_csv, "w", newline="\n") as f:
        f.write("window_id,k,y,muL,nonout\n")
        for r in w.itertuples():
            ci, t0 = cix[r.fips], int(r.t0_local_hour_index_from_2019_01_01) + SHIFT
            assert t0 + K4[0] >= 0
            for k in K4:
                f.write(f"{r.window_id},{k},{int(y[ci, t0 + k])},{num(mu[ci, t0 + k])},{int(bool(nonout[ci, t0 + k]))}\n")

    prov = {
        "what": "Compact C1 replay inputs extracted from unshipped 2019 panel files; see derive_c1_window_hours.py",
        "sources_sha256": {SRC[k]: sha256(p) for k, p in src.items()},
        "outputs": {p.name: {"sha256": sha256(p), "rows": sum(1 for _ in open(p)) - 1}
                    for p in (main_csv, shift_csv)},
        "derive_script_sha256": sha256(Path(__file__)),
        "windows": int(len(w)), "hours_per_window": int(len(KS)), "shift_hours": SHIFT,
        "software": {"python": sys.version.split()[0], "numpy": np.__version__, "pandas": pd.__version__,
                     "pyarrow": pyarrow.__version__},
        "notes": ["y counts every assigned type-353 row (AID-filtered upstream) per county and local hour; hours without "
                  "rows are 0. muL is the float32 prediction written as its float64 value (repr); empty = not finite.",
                  "Row counts: 284 windows x 97 hours; 284 windows x 4 shifted hours."],
    }
    (OUT / "c1_window_inputs.provenance.json").write_text(json.dumps(prov, indent=1, sort_keys=True) + "\n")
    print(json.dumps(prov["outputs"], indent=1))


if __name__ == "__main__":
    main()
