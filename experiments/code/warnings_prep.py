"""NWS VTEC warnings (Zenodo 10.5281/zenodo.18472460, NWS_WARNINGS_COMBINED_data_Updated.csv, CC BY 4.0):
keep significance W (warnings) with a county (C) or zone (Z) UGC, issued 2021-12-01 .. 2025-01-05 (UTC)."""
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import SCR, dump  # noqa: E402

if __name__ == "__main__":
    parts = []
    stats = {"rows_read": 0}
    for ch in pd.read_csv(os.path.join(SCR, "nws_warnings.csv"), usecols=["ISSUED", "EXPIRED", "PHENOM", "GTYPE", "SIG", "NWS_UGC", "STATUS"],
                          dtype=str, chunksize=2_000_000):
        stats["rows_read"] += len(ch)
        ch = ch[(ch.SIG == "W") & ch.NWS_UGC.notna() & (ch.NWS_UGC.str.len() == 6)]
        ch = ch[ch.ISSUED.str[:4].isin(["2021", "2022", "2023", "2024", "2025"])]
        parts.append(ch)
    w = pd.concat(parts, ignore_index=True)
    w["ISSUED"] = pd.to_datetime(w.ISSUED)
    w["EXPIRED"] = pd.to_datetime(w.EXPIRED)
    w = w[(w.ISSUED >= "2021-12-01") & (w.ISSUED <= "2025-01-05")]
    w.to_parquet(os.path.join(SCR, "warnings_W.parquet"), index=False)
    stats.update({"rows_kept": int(len(w)), "gtype": w.GTYPE.value_counts().to_dict(),
                  "ugc_kind": w.NWS_UGC.str[2].value_counts().to_dict(), "top_phenom": w.PHENOM.value_counts().head(15).to_dict()})
    dump(stats, "warnings-summary.json")
    print(json.dumps(stats, indent=1))
