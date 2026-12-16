"""CONFIRM-v2 block C2 (city dispatch, CAD): shared paths, source definitions, Socrata client, access log.

Seal rule (confirmatory-preregistration-v2.md, block C2): no code counts, tabulates, prints or plots CAD elevator
calls in any hour of the sealed set S (derived/confirm-v2/C2/sealed-intervals.csv). Before S exists, no code counts
elevator calls by date. Downloading and hashing raw rows, overall label lists and monthly ALL-call totals (all call
types together) are allowed. Readers of elevator rows must go through `elevator_calls(..., seal=...)`, which drops
calls inside S before any aggregation.
"""
import gzip
import hashlib
import json
import os
import sys
import time

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import DERIVED, EXP, LOGS, RAW, SCR  # noqa: E402

C2D = os.path.join(DERIVED, "confirm-v2", "C2")
C2S = os.path.join(SCR, "confirm-v2", "C2")
CADRAW = os.path.join(RAW, "cad")
ACCESS = os.path.join(LOGS, "outcome-access.jsonl")
SOURCES_JSON = os.path.join(C2D, "cad-sources.json")
SEALED = os.path.join(C2D, "sealed-intervals.csv")
PURPOSE = "CONFIRM-v2 C2 prep: snapshot of elevator-label rows (no window statistics)"
for d in (C2D, C2S, CADRAW):
    os.makedirs(d, exist_ok=True)

# key -> Socrata source. ts: call timestamp (floating local wall clock); iid: incident id used for dedupe.
SOURCES = {
    "montgomery": {"id": "v68m-9rt9", "host": "data.montgomerycountymd.gov", "ts": "date",
                   "where": "(call_type_description like '%ELEVATOR%' OR call_type_description like '%ESCALATOR%') "
                            "AND call_type_description != 'ELEVATED STRUCTURE FIRE'",
                   "select": ["incident_number", "date", "time", "call_type_description", "fire_station_number",
                              "location"],
                   "iid": "incident_number", "label": "call_type_description", "tz": "America/New_York",
                   "fips": [24031], "city": "Montgomery County MD (MCFRS, county-wide)"},
    "seattle": {"id": "kzjm-xkqj", "host": "data.seattle.gov", "ts": "datetime",
                "where": "type = 'Rescue Elevator'",
                "select": ["incident_number", "datetime", "type", "latitude", "longitude"],
                "iid": "incident_number", "label": "type", "tz": "America/Los_Angeles", "fips": [53033],
                "city": "Seattle WA"},
    "sf": {"id": "nuek-vuh3", "host": "data.sf.gov", "ts": "received_dttm",
           "where": "call_type = 'Elevator / Escalator Rescue'",
           "select": ["call_number", "incident_number", "received_dttm", "call_type", "zipcode_of_incident"],
           "iid": "call_number", "label": "call_type", "tz": "America/Los_Angeles", "fips": [6075],
           "city": "San Francisco CA (city and county)"},
    "nyc": {"id": "8m42-w767", "host": "data.cityofnewyork.us", "ts": "incident_datetime",
            "where": "incident_classification in ('Elevator Emergency - Occupied', 'Elevator Emergency - Unoccupied', "
                     "'Elevator Emergency - Undefined')",
            "select": ["starfire_incident_id", "incident_datetime", "incident_borough", "incident_classification"],
            "iid": "starfire_incident_id", "label": "incident_classification", "tz": "America/New_York",
            "fips": [36005, 36047, 36061, 36081, 36085], "city": "New York City NY (five boroughs)",
            "monthly_group": ["incident_borough"]},
    "cincinnati": {"id": "vnsz-a3wp", "host": "data.cincinnati-oh.gov", "ts": "create_time_incident",
                   "where": "incident_type_id like '%STUCK%' OR incident_type_id like '%TRAP%56%' OR "
                            "incident_type_id like '%INVEST%56%' OR incident_type_id like '%REF - 56%' OR "
                            "incident_type_id like '%INFOF%56%'",
                   "select": ["event_number", "create_time_incident", "incident_type_id", "incident_type_desc",
                              "latitude_x", "longitude_x"],
                   "iid": "event_number", "label": "incident_type_id", "tz": "America/New_York", "fips": [39061],
                   "city": "Cincinnati OH"},
    "ramsey": {"id": "khr9-xwfu", "host": "data.ramseycountymn.gov", "ts": "response_date",
               "where": "problem = 'ELV - Elevator Rescue' AND agency_type = 'Medical/Fire'",
               "select": ["master_incident_number", "response_date", "jurisdiction", "city", "problem",
                          "agency_type"],
               "iid": "master_incident_number", "label": "problem", "tz": "America/Chicago", "fips": [27123],
               "city": "Ramsey County MN (ECC fire/EMS)", "monthly_group": ["agency_type"]},
    "everett": {"id": "w35j-83t3", "host": "data.everettwa.gov", "ts": "startdatetime",
                "where": "finalcalltype = 'ELEV'",
                "select": ["incidentnumber", "callid", "startdatetime", "finalcalltype", "calllocationfiredepartment",
                           "respondingfiredepartment"],
                "iid": "incidentnumber", "label": "finalcalltype", "tz": "America/Los_Angeles", "fips": [53061],
                "city": "Everett WA"},
}
FIPS_SOURCE = {f: k for k, s in SOURCES.items() for f in s["fips"]}
TZ = {f: SOURCES[k]["tz"] for f, k in FIPS_SOURCE.items()}
NYC_BORO = {"1 - Manhattan": 36061, "2 - Bronx": 36005, "3 - Brooklyn": 36047, "4 - Queens": 36081,
            "5 - Richmond / Staten Island": 36085}


