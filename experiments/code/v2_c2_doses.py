"""CONFIRM-v2 C2: attributed dose shares s (dispatch-area population / county population), Census 2020.

Table: 2020 Census Redistricting Data (Public Law 94-171), table P1 "Race", P1_001N = total population
(DECENNIALPL2020.P1), fetched from the data.census.gov table API without a key
(https://data.census.gov/api/access/data/table?id=DECENNIALPL2020.P1&g=<geo>); api.census.gov now redirects keyless
requests to missing_key.html. Raw responses -> raw/census/p1_2020/*.json (sha256 in dose-shares.json).

  Seattle city (place 5363000) / King 53033; Cincinnati city (3915000) / Hamilton 39061; Everett city (5322640) /
  Snohomish 53061 (each city lies wholly in its county). San Francisco, the NYC boroughs and Montgomery County MD: 1
  (the dispatch area is the whole county).
  Ramsey 27123: the ECC dispatches St. Paul FD and the suburban departments of fresh-sources-survey.md section 7
  (Roseville, Maplewood, White Bear Lake, North St. Paul, New Brighton, Little Canada, Vadnais Heights, Falcon
  Heights, Lake Johanna, SBM, Fair Ground, ECC FIRE). Numerator = the Ramsey County parts (county subdivisions,
  0600000US27123*) of the municipalities the crosswalk keeps (crosswalk.json ramsey.geography); not covered: the
  Ramsey parts of St. Anthony (St. Anthony FD, not an ECC jurisdiction), Spring Lake Park and Blaine (SBM rows of
  these Anoka-side cities are dropped by the crosswalk).
-> derived/confirm-v2/C2/dose-shares.json. Exposure only; no CAD row is read.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v2_c2_common import C2D, EXP, RAW, get_json, log, sha_file, utcnow  # noqa: E402

API = "https://data.census.gov/api/access/data/table"
TABLE = "DECENNIALPL2020.P1"
CRAW = os.path.join(RAW, "census", "p1_2020")
COUNTIES = {6075: "San Francisco County CA", 53033: "King County WA", 36005: "Bronx County NY",
            36047: "Kings County NY", 36061: "New York County NY", 36081: "Queens County NY",
            36085: "Richmond County NY", 39061: "Hamilton County OH", 24031: "Montgomery County MD",
            27123: "Ramsey County MN", 53061: "Snohomish County WA"}
PLACES = {53033: ("seattle", "Seattle city", "1600000US5363000"), 39061: ("cincinnati", "Cincinnati city", "1600000US3915000"),
          53061: ("everett", "Everett city", "1600000US5322640")}
WHOLE = {6075: "sf", 36005: "nyc", 36047: "nyc", 36061: "nyc", 36081: "nyc", 36085: "nyc", 24031: "montgomery"}
RAMSEY_MCD = "050XX00US27123$0600000"
# census county-subdivision name -> crosswalk city value (crosswalk.json ramsey.geography)
RAMSEY_KEPT = {"Arden Hills city": "Arden Hills", "Falcon Heights city": "Falcon Heights", "Gem Lake city": "Gem Lake",
               "Lauderdale city": "Lauderdale", "Little Canada city": "Little Canada", "Maplewood city": "Maplewood",
               "Mounds View city": "Mounds View", "New Brighton city": "New Brighton", "North Oaks city": "North Oaks",
               "North St. Paul city": "North St Paul", "Roseville city": "Roseville", "St. Paul city": "St Paul",
               "Shoreview city": "Shoreview", "Vadnais Heights city": "Vadnais Heights",
               "White Bear township": "White Bear Twp", "White Bear Lake city": "White Bear Lake"}
RAMSEY_NOT = {"St. Anthony city": "St. Anthony FD (Hennepin-side city; not an ECC jurisdiction, not in the crosswalk)",
              "Spring Lake Park city": "SBM FD; Spring Lake Park rows dropped by the crosswalk as Anoka-side",
              "Blaine city": "SBM FD; Blaine rows dropped by the crosswalk as Anoka-side"}


def fetch(name, g):
    os.makedirs(CRAW, exist_ok=True)
    url = f"{API}?id={TABLE}&g={g}"
    d = get_json(url)
    p = os.path.join(CRAW, f"{name}.json")
    json.dump(d, open(p, "w"))
    rows = d["response"]["data"]
    h = rows[0]
    out = [{"geo_id": r[h.index("GEO_ID")], "name": r[h.index("NAME")], "P1_001N": int(r[h.index("P1_001N")])}
           for r in rows[1:]]
    log(name, len(out), "rows")
    time.sleep(1)
    return out, {"url": url, "file": os.path.relpath(p, EXP), "sha256": sha_file(p), "access_utc": utcnow()}


def main():
    raw, pop = {}, {}
    for f in COUNTIES:
        r, meta = fetch(f"county_{f:05d}", f"0500000US{f:05d}")
        assert len(r) == 1 and r[0]["geo_id"] == f"0500000US{f:05d}", r
        pop[f] = r[0]
        raw[f"county_{f:05d}"] = meta
    places = {}
    for f, (key, nm, g) in PLACES.items():
        r, meta = fetch(f"place_{key}", g)
        assert len(r) == 1 and r[0]["geo_id"] == g, r
        places[f] = r[0]
        raw[f"place_{key}"] = meta
    mcd, meta = fetch("ramsey_county_subdivisions", RAMSEY_MCD)
    raw["ramsey_county_subdivisions"] = meta
    names = {m["name"].split(",")[0]: m for m in mcd}
    assert set(names) == set(RAMSEY_KEPT) | set(RAMSEY_NOT), sorted(set(names) ^ (set(RAMSEY_KEPT) | set(RAMSEY_NOT)))
    assert sum(m["P1_001N"] for m in mcd) == pop[27123]["P1_001N"]
    kept = {RAMSEY_KEPT[n]: names[n]["P1_001N"] for n in RAMSEY_KEPT}
    notc = {n: {"pop_in_ramsey": names[n]["P1_001N"], "why": w} for n, w in RAMSEY_NOT.items()}
    shares = {}
    for f, (key, nm, g) in PLACES.items():
        shares[str(f)] = {"source": key, "dispatch_area": nm, "dispatch_area_pop": places[f]["P1_001N"],
                          "county_pop": pop[f]["P1_001N"], "s": places[f]["P1_001N"] / pop[f]["P1_001N"],
                          "geo_ids": [g, f"0500000US{f:05d}"]}
    for f, key in WHOLE.items():
        shares[str(f)] = {"source": key, "dispatch_area": COUNTIES[f] + " (whole county)",
                          "dispatch_area_pop": pop[f]["P1_001N"], "county_pop": pop[f]["P1_001N"], "s": 1.0,
                          "geo_ids": [f"0500000US{f:05d}"]}
    num = sum(kept.values())
    shares["27123"] = {"source": "ramsey", "dispatch_area": "Ramsey County ECC fire/EMS: Ramsey County parts of the "
                       "crosswalk's kept municipalities", "dispatch_area_pop": num, "county_pop": pop[27123]["P1_001N"],
                       "s": num / pop[27123]["P1_001N"], "member_municipalities_pop": kept,
                       "not_covered": notc, "geo_ids": ["0600000US27123*", "0500000US27123"]}
    shares = {k: shares[k] for k in sorted(shares, key=int)}
    out = {"label": "CONFIRM-v2 C2 attributed dose shares s (Census 2020 P1 total population; exposure only)",
           "created_utc": utcnow(), "definition": " ".join(__doc__.split("->")[0].split()),
           "table": {"id": TABLE, "variable": "P1_001N (Total population)",
                     "title": "2020 Census Redistricting Data (Public Law 94-171), table P1 Race",
                     "api": API, "note": "api.census.gov redirects keyless requests to missing_key.html; the "
                                         "data.census.gov table API serves the same table without a key"},
           "D_rule": "D = peak county customers out (onsets.csv peak) x s", "shares": shares, "raw": raw}
    p = os.path.join(C2D, "dose-shares.json")
    json.dump(out, open(p, "w"), indent=1)
    log(json.dumps({k: round(v["s"], 5) for k, v in shares.items()}))
    log("dose-shares.json", sha_file(p))


if __name__ == "__main__":
    main()
