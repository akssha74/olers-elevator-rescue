"""CONFIRM-v2 C2 task 2: label crosswalk -> derived/confirm-v2/C2/crosswalk.json.

Built from the overall lists of distinct labels and geography values in the snapshots (sets only; no counts of any
kind). The executable rules are in v2_c2_calls.py; this file records them, applies them to each distinct label and
geography value, and hashes the rule code.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_c2_calls as X  # noqa: E402
from v2_c2_common import C2D, EXP, SOURCES, load_sources, log, raw_rows, sha_file, utcnow  # noqa: E402

DST_RULE = ("Timestamps are floating local wall-clock values (no offset). Counts use naive local hours. The repeated "
            "fall-back hour (01:00-01:59 local on the first Sunday of November) mixes two real hours and cannot be split, "
            "and the spring-forward hour (02:00-02:59 local on the second Sunday of March) does not exist: both are "
            "DROPPED (calls in them discarded; the hour is missing in O and E and in baseline means). Window and baseline "
            "arithmetic is in naive local hours, so 'same local hour of week' is the same wall-clock hour 7 days earlier.")
RULES = {
    "montgomery": {"primary": sorted(X.MONTGOMERY_PRIMARY), "secondary": {"elevator_alarm": sorted(X.MONTGOMERY_ALARM)},
                   "rule": "ELEVATOR MALFUNCTION* (incl. W/ SICK PERSON, -FIRE ROUTINE RESPONSE, ALS1 - ... SICK PERSON) "
                           "+ ESCALATOR ENTRAPMENT = primary; ELEVATOR ALARM* = named secondary 'elevator_alarm'; "
                           "ELEVATED STRUCTURE FIRE excluded at download",
                   "timestamp": "date (calendar date) + time (HH:MM:SS)",
                   "geography": "MCFRS dispatches county-wide: every row -> 24031 (location point kept, unused)"},
    "seattle": {"primary": ["Rescue Elevator"], "secondary": {},
                "rule": "type = 'Rescue Elevator' (the only elevator type)", "timestamp": "datetime",
                "geography": f"keep rows with non-blank, non-zero latitude/longitude inside the Seattle city polygon "
                             f"(Census 2023 cartographic boundary place {X.SEATTLE_GEOID}, cb_2023_53_place_500k) "
                             f"buffered by {X.SEATTLE_BUFFER_M:.0f} m (shoreline/pier geocodes) -> 53033; others dropped"},
    "sf": {"primary": ["Elevator / Escalator Rescue"], "secondary": {},
           "rule": "call_type = 'Elevator / Escalator Rescue'; rows are unit responses -> dedupe by call_number",
           "timestamp": "received_dttm (call received at 911)",
           "geography": "City and County of San Francisco -> 06075; every observed zipcode_of_incident is an SF ZIP "
                        "(no 94128/SFO rows), blanks kept"},
    "nyc": {"primary": sorted(X.NYC_PRIMARY), "secondary": {"unoccupied": sorted(X.NYC_UNOCC)},
            "rule": "Occupied + Undefined = primary; Unoccupied = named secondary / negative control only",
            "timestamp": "incident_datetime",
            "geography": "incident_borough -> county FIPS: " + json.dumps(X.NYC_BORO) + "; New York County (36061) "
                         "never enters (EAGLE-I does not observe Manhattan outages, filter d)"},
    "cincinnati": {"primary": "legacy 'STUCK' (and '=STUCK', the same code with a stray '=') + every STUCK*/TRAP*/INVEST* "
                              "code carrying a protocol-56 determinant (56A1, 56A2, 56B1, 56B3, 56D1, 56D2, 56O2)",
                   "secondary": {},
                   "rule": "excluded: INFOF 56O1 and REF - 56O1 (no-dispatch records), 67C/67D/57D (not elevator), and "
                           "non-56 codes caught by the broad download filter (INVEST - 73B4 BOAT STUCK, SICK - 26O20 "
                           "OBJECT STUCK)",
                   "timestamp": "create_time_incident",
                   "geography": "Cincinnati Fire Department (city) -> 39061 (lat/lon kept, unused)"},
    "ramsey": {"primary": ["ELV - Elevator Rescue"], "secondary": {},
               "rule": "problem = 'ELV - Elevator Rescue' and agency_type = 'Medical/Fire'",
               "timestamp": "response_date",
               "geography": "keep rows whose city is a Ramsey County municipality -> 27123 (" +
                            ", ".join(sorted(X.RAMSEY_CITIES)) + "); the value 'ANOKA has changed CITY to: Mounds V' is "
                            "a corrected entry for Mounds View (Ramsey County) and is kept; Blaine, Spring Lake Park and "
                            "any other Anoka-side or out-of-county city dropped (none observed in the snapshot)"},
    "everett": {"primary": ["ELEV"], "secondary": {},
                "rule": "finalcalltype = 'ELEV' (final call type; 'ELEVATOR RESPONSE'); rows are unit dispatches -> "
                        "dedupe by incidentnumber", "timestamp": "startdatetime",
                "geography": f"calllocationfiredepartment = '{X.EVERETT_DEPT}' -> 53061; calls located in other "
                             "departments' areas (SOUTH SNOHOMISH COUNTY FIRE AND RESCUE) dropped"},
}
GEOCOLS = {"nyc": "incident_borough", "ramsey": "city", "everett": "calllocationfiredepartment"}


def main():
    src = load_sources()
    out = {"label": "CONFIRM-v2 C2 label crosswalk (from overall label lists only; no counts)", "created_utc": utcnow(),
           "primary_outcome": "dispatched elevator/escalator entrapment or rescue call, one per incident id",
           "dst_rule": DST_RULE, "dedupe": "one call per incident id (earliest timestamp; its geography and class)",
           "rule_code": {"file": "experiments/code/v2_c2_calls.py", "sha256": sha_file(X.__file__)}, "sources": {}}
    for key, s in SOURCES.items():
        d = raw_rows(key)
        labs = sorted(set(d[s["label"]]))
        dd = d.drop_duplicates(s["label"])
        cls = dict(zip(dd[s["label"]], X.classify(key, dd)))
        rec = {"socrata_id": s["id"], "snapshot_file": src[key]["rows_file"], "snapshot_sha256": src[key]["rows_sha256"],
               "label_field": s["label"], "incident_id": s["iid"], "timestamp_field": s["ts"], "tz": s["tz"],
               "fips": s["fips"], "observed_labels": {lab: cls[lab] for lab in labs}, **RULES[key]}
        if key in GEOCOLS:
            g = d.drop_duplicates(GEOCOLS[key])
            fp = X.geography(key, g)
            rec["observed_geography_values"] = {str(v): (None if f != f else int(f)) for v, f in
                                                zip(g[GEOCOLS[key]], fp)}
        if key == "ramsey":
            rec["observed_jurisdictions"] = sorted(set(d.jurisdiction))
        out["sources"][key] = rec
        log(key, {k: v for k, v in rec["observed_labels"].items()})
    p = os.path.join(C2D, "crosswalk.json")
    json.dump(out, open(p, "w"), indent=1)
    open(p + ".sha256", "w").write(sha_file(p) + "  crosswalk.json\n")
    log("crosswalk", sha_file(p), os.path.relpath(p, EXP))


if __name__ == "__main__":
    main()
