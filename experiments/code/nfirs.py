"""NFIRS PDR Lite ArcGIS access. Every request is logged to experiments/logs/outcome-access.jsonl.

The 2025 layer is the sealed confirmation block: any attempt to query it raises before a request is made.
"""
import json
import os
import threading
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "..", "logs", "outcome-access.jsonl")
_ROOT = "https://services.arcgis.com/XG15cJAlne2vxtgt/arcgis/rest/services"
URL = {y: f"{_ROOT}/NFIRS_PDR_Light_Service_{y}/FeatureServer/0/query" for y in (2019, 2020, 2022, 2023, 2024)}
URL[2021] = f"{_ROOT}/NFIRS_PDR_Light_2021/FeatureServer/0/query"
AID_KEEP = "(AID IS NULL OR AID NOT IN ('3','4','5'))"
_lock = threading.Lock()


def _guard(year):
    if year not in URL:
        raise PermissionError(f"NFIRS layer {year} is not permitted in the development pilot")


def _log(rec):
    rec["t_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    with _lock, open(LOG, "a") as f:
        f.write(json.dumps(rec) + "\n")


def _post(year, params, timeout=300, tries=6):
    data = urllib.parse.urlencode(params).encode()
    last = None
    for i in range(tries):
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(URL[year], data=data), timeout=timeout))
            if "error" in r:
                raise RuntimeError(str(r["error"]))
            return r
        except Exception as e:  # network or service error; back off and retry
            last = e
            time.sleep(5 * (i + 1))
    raise RuntimeError(f"NFIRS {year} query failed after {tries} tries: {last}")


def rows(year, where, fields, purpose, geometry=True, page=2000):
    """Keyset-paged row pull ordered by OBJECTID. Returns list of attribute dicts (+x,y in EPSG:4326)."""
    _guard(year)
    out, last_oid, t0, pages = [], -1, time.time(), 0
    while True:
        p = {"where": f"({where}) AND OBJECTID > {last_oid}", "outFields": "OBJECTID," + fields,
             "orderByFields": "OBJECTID ASC", "resultRecordCount": page, "returnGeometry": str(geometry).lower(),
             "outSR": 4326, "f": "json"}
        r = _post(year, p)
        feats = r.get("features", [])
        pages += 1
        for f in feats:
            a = f["attributes"]
            g = f.get("geometry") or {}
            a["x"], a["y"] = g.get("x"), g.get("y")
            out.append(a)
        if not feats:
            break
        last_oid = feats[-1]["attributes"]["OBJECTID"]
        if len(feats) < page and not r.get("exceededTransferLimit"):
            break
    _log({"layer": year, "kind": "rows", "where": where, "fields": fields, "geometry": geometry,
          "rows": len(out), "pages": pages, "secs": round(time.time() - t0, 1), "purpose": purpose})
    return out


def stats(year, where, groupby, purpose, stat="count", field="OBJECTID", geometry=None, extra=None):
    """Aggregate query; optional esri polygon geometry filter (EPSG:4326). Pages aggregated results."""
    _guard(year)
    out, offset, t0 = [], 0, time.time()
    while True:
        p = {"where": where, "outStatistics": json.dumps([{"statisticType": stat, "onStatisticField": field,
                                                            "outStatisticFieldName": "n"}]),
             "groupByFieldsForStatistics": groupby, "resultOffset": offset, "resultRecordCount": 2000, "f": "json"}
        if geometry is not None:
            p.update({"geometry": json.dumps(geometry), "geometryType": "esriGeometryPolygon", "inSR": 4326,
                      "spatialRel": "esriSpatialRelIntersects"})
        if extra:
            p.update(extra)
        r = _post(year, p)
        feats = [f["attributes"] for f in r.get("features", [])]
        out += feats
        if len(feats) < 2000 and not r.get("exceededTransferLimit"):
            break
        offset += len(feats)
    rec = {"layer": year, "kind": "stats", "where": where, "groupby": groupby, "stat": f"{stat}({field})",
           "geometry_filter": extra.get("_label") if extra else None, "rows": len(out),
           "secs": round(time.time() - t0, 1), "purpose": purpose}
    if geometry is not None:
        rec["geometry_filter"] = "county polygon"
    _log(rec)
    return out
