"""CONFIRM-v2 C2 task 1: dated snapshots of the CAD elevator-label rows and monthly ALL-call totals.

usage: v2_c2_snapshot.py SOURCE [SOURCE ...]     (keys of v2_c2_common.SOURCES)

Per source:
  metadata  /api/views/<id>.json (name, rowsUpdatedAt, columns)
  rows      every row matching the source's elevator-label $where, minimal $select, paged with $order=:id,
            $limit/$offset (50,000) -> raw/cad/<source>/elev_rows_<UTC date>.csv.gz (no aggregation of any kind)
  monthly   $select=date_trunc_ym(<ts>), count(*) $group over ALL rows (all call types together; NYC also by borough,
            Ramsey also by agency_type) -> raw/cad/<source>/monthly_all_<UTC date>.json.gz
  span      overall min/max of <ts> over ALL rows (coverage metadata)
Each query is one line in logs/outcome-access.jsonl; files, sha256 and access times go to
derived/confirm-v2/C2/cad-sources.json. Nothing here counts elevator rows by date.
"""
import csv
import gzip
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v2_c2_common import (CADRAW, EXP, SOURCES, get_json, log, log_access, resource_url, sha_file,  # noqa: E402
                          update_sources, utcnow)

PAGE = 50000


def flat(v):
    if isinstance(v, dict):
        if "coordinates" in v:
            return v["coordinates"]
        return json.dumps(v)
    return v


def snapshot_rows(key, day):
    s = SOURCES[key]
    url = resource_url(key)
    d = os.path.join(CADRAW, key)
    os.makedirs(d, exist_ok=True)
    out = os.path.join(d, f"elev_rows_{day}.csv.gz")
    cols = list(s["select"])
    hdr = []
    for c in cols:
        hdr += [c + "_lon", c + "_lat"] if c == "location" else [c]
    t0, started, n, pages, off = time.time(), utcnow(), 0, 0, 0
    tmp = out + ".part"
    with gzip.open(tmp, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(hdr)
        while True:
            q = {"$select": ",".join(cols), "$where": s["where"], "$order": ":id", "$limit": PAGE, "$offset": off}
            rows = get_json(url, q)
            pages += 1
            for r in rows:
                line = []
                for c in cols:
                    v = flat(r.get(c, ""))
                    if c == "location":
                        line += list(v) if isinstance(v, list) else ["", ""]
                    else:
                        line.append(v)
                w.writerow(line)
            n += len(rows)
            log(key, "page", pages, "rows so far", n)
            if len(rows) < PAGE:
                break
            off += PAGE
            time.sleep(1)
    os.replace(tmp, out)
    h = sha_file(out)
    q = {"$select": ",".join(cols), "$where": s["where"], "$order": ":id", "$limit": PAGE, "$offset": "0.."}
    log_access(key, "rows", url, q, n, sha256=h, pages=pages, secs=round(time.time() - t0, 1),
               file=os.path.relpath(out, EXP))
    update_sources(key, {"rows_file": os.path.relpath(out, EXP), "rows_sha256": h, "rows_n": n, "rows_pages": pages,
                         "rows_query": q, "rows_access_started_utc": started, "rows_access_completed_utc": utcnow(),
                         "rows_columns": hdr})
    log(key, "rows done", n, h)


def snapshot_monthly(key, day):
    s = SOURCES[key]
    url = resource_url(key)
    grp = ["ym"] + s.get("monthly_group", [])
    sel = f"date_trunc_ym({s['ts']}) as ym, " + "".join(g + ", " for g in s.get("monthly_group", [])) + "count(*) as n"
    q = {"$select": sel, "$group": ",".join(grp), "$order": ",".join(grp), "$limit": 50000}
    t0, started = time.time(), utcnow()
    rows = get_json(url, q, timeout=600)
    out = os.path.join(CADRAW, key, f"monthly_all_{day}.json.gz")
    with gzip.open(out, "wt") as f:
        json.dump(rows, f)
    h = sha_file(out)
    log_access(key, "stats", url, q, len(rows), sha256=h, secs=round(time.time() - t0, 1),
               file=os.path.relpath(out, EXP),
               note="this query: monthly ALL-call row totals (all call types together) for completeness checks")
    span_q = {"$select": f"min({s['ts']}) as first, max({s['ts']}) as last, count(*) as rows_all"}
    span = get_json(url, span_q, timeout=600)
    log_access(key, "stats", url, span_q, len(span), secs=None,
               note="this query: overall first/last timestamp and overall row count of ALL rows (coverage metadata)")
    update_sources(key, {"monthly_all_file": os.path.relpath(out, EXP), "monthly_all_sha256": h,
                         "monthly_all_query": q, "monthly_all_access_utc": started, "monthly_all_unit":
                         "rows (all call types)", "span_all_rows": span[0] if span else None,
                         "span_query": span_q, "span_access_utc": utcnow()})
    log(key, "monthly done", len(rows), "months/groups", span)


def metadata(key):
    s = SOURCES[key]
    url = f"https://{s['host']}/api/views/{s['id']}.json"
    m = get_json(url)
    log_access(key, "metadata", url, {}, 0, note="this query: dataset metadata (columns, rowsUpdatedAt; no records)")
    update_sources(key, {"socrata_id": s["id"], "host": s["host"], "name": m.get("name"),
                         "rowsUpdatedAt": m.get("rowsUpdatedAt"), "metadata_access_utc": utcnow(),
                         "columns": [c["fieldName"] for c in m.get("columns", [])], "ts_field": s["ts"],
                         "tz": s["tz"], "fips": s["fips"], "city": s["city"], "label_where": s["where"],
                         "resource_url": resource_url(key), "licence_note": "public portal, no token, no account"})


def main():
    day = time.strftime("%Y%m%d", time.gmtime())
    for key in sys.argv[1:]:
        log("source", key)
        metadata(key)
        snapshot_rows(key, day)
        snapshot_monthly(key, day)


if __name__ == "__main__":
    main()
