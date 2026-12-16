"""CONFIRM-v2 C2 task 5: sealed set S.

S = for every C2-confirm outage onset (onsets.csv) and every C2-confirm-control onset (controls.csv), the naive local
hours from onset -24 h to onset +72 h (both ends inclusive, hour starts). One row per onset:
  fips, source, start_local, end_local, reason
-> derived/confirm-v2/C2/sealed-intervals.csv, its sha256 (sealed-intervals.csv.sha256) and seal.json.
From here on no code reads elevator calls inside S (v2_c2_calls drops them before aggregation). Reads no elevator row.
"""
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v2_c2_common import C2D, EXP, SEALED, sha_file, utcnow  # noqa: E402

FMT = "%Y-%m-%dT%H:%M:%S"


def main():
    if os.path.exists(SEALED):
        raise SystemExit(f"{SEALED} exists; S is defined once")
    on = pd.read_csv(os.path.join(C2D, "onsets.csv"), parse_dates=["onset_local"])
    ct = pd.read_csv(os.path.join(C2D, "controls.csv"), parse_dates=["onset_local"])
    rows = []
    for df, role, what in ((on, "C2-confirm", "outage onset"), (ct, "C2-confirm-control", "control onset")):
        for r in df[df.role == role].itertuples():
            rows.append({"fips": int(r.fips), "source": r.source,
                         "start_local": (r.onset_local - pd.Timedelta(hours=24)).strftime(FMT),
                         "end_local": (r.onset_local + pd.Timedelta(hours=72)).strftime(FMT),
                         "reason": f"{role} {what} {r.onset_local.strftime(FMT)} local; hours -24..+72 inclusive"})
    s = pd.DataFrame(rows).sort_values(["source", "fips", "start_local"]).reset_index(drop=True)
    s.to_csv(SEALED, index=False)
    h = sha_file(SEALED)
    open(SEALED + ".sha256", "w").write(h + "  sealed-intervals.csv\n")
    meta = {"label": "CONFIRM-v2 C2 sealed set S", "created_utc": utcnow(), "file": os.path.relpath(SEALED, EXP),
            "sha256": h, "intervals": int(len(s)),
            "by_source_reason": s.assign(kind=s.reason.str.split(" ").str[0]).groupby(["source", "kind"]).size()
            .reset_index().astype(str).values.tolist(),
            "sealed_hours_total": int(len(s) * 97),
            "inputs": {"onsets.csv": sha_file(os.path.join(C2D, "onsets.csv")),
                       "controls.csv": sha_file(os.path.join(C2D, "controls.csv"))},
            "rule": "no code counts, tabulates, prints or plots CAD elevator calls in any (fips, local hour) of S"}
    json.dump(meta, open(os.path.join(C2D, "seal.json"), "w"), indent=1)
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
