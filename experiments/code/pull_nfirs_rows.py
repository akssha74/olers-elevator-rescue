"""Pull incident-level NFIRS rows for the outcome codes (353 elevator rescue; 424 CO incident) with geocoded points.

353: 2019-2024 (instrument training, validation, execution-validity check, analysis windows).
424: 2021-2024 (CO arm 2022-2024 plus trailing baseline history).
The 2025 layer is never queried (nfirs._guard raises).
"""
import gzip
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nfirs  # noqa: E402

RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "raw", "nfirs")
os.makedirs(RAW, exist_ok=True)
FIELDS = "INCIDENT_KEY,STATE,FDID,INC_DATE,INC_TYPE,AID,ALARM,ZIP5,PROP_USE,Status,Score"
JOBS = [("353", y) for y in range(2019, 2025)] + [("424", y) for y in range(2021, 2025)]


def job(a):
    code, year = a
    path = os.path.join(RAW, f"nfirs_{code}_{year}.jsonl.gz")
    if os.path.exists(path):
        return a, "exists"
    rows = nfirs.rows(year, f"INC_TYPE='{code}'", FIELDS,
                      purpose=f"pilot outcome rows: all INC_TYPE {code} incidents {year} with geocoded point")
    tmp = path + ".tmp"
    with gzip.open(tmp, "wt") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    os.replace(tmp, path)
    return a, len(rows)


if __name__ == "__main__":
    jobs = [j for j in JOBS if not sys.argv[1:] or j[0] in sys.argv[1:]]
    with ThreadPoolExecutor(4) as ex:
        for a, n in ex.map(job, jobs):
            print(a, n, flush=True)