def utcnow():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def get_json(url, params=None, timeout=300, tries=7):
    import requests
    for k in range(tries):
        try:
            r = requests.get(url, params=params, timeout=timeout,
                             headers={"User-Agent": "paper-activities research (no token)", "Accept": "application/json"})
            if r.status_code == 200:
                return r.json()
            log("HTTP", r.status_code, url, str(params)[:300], r.text[:300])
            if r.status_code in (400, 404):
                raise RuntimeError(f"HTTP {r.status_code}: {r.text[:500]}")
        except RuntimeError:
            raise
        except Exception as e:  # noqa: BLE001
            log("error", type(e).__name__, str(e)[:200])
        time.sleep(min(240, 10 * 2 ** k))
    raise RuntimeError(f"failed: {url} {params}")


def resource_url(key):
    s = SOURCES[key]
    return f"https://{s['host']}/resource/{s['id']}.json"


def log_access(key, kind, url, query, rows, sha256=None, pages=None, secs=None, file=None, note=None):
    t = utcnow()
    rec = {"layer": f"CAD:{SOURCES[key]['id']}", "source": f"CAD:{SOURCES[key]['id']}", "kind": kind, "url": url,
           "query": query, "where": query.get("$where") if isinstance(query, dict) else None, "rows": rows,
           "pages": pages, "secs": secs, "sha256": sha256, "file": file,
           "purpose": PURPOSE + (f"; {note}" if note else ""), "ts": t, "t_utc": t}
    with open(ACCESS, "a") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def update_sources(key, patch):
    d = json.load(open(SOURCES_JSON)) if os.path.exists(SOURCES_JSON) else {}
    d.setdefault(key, {}).update(patch)
    tmp = SOURCES_JSON + ".part"
    json.dump(d, open(tmp, "w"), indent=1, default=str)
    os.replace(tmp, SOURCES_JSON)


def load_sources():
    return json.load(open(SOURCES_JSON))


def raw_rows(key):
    """Raw elevator-label snapshot rows (all columns as text). Reading is allowed; aggregation is not (see module doc)."""
    p = load_sources()[key]["rows_file"]
    with gzip.open(os.path.join(EXP, p), "rt") as f:
        return pd.read_csv(f, dtype=str, keep_default_na=False)
