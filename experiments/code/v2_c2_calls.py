"""CONFIRM-v2 C2: label crosswalk, geography and dedupe rules, and the only reader of CAD elevator calls by hour.

Rules (fixed from overall label lists only; crosswalk.json records them with the observed labels):
  classify    row -> 'primary' (dispatched elevator/escalator entrapment or rescue), a named secondary class, or
              'excluded'
  geography   row -> county FIPS, or dropped
  timestamp   floating local wall clock (no offset) -> naive local timestamp
  dedupe      one call per incident id (earliest timestamp; its geography)
  DST         naive local hours that are ambiguous (the repeated fall-back hour) or nonexistent (spring-forward
              hour) are dropped: calls in them are discarded and the hour is missing (NaN) in every count series.

Seal: `calls()` and `hourly_counts()` refuse to run until derived/confirm-v2/C2/sealed-intervals.csv exists, drop
every call whose (county, local hour) lies in S before any aggregation, and return NaN for every hour in S.
"""
import os
import re
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from v2_c2_common import EXP, SEALED, SOURCES, TZ, raw_rows  # noqa: E402

SEATTLE_BUFFER_M = 200.0
SEATTLE_PLACE = os.path.join(EXP, "raw", "census", "cb_2023_53_place_500k", "cb_2023_53_place_500k.shp")
SEATTLE_GEOID = "5363000"
MONTGOMERY_PRIMARY = {"ELEVATOR MALFUNCTION", "ELEVATOR MALFUNCTION W/ SICK PERSON",
                      "ELEVATOR MALFUNCTION-FIRE ROUTINE RESPONSE", "ALS1 - ELEVATOR MALFUNCTION - SICK PERSON",
                      "ESCALATOR ENTRAPMENT"}
MONTGOMERY_ALARM = {"ELEVATOR ALARM", "ELEVATOR ALARM - FIRE ROUTINE RESPONSE"}
NYC_PRIMARY = {"Elevator Emergency - Occupied", "Elevator Emergency - Undefined"}
NYC_UNOCC = {"Elevator Emergency - Unoccupied"}
NYC_BORO = {"BRONX": 36005, "BROOKLYN": 36047, "MANHATTAN": 36061, "QUEENS": 36081, "RICHMOND / STATEN ISLAND": 36085}
RAMSEY_CITIES = {"Arden Hills", "Falcon Heights", "Gem Lake", "Lauderdale", "Little Canada", "Maplewood", "Mounds View",
                 "New Brighton", "North Oaks", "North St Paul", "Roseville", "Shoreview", "St Paul", "Vadnais Heights", "White Bear Lake", "White Bear Twp", "ANOKA has changed CITY to: Mounds V"}
EVERETT_DEPT = "EVERETT FIRE DEPARTMENT"
CLASSES = {"montgomery": ["primary", "elevator_alarm"], "nyc": ["primary", "unoccupied"]}


def cincinnati_class(code):
    c = code.strip().lstrip("=").strip()
    if c.startswith("INFOF") or c.startswith("REF"):
        return "excluded"
    if re.search(r"\b(67C|67D|57D)", c):
        return "excluded"
    if c == "STUCK":
        return "primary"
    if re.match(r"^(STUCK|TRAP|INVEST)\b", c) and re.search(r"\b56[A-Z]\d", c):
        return "primary"
    return "excluded"


def classify(key, d):
    lab = d[SOURCES[key]["label"]]
    if key == "montgomery":
        return np.where(lab.isin(MONTGOMERY_PRIMARY), "primary",
                        np.where(lab.isin(MONTGOMERY_ALARM), "elevator_alarm", "excluded"))
    if key == "seattle":
        return np.where(lab == "Rescue Elevator", "primary", "excluded")
    if key == "sf":
        return np.where(lab == "Elevator / Escalator Rescue", "primary", "excluded")
    if key == "nyc":
        return np.where(lab.isin(NYC_PRIMARY), "primary", np.where(lab.isin(NYC_UNOCC), "unoccupied", "excluded"))
    if key == "cincinnati":
        return np.array([cincinnati_class(x) for x in lab])
    if key == "ramsey":
        return np.where((lab == "ELV - Elevator Rescue") & (d.agency_type == "Medical/Fire"), "primary", "excluded")
    if key == "everett":
        return np.where(lab == "ELEV", "primary", "excluded")
    raise KeyError(key)


def seattle_polygon():
    import geopandas as gpd
    p = gpd.read_file(SEATTLE_PLACE)
    p = p[p.GEOID == SEATTLE_GEOID].to_crs(32610)
    return p.geometry.buffer(SEATTLE_BUFFER_M).union_all()


def geography(key, d):
    """county FIPS per row (float, NaN = dropped)."""
    n = len(d)
    if key in ("montgomery", "sf", "cincinnati"):
        return np.full(n, float(SOURCES[key]["fips"][0]))
    if key == "nyc":
        return d.incident_borough.map(NYC_BORO).astype(float).values
    if key == "ramsey":
        return np.where(d.city.isin(RAMSEY_CITIES), 27123.0, np.nan)
    if key == "everett":
        return np.where(d.calllocationfiredepartment == EVERETT_DEPT, 53061.0, np.nan)
    if key == "seattle":
        import geopandas as gpd
        lat = pd.to_numeric(d.latitude, errors="coerce")
        lon = pd.to_numeric(d.longitude, errors="coerce")
        ok = lat.notna() & lon.notna() & (lat != 0) & (lon != 0)
        out = np.full(n, np.nan)
        pts = gpd.GeoSeries(gpd.points_from_xy(lon[ok], lat[ok]), crs=4326).to_crs(32610)
        inside = pts.within(seattle_polygon()).values
        out[np.where(ok.values)[0][inside]] = 53033.0
        return out
    raise KeyError(key)


def timestamps(key, d):
    s = SOURCES[key]
    if key == "montgomery":
        return pd.to_datetime(d["date"].str[:10] + " " + d["time"].str.strip(), format="%Y-%m-%d %H:%M:%S",
                              errors="coerce")
    return pd.to_datetime(d[s["ts"]].str[:19], format="%Y-%m-%dT%H:%M:%S", errors="coerce")


def dst_bad_hours(tz, start, end):
    """naive local hours in [start, end) that are ambiguous or nonexistent in tz."""
    h = pd.date_range(pd.Timestamp(start).floor("h"), pd.Timestamp(end).ceil("h"), freq="h", inclusive="left")
    loc = h.tz_localize(tz, ambiguous="NaT", nonexistent="NaT")
    return h[loc.isna()]


def prepared(key, classes=("primary",)):
    """Crosswalk, geography, timestamps and dedupe applied; no seal (internal; not for counting)."""
    d = raw_rows(key)
    d = d.assign(cls=classify(key, d), fips=geography(key, d), ts=timestamps(key, d))
    d = d[d.cls.isin(classes) & d.fips.notna() & d.ts.notna()]
    iid = SOURCES[key]["iid"]
    d = d.sort_values([iid, "ts"]).drop_duplicates(iid, keep="first")
    d = d.assign(fips=d.fips.astype(int), hour=d.ts.dt.floor("h"))
    bad = set()
    for tz in {TZ[f] for f in SOURCES[key]["fips"]}:
        bad |= set(dst_bad_hours(tz, d.hour.min(), d.hour.max() + pd.Timedelta(hours=1)))
    d = d[~d.hour.isin(bad)]
    lab = SOURCES[key]["label"]
    return d[["fips", iid, "ts", "hour", "cls", lab]].rename(columns={iid: "iid", lab: "label"}).reset_index(drop=True)


def load_seal():
    if not os.path.exists(SEALED):
        raise RuntimeError("sealed set S is not defined: elevator calls may not be counted by date")
    s = pd.read_csv(SEALED, parse_dates=["start_local", "end_local"])
    return s


def sealed_hours(seal, fips):
    s = seal[seal.fips == fips]
    if s.empty:
        return pd.DatetimeIndex([])
    return pd.DatetimeIndex(np.unique(np.concatenate(
        [pd.date_range(a, b, freq="h").values for a, b in zip(s.start_local, s.end_local)])))


def drop_sealed(d, seal):
    keep = np.ones(len(d), bool)
    for f in d.fips.unique():
        m = (d.fips == f).values
        keep[m] = ~d.hour[m].isin(sealed_hours(seal, f)).values
    return d[keep].reset_index(drop=True)


def calls(key, classes=("primary",)):
    """Deduplicated calls with every call inside S removed (S must exist)."""
    seal = load_seal()
    return drop_sealed(prepared(key, classes), seal), seal


def bin_counts(d, fips, hours, masked):
    """Hourly counts of calls d (columns fips, hour) for county fips on the naive local hour index `hours`;
    NaN at every hour in `masked` (S, DST-bad, outside coverage, incomplete months)."""
    c = d[d.fips == fips].groupby("hour").size().reindex(hours, fill_value=0).astype(float)
    c[c.index.isin(masked)] = np.nan
    return c


def hourly_counts(key, fips, start, end, unusable=(), classes=("primary",)):
    """Sealed hourly count series for one county over naive local hours [start, end]."""
    d, seal = calls(key, classes)
    hours = pd.date_range(pd.Timestamp(start).floor("h"), pd.Timestamp(end).floor("h"), freq="h")
    masked = sealed_hours(seal, fips).union(dst_bad_hours(TZ[fips], hours[0], hours[-1] + pd.Timedelta(hours=1)))
    masked = masked.union(pd.DatetimeIndex(list(unusable)))
    return bin_counts(d, fips, hours, masked)
