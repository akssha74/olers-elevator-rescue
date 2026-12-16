"""CONFIRMATORY runner for research/confirmatory-preregistration.md (binding; 'Execution safeguards' 1-4).

Every preregistered estimand is computed by the frozen development functions of strengthen.py (items 3, 5 and 6 and
their helpers), run per block through strengthen.set_block (years, panel, events, eligibility, output folders) with the
estimators unchanged. Pooled B1 + B2 estimands apply the same functions to the union of both blocks' event windows.

Blocks
  DEV  2022-2024 development block: dry run only (must reproduce derived/strengthen exactly).
  B1   2020-2021 events (internal replication). 353 outcomes from the existing panel (row filter on the block's local
       hours), instruments = the frozen predictions (predictions.parquet), 311/321 and 353 time fields from NFIRS.
  B2   2025 events (final out-of-time confirmation). EAGLE-I 2024-2025 rebuild; eligibility from 2024 aggregates;
       2025 NFIRS rows and aggregates; G from its frozen coefficients (recovered exactly from the frozen predictions);
       L = the saved refit (Amendment A1 item 1, reproduces the frozen L predictions on every row); T from 2025 counts.
       A1.1 completeness rule applied after the B2 read (B2 is also reported without it).

Amendment A1 (research/confirmatory-preregistration.md), all decided before either block is read:
  prep_refit_l, prep_a12, prep_completeness, prep_comparators, prep_layer_2025, prep_log_corrections, a18 (below);
  per-block and pooled A1 outputs (a1_block, a1_estimates, pooled_core): primary P value, BCa interval, A1.3 bounds,
  A1.4 hazard-matched placebo, A1.5 fixed-sequence claims, A1.6 two-clock contrast, A1.9 red-flag-ignored S2.

usage: confirm.py STEP [--unseal B1|B2] [--repair NOTE]
  Amendment A1 preparation (development data, metadata, or non-outcome data only):
    prep_refit_l   refit L on its original training rows; verify against predictions.parquet on every row; save
    prep_a12       2024 predictions rebuilt through the B2 code path vs the frozen predictions (A1.2)
    prep_completeness  A1.1 reference counts (2023-2024 county, 2024 national; excluding INC_TYPE 321 and 353)
    prep_comparators   A1.7 naive staging comparator thresholds (development), frozen write-once
    prep_layer_2025    2025 NFIRS layer existence, URL and field schema (metadata only)
    prep_log_corrections  correction records for mislabelled rehearsal entries in outcome-access.jsonl
    a18            A1.8 interval calibration (development) -> a1_8-calibration.json, interval-config.json
  Exposure-only preparation (no NFIRS outcome of a 2020-2021 outage window and no 2025 NFIRS data):
    prep_elig      2025 eligibility from 2024 aggregates (pulls the missing 2024 all-incident daily counts; 2024 is a
                   development year) and the B1 eligibility check (2019/2020 aggregates, already in eligibility.csv)
    prep_events    B1 events (2019-2024 EAGLE-I build) and B2 events (EAGLE-I 2024-2025 rebuild)
    prep_weather   Open-Meteo daily covariates for the B2 counties, 2024-12 .. 2025-12
    prep_g         frozen G coefficients recovered from the frozen G predictions; checked on every 2019-2024 row
    prep_lcheck    determinism of the L fit across OpenMP thread counts, development rows only (2022-2023 fit)
    prep_b2        B2 exposure panel (local hours 2024-06-01 .. 2025-12-31) and frozen-G predictions
    prep_windows   B1 and B2 item-3 windows, DQ rule and item-6 pull intervals (strengthen.build_windows3)
    prep_shadow    B2 panel builders against the development panel on 2024-09-01 .. 2024-12-28
    prep_warnings  no-active-warning classification of B1 and B2 events (IEM VTEC table)
  dryrun           the block pipeline on DEV -> derived/confirm/dry-run.json (PASS only on exact reproduction)
  rehearsal        the sealed B1, B2 and pooled code paths on synthetic outcomes -> derived/confirm/rehearsal.json
  freeze           derived/confirm/code-freeze.json (only after a passing dry run and rehearsal of the same code)
  SEALED (refused unless --unseal names the block and every hash in code-freeze.json matches):
    run --unseal B1   2020-2021 NFIRS pulls and the B1 estimates
    run --unseal B2   2025 NFIRS pulls, B2 panel (saved L), B2 estimates without and with the completeness rule,
                      staging-rule and comparator scoring (B1 and B2 in either order)
  pooled           pooled B1 + B2 estimands and decision rules R1-R4 (after both blocks)
"""
import argparse
import gzip
import hashlib
import json
import os
import pickle
import re
import shutil
import sys
import time
import traceback
import urllib.request
import warnings
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import DERIVED, EXP, KILLED_EAGLEI, RAW, SCR, SEED, counties, mcc  # noqa: E402

sys.path.insert(1, os.path.join(SCR, "pylib"))
sys.path.insert(2, SCR)
import estimate as est  # noqa: E402
import events as evmod  # noqa: E402
import exploratory as xp  # noqa: E402
import instruments as ins  # noqa: E402
import nfirs  # noqa: E402
import nfirs_county  # noqa: E402
import pull_allinc  # noqa: E402
import pull_nfirs_rows  # noqa: E402
import strengthen as S  # noqa: E402
import strengthen_pull as sp  # noqa: E402
import weather_om as wom  # noqa: E402
import holidays  # noqa: E402

sys.path[:] = [p for p in sys.path if not p.startswith("/tmp/elev")]

STUDY = os.path.abspath(os.path.join(EXP, ".."))
OUTC = os.path.join(DERIVED, "confirm")
XC = os.path.join(SCR, "confirm")
RAWC = os.path.join(RAW, "nfirs")
PREP = os.path.join(OUTC, "prep")
XPREP = os.path.join(XC, "prep")
PREREG = os.path.join(STUDY, "research", "confirmatory-preregistration.md")
DEV_OUT, DEV_XS = os.path.join(DERIVED, "strengthen"), os.path.join(SCR, "strengthen")
STAGING = os.path.join(DEV_OUT, "staging-rule-frozen.json")
STAGING_SHA = "40db277bf9d1fd11b6c53d6a0beb447a2eb3ff915090ef41518e6ed4bcc5792c"
PANEL_DEV = os.path.join(SCR, "panel", "panel.parquet")
PRED_DEV = os.path.join(SCR, "panel", "predictions.parquet")
ROWS353_DEV = os.path.join(SCR, "nfirs", "rows_353.parquet")
FROZEN = os.path.join(XC, "frozen")
G_SRC = os.path.join(FROZEN, "instrument_G.npz")
INSTR = os.path.join(OUTC, "instruments")
G_FROZEN = os.path.join(INSTR, "instrument_G.npz")
L_MODEL = os.path.join(INSTR, "instrument_L.pkl")
A18 = os.path.join(OUTC, "a1_8-calibration.json")
INTERVAL_CFG = os.path.join(OUTC, "interval-config.json")
OFFSET_SHIFT = os.path.join(OUTC, "offset-shift.json")
MANIFEST = os.path.join(OUTC, "freeze-manifest.txt")
A12 = os.path.join(OUTC, "a1_2-prediction-path.json")
COMPARATORS = os.path.join(OUTC, "staging-comparators-frozen.json")
LAYER25 = os.path.join(PREP, "nfirs-layer-2025.json")
COMPLETE_X = os.path.join(XC, "completeness")
RED_FLAG = "FW"
EXCL_WHERE = "(INC_TYPE IS NULL OR INC_TYPE NOT IN ('321','353'))"
B2_MIN_EVENTS = 8
A1_SEEDS = {"hazard_matched": SEED + 303, "comparators": SEED + 502, "pool_hazard_matched": SEED + 903,
            "no_active_warning_red_flag_ignored": SEED + 921}
WARN = os.path.join(SCR, "warnings_full_W_county.parquet")
FREEZE = os.path.join(OUTC, "code-freeze.json")
DRYRUN = os.path.join(OUTC, "dry-run.json")
REHEARSAL = os.path.join(OUTC, "rehearsal.json")
INCIDENTS = os.path.join(OUTC, "incidents.jsonl")
ELIG25 = os.path.join(XC, "B2", "eligibility_2025.csv")
ALLINC_X = os.path.join(XC, "allinc")
B2_EVENTS = os.path.join(XC, "B2", "events")
WEATHER_DEV = os.path.join(SCR, "weather_daily.parquet")
WEATHER25 = os.path.join(XC, "weather_daily_2025.parquet")
B2_EXPOSURE = os.path.join(XC, "B2", "exposure.parquet")
B2_PREDG = os.path.join(XC, "B2", "pred_G.parquet")
L_DEV = os.path.join(XC, "rehearsal", "L_dev_2022_2023.pkl")
B2_P0 = pd.Timestamp("2024-06-01 00:00")
B2_END = pd.Timestamp("2026-01-01 00:00")
B2_ID_OFFSET = 20250000
PRIM_MODE, PRIM_INSTR = "event_rho", "L"
MATERIALITY = 1.0
POOL_SEEDS = {"353": SEED + 900, "353_sensitivities": SEED + 902, "321": SEED + 910, "no_active_warning": SEED + 920}
ESTIMATE_FILES = ("item3_did.json", "item5_rescue_unit_hours.json", "item6_medical.json")
DEV_DEFAULTS = {k: getattr(S, k) for k in S.BLOCK_KEYS}
LABELS = {
    "DEV": "DRY RUN of the confirmation runner on the development block (2022-2024 pilot events); must reproduce "
           "derived/strengthen exactly. Development data; not confirmatory evidence.",
    "B1": "CONFIRMATORY block B1 (2020-2021 events; internal replication), research/confirmatory-preregistration.md. "
          "Frozen development code (confirm.py -> strengthen.py).",
    "B2": "CONFIRMATORY block B2 (2025 events; final out-of-time confirmation), research/confirmatory-preregistration.md. "
          "Frozen development code (confirm.py -> strengthen.py).",
    "PREP": "CONFIRMATION PREP (exposure only): no NFIRS outcome of a 2020-2021 outage window and no 2025 NFIRS data "
            "were read or queried.",
    "MOCK": "REHEARSAL on SYNTHETIC outcomes (code-path test of the sealed steps). Not data; no sealed outcome read.",
}
_UNSEALED = set()


# ----------------------------------------------------------------------------------------------- utilities
def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def sha_dir(path, pattern=None):
    h = hashlib.sha256()
    names = sorted(n for n in os.listdir(path) if pattern is None or re.search(pattern, n))
    for n in names:
        h.update(n.encode() + b"\0" + sha(os.path.join(path, n)).encode() + b"\n")
    return h.hexdigest(), len(names)


def rel(path):
    return os.path.relpath(path, STUDY)


def dump(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(obj, f, indent=1, default=S._default)
    os.replace(path + ".tmp", path)
    log("wrote", rel(path))


def rt(obj):
    """JSON round trip (the form in which development results were written)."""
    return json.loads(json.dumps(obj, default=S._default))


def nhours(a, b):
    return int((pd.Timestamp(b) - pd.Timestamp(a)) / pd.Timedelta(hours=1))


def fresh(*dirs):
    for d in dirs:
        if os.path.exists(d):
            shutil.rmtree(d)
        os.makedirs(d)


def _same(a, b):
    if isinstance(a, float) and isinstance(b, float) and np.isnan(a) and np.isnan(b):
        return True
    return type(a) is type(b) and a == b


def _leaves(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from _leaves(v, f"{path}/{k}")
    elif isinstance(o, list):
        for i, v in enumerate(o):
            yield from _leaves(v, f"{path}[{i}]")
    else:
        yield path, o


def _strip(o, ignore):
    if isinstance(o, dict):
        return {k: _strip(v, ignore) for k, v in o.items() if k not in ignore}
    if isinstance(o, list):
        return [_strip(v, ignore) for v in o]
    return o


def compare_json(a, b, ignore=("secs", "label")):
    la, lb = dict(_leaves(_strip(a, ignore))), dict(_leaves(_strip(b, ignore)))
    diffs = [(p, la.get(p, "<missing>"), lb.get(p, "<missing>")) for p in sorted(set(la) | set(lb))
             if p not in la or p not in lb or not _same(la[p], lb[p])]
    num = sum(isinstance(v, (int, float)) and not isinstance(v, bool) for v in la.values())
    return {"leaves": len(la), "numeric_leaves": num, "differences": len(diffs), "first_differences": diffs[:15]}


def arrays_equal(p, q):
    a, b = np.load(p), np.load(q)
    if sorted(a.files) != sorted(b.files):
        return False
    return all(a[k].shape == b[k].shape and (np.array_equal(a[k], b[k], equal_nan=a[k].dtype.kind == "f"))
               for k in a.files)


# ----------------------------------------------------------------------------------------------- seal guard
def sealed(block):
    """Functions that read or query a sealed block's outcomes; they run only after unseal_guard(block) passed."""
    def deco(fn):
        def wrapper(*a, **k):
            if block not in _UNSEALED:
                raise PermissionError(f"{fn.__name__} reads sealed block {block} outcomes: it runs only under "
                                      f"'confirm.py run --unseal {block}' with a matching code-freeze.json")
            return fn(*a, **k)
        wrapper.__name__, wrapper.__doc__, wrapper.sealed_block = fn.__name__, fn.__doc__, block
        return wrapper
    return deco


def script_hashes():
    files = {os.path.abspath(m.__file__) for m in list(sys.modules.values())
             if getattr(m, "__file__", None) and os.path.dirname(os.path.abspath(m.__file__)) == HERE}
    files |= {os.path.abspath(__file__), os.path.join(HERE, "ledger.py"), os.path.join(HERE, "run_confirm.sh")}
    return {os.path.basename(p): sha(p) for p in sorted(files) if os.path.exists(p)}


def frozen_files():
    F = {"confirmatory_preregistration": PREREG,
         "staging_rule_frozen": STAGING,
         "instrument_predictions_T_G_L_2019_2024": PRED_DEV,
         "panel_2019_2024 (B1 353 outcomes; instrument training data)": PANEL_DEV,
         "instrument_G_frozen_coefficients": G_FROZEN,
         "instrument_G_frozen_recovery_report": os.path.join(PREP, "instrument-G.json"),
         "development_share20_cutpoints_windows3": os.path.join(DEV_OUT, "windows3.json"),
         "eligibility_2020_2024": os.path.join(SCR, "eligibility.csv"),
         "events_2019_2024": os.path.join(SCR, "events", "events.parquet"),
         "episodes_2019_2024": os.path.join(SCR, "events", "episodes.parquet"),
         "eligibility_2025": ELIG25,
         "b2_events": os.path.join(B2_EVENTS, "events.parquet"),
         "b2_episodes": os.path.join(B2_EVENTS, "episodes.parquet"),
         "b2_exposure_panel": B2_EXPOSURE,
         "b2_frozen_G_predictions": B2_PREDG,
         "weather_daily_2019_2024": WEATHER_DEV,
         "weather_daily_2025": WEATHER25,
         "b1_windows3": os.path.join(XPREP, "B1", "windows3.parquet"),
         "b1_item6_intervals": os.path.join(XPREP, "B1", "med_intervals.parquet"),
         "b2_windows3": os.path.join(XPREP, "B2", "windows3.parquet"),
         "b2_item6_intervals": os.path.join(XPREP, "B2", "med_intervals.parquet"),
         "warnings_W_county_iem_vtec": WARN,
         "eaglei_hourly_2024": os.path.join(SCR, "eaglei_hourly", "eaglei_hourly_2024.parquet"),
         "eaglei_gaps_2024": os.path.join(SCR, "eaglei_hourly", "gaps_2024.json"),
         "eaglei_hourly_2025": os.path.join(SCR, "exploratory", "eaglei_hourly", "eaglei_hourly_2025.parquet"),
         "eaglei_gaps_2025": os.path.join(SCR, "exploratory", "eaglei_hourly", "gaps_2025.json"),
         "counties": os.path.join(SCR, "geo", "counties.parquet"),
         "counties_geom": os.path.join(SCR, "geo", "counties_geom.parquet"),
         "zcta_county": os.path.join(SCR, "geo", "zcta_county.parquet"),
         "eaglei_mcc": os.path.join(KILLED_EAGLEI, "MCC.csv"),
         "acs_b25002_2023": os.path.join(S.ACS_DIR, "acsdt5y2023-b25002.dat"),
         "acs_b25002_2021": os.path.join(S.ACS_DIR, "acsdt5y2021-b25002.dat"),
         "nfirs_rows_353_2019_2024": ROWS353_DEV,
         "instrument_L_model_saved": L_MODEL,
         "instrument_L_cmean": os.path.join(INSTR, "instrument_L_cmean.csv"),
         "instrument_L_refit_report": os.path.join(INSTR, "instrument-L-refit.json"),
         "a1_2_prediction_path": A12,
         "a1_8_calibration": A18,
         "interval_config_from_a1_8": INTERVAL_CFG,
         "offset_shift_A2_2": OFFSET_SHIFT,
         "staging_comparators_frozen": COMPARATORS,
         "nfirs_layer_2025_metadata": LAYER25,
         "completeness_reference": os.path.join(PREP, "completeness-reference.json"),
         "dry_run": DRYRUN,
         "rehearsal": REHEARSAL}
    D = {"allinc_daily_2019_2024": (os.path.join(SCR, "allinc"), None),
         "allinc_daily_2024_extra": (ALLINC_X, None),
         "development_drift_aggregates": (os.path.join(DEV_XS, "drift"), None),
         "completeness_reference_county_2023_2024": (os.path.join(COMPLETE_X, "county"), None),
         "completeness_reference_national_2024": (os.path.join(COMPLETE_X, "national"), None)}
    return F, D


def freeze_state():
    F, D = frozen_files()
    files = {}
    for lab, p in F.items():
        p = os.path.abspath(p)
        files[lab] = {"path": rel(p), "sha256": sha(p) if os.path.exists(p) else None,
                      "bytes": os.path.getsize(p) if os.path.exists(p) else None}
    dirs = {}
    for lab, (p, pat) in D.items():
        h, n = sha_dir(p, pat) if os.path.exists(p) else (None, 0)
        dirs[lab] = {"path": rel(p), "sha256_of_sorted_file_hashes": h, "files": n}
    return files, dirs


def verify_freeze():
    if not os.path.exists(FREEZE):
        raise PermissionError("no derived/confirm/code-freeze.json: run dryrun, rehearsal and freeze first")
    fz = json.load(open(FREEZE))
    cur = script_hashes()
    bad = [f"script {k}" for k in sorted(set(fz["scripts"]) | set(cur)) if fz["scripts"].get(k) != cur.get(k)]
    files, dirs = freeze_state()
    bad += [f"file {k}" for k in sorted(set(fz["files"]) | set(files))
            if (fz["files"].get(k) or {}).get("sha256") != (files.get(k) or {}).get("sha256")]
    bad += [f"dir {k}" for k in sorted(set(fz["dirs"]) | set(dirs))
            if (fz["dirs"].get(k) or {}).get("sha256_of_sorted_file_hashes") !=
            (dirs.get(k) or {}).get("sha256_of_sorted_file_hashes")]
    if bad:
        raise PermissionError(f"code freeze mismatch ({len(bad)}): {bad[:12]}. The runner refuses to start; a changed "
                              "input or script requires a new dry run, rehearsal and freeze before unsealing.")
    return fz


def lock_path(block):
    return os.path.join(OUTC, block, "unseal-lock.json")


def unseal_guard(block, repair):
    """Safeguards 2-4: frozen hashes, one evaluation per block, crash rule (one repair before any estimate)."""
    fz = verify_freeze()
    os.makedirs(os.path.join(OUTC, block), exist_ok=True)
    lp = lock_path(block)
    repairs = 0
    if os.path.exists(lp):
        lk = json.load(open(lp))
        if lk.get("status") == "completed":
            raise PermissionError(f"block {block} was already evaluated once ({lk.get('completed_utc')})")
        written = [f for f in ESTIMATE_FILES if os.path.exists(os.path.join(OUTC, block, f))]
        if written:
            raise PermissionError(f"crash rule: estimates of {block} exist ({written}); no rerun")
        if lk.get("repairs", 0) >= 1:
            raise PermissionError(f"crash rule: {block} was already repaired once")
        if not repair:
            raise PermissionError(f"{block} failed before any estimate ({lk.get('error', '')[:200]}); it may be "
                                  "repaired once with --repair NOTE after a second passing dry run")
        dr = json.load(open(DRYRUN))
        failed = lk.get("failed_utc") or lk.get("started_utc")
        if not (dr.get("status") == "PASS" and dr.get("completed_utc", "") > failed):
            raise PermissionError("crash rule: a second passing dry run (after the failure) is required")
        with open(INCIDENTS, "a") as f:
            f.write(json.dumps({"t_utc": now(), "block": block, "failed_lock": lk, "repair_note": repair,
                                "second_dry_run_utc": dr["completed_utc"], "code_freeze_sha256": sha(FREEZE)}) + "\n")
        repairs = 1
    lk = {"block": block, "status": "started", "started_utc": now(), "code_freeze_sha256": sha(FREEZE),
          "code_freeze_frozen_utc": fz["frozen_utc"], "repairs": repairs, "pid": os.getpid()}
    dump(lk, lp)
    _UNSEALED.add(block)
    return lk


def close_lock(block, ok, err=None, extra=None):
    lp = lock_path(block)
    lk = json.load(open(lp))
    lk.update(extra or {})
    if ok:
        lk.update(status="completed", completed_utc=now())
    else:
        lk.update(status="failed", failed_utc=now(), error=err,
                  estimates_written=[f for f in ESTIMATE_FILES if os.path.exists(os.path.join(OUTC, block, f))])
    dump(lk, lp)


# ----------------------------------------------------------------------------------------------- blocks
def dev_cut():
    return json.load(open(os.path.join(DEV_OUT, "windows3.json")))["share20_cutpoints"]


def dev_panel_fips():
    return np.unique(pq.read_table(PANEL_DEV, columns=["fips"]).column("fips").to_numpy()).astype(int)


def b1_events():
    ep, ev = est.load_events()
    ev = ev.copy()
    ev["pilot"] = ev.year.isin([2020, 2021]) & (ev.max_peak >= 20000)
    return ep, ev


def b2_events():
    return (pd.read_parquet(os.path.join(B2_EVENTS, "episodes.parquet")),
            pd.read_parquet(os.path.join(B2_EVENTS, "events.parquet")))


def b2_eligibility():
    e = pd.read_csv(ELIG25)
    return {(int(r.fips), 2025): (bool(r.eligible), False) for r in e.itertuples()}, e


def b2_counties():
    e = pd.read_csv(ELIG25)
    cty = counties().set_index("fips")
    return sorted(int(f) for f in e.loc[e.eligible, "fips"] if int(f) in cty.index and isinstance(cty.tzid.get(int(f)), str))


def block_cfg(name, out, xs, **over):
    """strengthen.set_block settings of a block; every key is set so that no earlier block leaks into this one."""
    cfg = dict(DEV_DEFAULTS)
    cfg.update(OUT=out, XS=xs, LABEL=LABELS[name])
    if name == "DEV":
        cfg.update(MED=os.path.join(DEV_XS, "med"), DRIFT=os.path.join(DEV_XS, "drift"))
    elif name == "B1":
        cfg.update(PANEL=PANEL_DEV, PRED=PRED_DEV, NHP=nhours("2019-01-01", "2025-01-01"),
                   H0=nhours("2019-01-01", "2020-01-01"), NH3=nhours("2020-01-01", "2022-01-01"),
                   T2022=pd.Timestamp("2020-01-01"), YEARS=(2020, 2021), T_END=pd.Timestamp("2022-01-01"),
                   P0=pd.Timestamp("2019-01-01"), MED=os.path.join(xs, "med"), DRIFT=os.path.join(xs, "drift"),
                   DRIFT_DIRS=(os.path.join(xs, "drift"), os.path.join(DEV_XS, "drift")),
                   DRIFT_YEARS=(2019, 2020, 2021, 2022), DRIFT_PAIRS=((2019, 2020), (2020, 2021), (2021, 2022)),
                   DRIFT_NOTE="B1 drift: 2020 and 2021 queried at the B1 unseal; 2019 and 2022 are development years",
                   WEATHER=(WEATHER_DEV,), ROWS353=(ROWS353_DEV,),
                   T353=os.path.join(RAWC, "confirm_B1", "nfirs_353t_{}.jsonl.gz"), CUT=dev_cut(),
                   STAGING_FREEZE=False, EVENTS=b1_events, ELIGIBILITY=None)
    elif name == "B2":
        cfg.update(PANEL=os.path.join(XC, "B2", "panel.parquet"), PRED=os.path.join(XC, "B2", "predictions.parquet"),
                   NHP=nhours(B2_P0, B2_END), H0=nhours(B2_P0, "2025-01-01"), NH3=nhours("2025-01-01", B2_END),
                   T2022=pd.Timestamp("2025-01-01"), YEARS=(2025,), T_END=B2_END, P0=B2_P0,
                   MED=os.path.join(xs, "med"), DRIFT=os.path.join(xs, "drift"),
                   DRIFT_DIRS=(os.path.join(xs, "drift"), os.path.join(DEV_XS, "drift")),
                   DRIFT_YEARS=(2024, 2025), DRIFT_PAIRS=((2024, 2025),),
                   DRIFT_NOTE="B2 drift: 2025 queried at the B2 unseal; 2024 is a development year",
                   WEATHER=(WEATHER_DEV, WEATHER25), ROWS353=(os.path.join(XC, "B2", "rows_353_2025.parquet"),),
                   T353=os.path.join(RAWC, "confirm_B2", "nfirs_353t_{}.jsonl.gz"), CUT=dev_cut(),
                   STAGING_FREEZE=False, EVENTS=b2_events, ELIGIBILITY=b2_eligibility)
    else:
        raise KeyError(name)
    cfg.update(over)
    return cfg


# ----------------------------------------------------------------------------------------------- prep: eligibility
def _alldays(path, year):
    """Days of `year` with >= 1 incident in a daily all-incident pull (exploratory.eligibility_from's count)."""
    rows_ = json.load(open(path))
    if not rows_:
        return 0
    dd = pd.DataFrame(rows_)
    dd["date"] = pd.to_datetime(dd.INC_DATE, unit="ms", errors="coerce") if pd.api.types.is_numeric_dtype(dd.INC_DATE) \
        else pd.to_datetime(dd.INC_DATE, errors="coerce")
    dd = dd[dd.date.dt.year == year]
    return int((dd.n > 0).sum())


def _allinc_job(a):
    fips, year, geom, purpose = a
    path = os.path.join(ALLINC_X, f"{fips}_{year}.json")
    if os.path.exists(path):
        return fips, "exists"
    r = nfirs.stats(year, "1=1", "INC_DATE", geometry=geom, purpose=purpose)
    with open(path + ".tmp", "w") as f:
        json.dump(r, f)
    os.replace(path + ".tmp", path)
    return fips, len(r)


def prep_elig():
    """2025 eligibility = the pilot rule applied to 2024 aggregates (>= 95% of days with an incident and >= 12
    type-353 incidents). The 353 counts are read for inc_date in 2024 only (row filter)."""
    t0 = time.time()
    r = pq.read_table(ROWS353_DEV, columns=["fips", "inc_date"],
                      filters=[("inc_date", ">=", pd.Timestamp("2024-01-01")),
                               ("inc_date", "<", pd.Timestamp("2025-01-01"))]).to_pandas().dropna(subset=["fips"])
    n353 = r.groupby(r.fips.astype(int)).size()
    ndays = 366
    recs = []
    for fn in sorted(os.listdir(os.path.join(SCR, "allinc"))):
        f, yy = map(int, fn[:-5].split("_"))
        if yy == 2024:
            recs.append({"fips": f, "day_share": _alldays(os.path.join(SCR, "allinc", fn), 2024) / ndays,
                         "n353": int(n353.get(f, 0)), "allinc_source": "scratch/allinc (pilot pull)"})
    base = pd.DataFrame(recs)
    base["eligible"] = (base.day_share >= 0.95) & (base.n353 >= 12)
    noncand = n353[(n353 >= 12) & ~n353.index.isin(base.fips)]
    item8 = json.load(open(os.path.join(DEV_OUT, "item8_power.json")))["block_2025"]
    os.makedirs(ALLINC_X, exist_ok=True)
    geoms = sp.geoms()
    jobs = [(int(f), 2024, pull_allinc.esri(geoms[int(f)]),
             f"CONFIRM prep (exposure/eligibility; 2024 is a development year): daily all-incident counts for the "
             f"2025 eligibility rule, county {int(f)}, 2024") for f in noncand.index]
    with ThreadPoolExecutor(4) as ex:
        pulled = dict(ex.map(_allinc_job, jobs))
    extra = pd.DataFrame([{"fips": int(f), "day_share": _alldays(os.path.join(ALLINC_X, f"{int(f)}_2024.json"), 2024) / ndays,
                           "n353": int(noncand[f]), "allinc_source": "scratch/confirm/allinc (confirm prep pull)"}
                          for f in noncand.index])
    extra["eligible"] = (extra.day_share >= 0.95) & (extra.n353 >= 12)
    tab = pd.concat([base, extra], ignore_index=True).sort_values("fips").reset_index(drop=True)
    tab["year"] = 2025
    os.makedirs(os.path.dirname(ELIG25), exist_ok=True)
    tab.to_csv(ELIG25, index=False)
    el = pd.read_csv(os.path.join(SCR, "eligibility.csv"))
    cand = pd.read_csv(os.path.join(SCR, "nfirs", "candidates.csv"))
    have = {yy: {int(fn.split("_")[0]) for fn in os.listdir(os.path.join(SCR, "allinc")) if fn.endswith(f"_{yy}.json")}
            for yy in (2019, 2020)}
    res = {"label": LABELS["PREP"], "step": "prep_elig",
           "rule": "reporting-adequate in year Y: in Y-1 >= 95% of days with >= 1 NFIRS incident of any type and >= 12 "
                   "AID-filtered type-353 incidents (panel.eligibility / exploratory.eligibility_from)",
           "B1": {"source": "scratch/eligibility.csv (pilot build from 2019 and 2020 aggregates)",
                  "eligible_counties": {int(y): int(el[(el.year == y) & el.eligible].shape[0]) for y in (2020, 2021)},
                  "completeness": "candidates.csv holds every county with >= 12 type-353 in any of 2019-2023, so every "
                                  "county that can be eligible in 2020 or 2021 is a candidate",
                  "candidates": int(len(cand)),
                  "candidates_with_allinc_2019": int(cand.fips.isin(have[2019]).sum()),
                  "candidates_with_allinc_2020": int(cand.fips.isin(have[2020]).sum())},
           "B2": {"eligible_counties_2025_candidates_only": int(base.eligible.sum()),
                  "item8_eligible_counties_2025_lower_bound": item8["eligible_counties_2025"],
                  "counties_ge12_353_in_2024_without_pilot_pull": int(len(noncand)),
                  "item8_counties_without_pull": item8["counties_ge12_353_in_2024_without_allinc_pull"],
                  "pulled_2024_allinc": {str(k): v for k, v in pulled.items()},
                  "extra_counties_eligible": int(extra.eligible.sum()),
                  "eligible_counties_2025": int(tab.eligible.sum()),
                  "table": rel(ELIG25)},
           "secs": round(time.time() - t0, 1)}
    assert res["B2"]["eligible_counties_2025_candidates_only"] == item8["eligible_counties_2025"], "2025 rule differs from item 8"
    assert len(noncand) == item8["counties_ge12_353_in_2024_without_allinc_pull"]
    dump(res, os.path.join(PREP, "eligibility.json"))


# ----------------------------------------------------------------------------------------------- prep: events
def prep_events():
    t0 = time.time()
    ep, ev = b1_events()
    b1 = ev[ev.pilot]
    h, ngaps = xp.load_hourly_2024_2025()
    epi = evmod.episodes(h, mcc())
    del h
    epi, evi = evmod.link(epi, counties())
    evi["year"] = evi.start.dt.year
    evi["pilot"] = (evi.year == 2025) & (evi.max_peak >= 20000)
    epi["event_id"] = epi.event_id + B2_ID_OFFSET
    evi["event_id"] = evi.event_id + B2_ID_OFFSET
    os.makedirs(B2_EVENTS, exist_ok=True)
    epi.to_parquet(os.path.join(B2_EVENTS, "episodes.parquet"), index=False)
    evi.to_parquet(os.path.join(B2_EVENTS, "events.parquet"), index=False)
    item8 = json.load(open(os.path.join(DEV_OUT, "item8_power.json")))
    res = {"label": LABELS["PREP"], "step": "prep_events",
           "definition": "pilot events: episodes >= max(5,000; 10% of customers) for >= 4 h linked within 250 km and 24 h; "
                         "a block event starts in the block's years and has a county >= 20,000 customers out",
           "B1": {"source": "scratch/events (EAGLE-I 2019-2024 build)", "events_pilot_definition": int(len(b1)),
                  "by_year": {int(k): int(v) for k, v in b1.groupby("year").size().items()},
                  "item8_events_pilot_definition": item8["block_2020_2021"]["events_pilot_definition"]},
           "B2": {"source": "EAGLE-I 2024 + 2025 hourly (exploratory build25), events.episodes/link", "gap_hours": ngaps,
                  "event_id_offset": B2_ID_OFFSET, "events_all_2025": int((evi.year == 2025).sum()),
                  "events_pilot_definition": int(evi.pilot.sum()),
                  "item8_events_pilot_definition": item8["block_2025"]["events_pilot_definition"],
                  "pilot_definition_2024_events_in_rebuild": int(((evi.year == 2024) & (evi.max_peak >= 20000)).sum())},
           "secs": round(time.time() - t0, 1)}
    assert res["B1"]["events_pilot_definition"] == res["B1"]["item8_events_pilot_definition"]
    assert res["B2"]["events_pilot_definition"] == res["B2"]["item8_events_pilot_definition"]
    dump(res, os.path.join(PREP, "events.json"))


# ----------------------------------------------------------------------------------------------- prep: weather
def prep_weather():
    """Open-Meteo .om mirror (weather_om.py): ERA5-Land t2m and snow, ERA5 precipitation and 10 m wind, nearest cell,
    aggregated to local days; same functions as the 2019-2024 build."""
    t0 = time.time()
    fl = b2_counties()
    cty = counties().set_index("fips")
    need = pd.DataFrame({"fips": fl, "lat": cty.lat.reindex(fl).values, "lon": cty.lon.reindex(fl).values})
    wom.OUT = os.path.join(XC, "weather_om")
    os.makedirs(wom.OUT, exist_ok=True)
    n0 = int(pd.Timestamp("2024-11-30", tz="UTC").timestamp() // 3600 // 504)
    n1 = int(pd.Timestamp("2026-01-02", tz="UTC").timestamp() // 3600 // 504)
    srcs = [(f"chunk_{n}", n * 504) for n in range(n0, n1 + 1)]
    jobs = [(v, stem) for v in wom.VARS for stem, _ in srcs]
    with ThreadPoolExecutor(3) as outer:
        futs = {outer.submit(wom.fetch_source, v, stem, need, 16): (v, stem) for v, stem in jobs}
        for i, fu in enumerate(as_completed(futs)):
            log(i + 1, len(jobs), *futs[fu], fu.result(), round(time.time() - t0), "s")
    hs = srcs[0][1]
    n_h = srcs[-1][1] + 504 - hs
    full = {v: np.full((len(need), n_h), np.nan, np.float32) for v in wom.VARS}
    for v in wom.VARS:
        for stem, h in srcs:
            z = np.load(os.path.join(wom.OUT, f"src_{v}_{stem}.npz"))
            if not (z["fips"] == need.fips.values).all():
                raise RuntimeError(f"{wom.OUT} holds another county set; remove it and rerun prep_weather")
            x = z["data"]
            full[v][:, h - hs: h - hs + x.shape[1]] = x[:, : n_h - (h - hs)]
    parts = [wom.daily(int(f), cty.tzid[int(f)], {**{v: full[v][i] for v in wom.VARS}, "h0": hs})
             for i, f in enumerate(need.fips)]
    w = pd.concat(parts, ignore_index=True)
    w = w[(w.date >= "2024-12-01") & (w.date <= "2025-12-31")].reset_index(drop=True)
    w.to_parquet(WEATHER25, index=False)
    res = {"label": LABELS["PREP"], "step": "prep_weather", "counties": int(need.fips.nunique()),
           "sources": [s for s, _ in srcs], "rows": int(len(w)), "first_date": str(w.date.min()), "last_date": str(w.date.max()),
           "missing_share": w.drop(columns=["fips", "date"]).isna().mean().round(5).to_dict(),
           "missing_share_2025": w[w.date >= "2025-01-01"].drop(columns=["fips", "date"]).isna().mean().round(5).to_dict(),
           "bytes_downloaded": wom.fs.nbytes, "file": rel(WEATHER25), "secs": round(time.time() - t0, 1)}
    dump(res, os.path.join(PREP, "weather-2025.json"))


# ----------------------------------------------------------------------------------------------- frozen instruments
def load_g():
    z = np.load(G_FROZEN)
    return {"beta": z["beta"],
            "levels": {"fips": {int(v): i for i, v in enumerate(z["fips"])},
                       "how": {int(v): i for i, v in enumerate(z["how"])},
                       "month": {int(v): i for i, v in enumerate(z["month"])}},
            "wmean": {v: float(x) for v, x in zip(ins.WX, z["wmean"])},
            "wsd": {v: float(x) for v, x in zip(ins.WX, z["wsd"])}}


def prep_g(chunk=2_000_000):
    """The frozen G (instruments.fit_g) was not persisted. Its levels and weather standardisation depend only on the
    training-row selection and exposure; its coefficients are recovered exactly by least squares of log(muG) on the
    G design over 2022-2024 rows (G is log-linear), with two refinement passes. No outcome is read."""
    t0 = time.time()
    cols = ["fips", "hour", "eligible", "nonout", "heldout_week", "how", "month", "holiday", "trend"] + ins.WX
    pn = pd.read_parquet(PANEL_DEV, columns=cols)
    train, _ = ins.split(pn)
    tr = pn[train]
    levels = {k: {v: i for i, v in enumerate(sorted(tr[k].unique()))} for k in ("fips", "how", "month")}
    wmean = {v: float(np.nanmean(tr[v])) for v in ins.WX}
    wsd = {v: float(np.nanstd(tr[v])) or 1.0 for v in ins.WX}
    n_train = int(train.sum())
    del tr
    muG = pq.read_table(PRED_DEV, columns=["muG"]).column("muG").to_numpy()
    known = pn.fips.isin(list(levels["fips"])).values
    rows = np.where(known & (pn.hour >= pd.Timestamp("2022-01-01")).values & np.isfinite(muG))[0]
    k = None
    A = b = None
    for i in range(0, len(rows), chunk):
        r = rows[i:i + chunk]
        X = ins.g_design(pn.iloc[r], levels, wmean, wsd)
        z = np.log(muG[r].astype(np.float64))
        if A is None:
            k = X.shape[1]
            A, b = np.zeros((k, k)), np.zeros(k)
        A += (X.T @ X).toarray()
        b += X.T @ z
    beta = np.linalg.solve(A, b)
    for _ in range(2):
        g = np.zeros(k)
        for i in range(0, len(rows), chunk):
            r = rows[i:i + chunk]
            X = ins.g_design(pn.iloc[r], levels, wmean, wsd)
            g += X.T @ (np.log(muG[r].astype(np.float64)) - X @ beta)
        beta = beta + np.linalg.solve(A, g)
    m = {"beta": beta, "levels": levels, "wmean": wmean, "wsd": wsd}
    n_eq = n_fin = 0
    max_rel, nan_mismatch = 0.0, 0
    by_year = {}
    yr = pn.hour.dt.year.values
    for i in range(0, len(pn), chunk):
        sl = slice(i, i + chunk)
        p = ins.predict_g(m, pn.iloc[sl]).astype(np.float32)
        q = muG[sl]
        fin = np.isfinite(q)
        nan_mismatch += int((np.isfinite(p) != fin).sum())
        rd = np.abs(p[fin].astype(np.float64) / q[fin] - 1)
        max_rel = max(max_rel, float(rd.max()) if len(rd) else 0.0)
        n_eq += int((p[fin] == q[fin]).sum())
        n_fin += int(fin.sum())
        for yy in np.unique(yr[sl]):
            s = yr[sl][fin] == yy
            d = by_year.setdefault(int(yy), [0, 0.0])
            d[0] += int(s.sum())
            d[1] = max(d[1], float(rd[s].max()) if s.any() else 0.0)
    os.makedirs(FROZEN, exist_ok=True)
    np.savez(G_SRC, beta=beta, fips=np.array(sorted(levels["fips"]), np.int64),
             how=np.array(sorted(levels["how"]), np.int64), month=np.array(sorted(levels["month"]), np.int64),
             wmean=np.array([wmean[v] for v in ins.WX]), wsd=np.array([wsd[v] for v in ins.WX]))
    ok = nan_mismatch == 0 and max_rel <= 1e-6
    res = {"label": LABELS["PREP"], "step": "prep_g",
           "method": prep_g.__doc__.split(". ", 1)[1].replace("\n", " "),
           "training_rows_for_levels_and_standardisation": n_train, "n_coefficients": int(k),
           "levels": {kk: len(v) for kk, v in levels.items()}, "wmean": wmean, "wsd": wsd,
           "fit_rows_2022_2024": int(len(rows)),
           "check_all_2019_2024_rows": {"rows_with_frozen_prediction": n_fin, "finite_pattern_mismatches": nan_mismatch,
                                        "max_relative_difference": max_rel,
                                        "share_bitwise_equal_float32": n_eq / n_fin,
                                        "by_year_rows_and_max_relative_difference": by_year},
           "criterion": "finite pattern identical and max relative difference <= 1e-6 (float32 storage precision)",
           "pass": bool(ok), "file": rel(G_SRC), "sha256": sha(G_SRC), "secs": round(time.time() - t0, 1)}
    dump(res, os.path.join(PREP, "instrument-G.json"))
    if not ok:
        raise RuntimeError("frozen G recovery failed its check")


def _read_train(t_from, t_to, extra=()):
    cols = ["fips", "hour", "y"] + [c for c in ins.LF if c != "cmean"] + list(extra)
    filt = [("eligible", "==", True), ("nonout", "==", True), ("heldout_week", "==", False),
            ("hour", ">=", pd.Timestamp(t_from)), ("hour", "<", pd.Timestamp(t_to))]
    tr = pq.read_table(PANEL_DEV, columns=cols, filters=filt).to_pandas()
    cmean = tr.groupby("fips").y.mean()
    tr["cmean"] = tr.fips.map(cmean).astype(float)
    return tr, cmean


def _fit_l(tr, n_threads):
    from threadpoolctl import threadpool_limits
    with threadpool_limits(limits=n_threads, user_api="openmp"):
        return ins.fit_l(tr)


def prep_lcheck():
    """L refit determinism across OpenMP thread counts on development rows only (training rows 2022-2023, the
    instruments.py training filter otherwise unchanged); also the stand-in L model for the synthetic rehearsal."""
    from sklearn.utils._openmp_helpers import _openmp_effective_n_threads
    t0 = time.time()
    tr, cmean = _read_train("2022-01-01", "2024-01-01")
    ev = pq.read_table(PANEL_DEV, columns=["fips"] + [c for c in ins.LF if c != "cmean"],
                       filters=[("hour", ">=", pd.Timestamp("2024-06-01")), ("hour", "<", pd.Timestamp("2024-07-01"))]).to_pandas()
    ev["cmean"] = ev.fips.map(cmean).astype(float)
    ev = ev[ev.cmean.notna()]
    Xtr, Xev = tr[ins.LF].astype(float).values, ev[ins.LF].astype(float).values
    ncpu = os.cpu_count()
    fits = []
    for nt in (ncpu, 4, ncpu):
        t1 = time.time()
        lm = _fit_l(tr, nt)
        fits.append({"n_threads": nt, "n_iter": int(lm.n_iter_), "secs": round(time.time() - t1, 1),
                     "p_tr": lm.predict(Xtr), "p_ev": lm.predict(Xev), "model": lm})
        log("L fit", nt, "threads", fits[-1]["n_iter"], "iterations", fits[-1]["secs"], "s")
    ref = fits[0]
    cmp_ = [{"n_threads": f["n_threads"], "n_iter": f["n_iter"], "secs": f["secs"],
             "bitwise_equal_train": bool(np.array_equal(f["p_tr"], ref["p_tr"])),
             "bitwise_equal_2024_06": bool(np.array_equal(f["p_ev"], ref["p_ev"])),
             "max_abs_diff_train": float(np.abs(f["p_tr"] - ref["p_tr"]).max()),
             "max_abs_diff_2024_06": float(np.abs(f["p_ev"] - ref["p_ev"]).max())} for f in fits]
    os.makedirs(os.path.dirname(L_DEV), exist_ok=True)
    with open(L_DEV, "wb") as fh:
        pickle.dump({"model": ref["model"], "cmean": cmean, "note": "development-only stand-in for the rehearsal"}, fh)
    res = {"label": LABELS["PREP"], "step": "prep_lcheck", "method": prep_lcheck.__doc__.replace("\n", " "),
           "training_rows": int(len(tr)), "check_rows_2024_06": int(len(ev)), "cpu_count": ncpu,
           "sklearn_default_n_threads": int(_openmp_effective_n_threads()), "fits": cmp_,
           "thread_invariant": bool(all(c["bitwise_equal_train"] and c["bitwise_equal_2024_06"] for c in cmp_)),
           "secs": round(time.time() - t0, 1)}
    dump(res, os.path.join(PREP, "instrument-L-determinism.json"))


def _predict_all_l(lm, cmean, chunk=4_000_000):
    """L predictions on every development-panel row (instruments.run: rows whose county has a training mean). Reads
    the feature columns only (no outcome)."""
    pf = pq.ParquetFile(PANEL_DEV)
    cols = ["fips", "hour"] + [c for c in ins.LF if c != "cmean"]
    out, yrs = [], []
    for b in pf.iter_batches(batch_size=chunk, columns=cols):
        d = b.to_pandas()
        d["cmean"] = d.fips.map(cmean).astype(float)
        p = np.full(len(d), np.nan)
        has = d.cmean.notna().values
        if has.any():
            p[has] = lm.predict(d.loc[has, ins.LF].astype(float).values)
        out.append(p.astype(np.float32))
        yrs.append(d.hour.dt.year.values.astype(np.int16))
    return np.concatenate(out), np.concatenate(yrs)


def prep_refit_l():
    """Amendment A1 item 1: refit L now (instruments.fit_l, frozen hyper-parameters and seed) on its original training
    rows (non-outage hours of reporting-adequate county-years 2020-2023 outside the held-out weeks; read with that row
    filter only; disclosed in A1, not a B1 unseal) and accept it only if its predictions equal the frozen L predictions
    (predictions.parquet) on every panel row: identical finite pattern and max relative difference <= 1e-6. The
    accepted model is saved with the frozen G coefficients in derived/confirm/instruments/ and is what B2 loads."""
    import sklearn
    t0 = time.time()
    tr, cmean = _read_train("2020-01-01", "2024-01-01")
    muL = pq.read_table(PRED_DEV, columns=["muL"]).column("muL").to_numpy()
    attempts, lm = [], None
    for nt in (4, os.cpu_count()):
        t1 = time.time()
        lm = _fit_l(tr, nt)
        fit_s = round(time.time() - t1, 1)
        p, yr = _predict_all_l(lm, cmean)
        fin = np.isfinite(muL)
        rd = np.abs(p[fin].astype(np.float64) / muL[fin].astype(np.float64) - 1)
        a = {"n_threads": nt, "n_iter": int(lm.n_iter_), "fit_secs": fit_s, "rows": int(len(p)),
             "rows_with_frozen_prediction": int(fin.sum()),
             "finite_pattern_mismatches": int((np.isfinite(p) != fin).sum()),
             "max_relative_difference": float(rd.max()), "share_bitwise_equal_float32": float(np.mean(p[fin] == muL[fin])),
             "by_year_max_relative_difference": {int(y): float(rd[yr[fin] == y].max()) for y in np.unique(yr[fin])}}
        a["reproduces"] = bool(len(p) == len(muL) and a["finite_pattern_mismatches"] == 0
                               and a["max_relative_difference"] <= 1e-6)
        attempts.append(a)
        log("L refit", {k: v for k, v in a.items() if k != "by_year_max_relative_difference"})
        if a["reproduces"]:
            break
    res = {"label": LABELS["PREP"], "step": "prep_refit_l", "method": prep_refit_l.__doc__.replace("\n", " "),
           "training_rows": int(len(tr)), "training_counties": int(cmean.size),
           "hyper_parameters": {k: v for k, v in lm.get_params().items() if k != "categorical_features"},
           "features": ins.LF, "sklearn": sklearn.__version__, "attempts": attempts,
           "criterion": "finite pattern identical and max relative difference <= 1e-6 on every panel row",
           "pass": bool(attempts[-1]["reproduces"])}
    if res["pass"]:
        os.makedirs(INSTR, exist_ok=True)
        with open(L_MODEL, "wb") as fh:
            pickle.dump({"model": lm, "cmean": cmean, "features": ins.LF, "sklearn": sklearn.__version__,
                         "note": "frozen L (instruments.fit_l) refit on its training rows; reproduces predictions.parquet"}, fh)
        cmean.rename("cmean").to_frame().to_csv(os.path.join(INSTR, "instrument_L_cmean.csv"))
        if os.path.abspath(G_SRC) != os.path.abspath(G_FROZEN):
            shutil.copy2(G_SRC, G_FROZEN)
        res["files"] = {"L_model": {"path": rel(L_MODEL), "sha256": sha(L_MODEL)},
                        "L_cmean": {"path": rel(os.path.join(INSTR, "instrument_L_cmean.csv")),
                                    "sha256": sha(os.path.join(INSTR, "instrument_L_cmean.csv"))},
                        "G_coefficients": {"path": rel(G_FROZEN), "sha256": sha(G_FROZEN),
                                           "recovery_report": rel(os.path.join(PREP, "instrument-G.json"))}}
    res["secs"] = round(time.time() - t0, 1)
    dump(res, os.path.join(INSTR, "instrument-L-refit.json"))
    if not res["pass"]:
        raise RuntimeError(f"the frozen L could not be reproduced: {attempts}")


def load_l():
    d = pickle.load(open(L_MODEL, "rb"))
    return d["model"], d["cmean"]


# ----------------------------------------------------------------------------------------------- B2 panel builders
def b2_hours():
    return pd.date_range(B2_P0, B2_END - pd.Timedelta(hours=1), freq="h")


def local_exposure(hs, tz, hours):
    """panel.local_exposure on the given local-hour range (UTC hourly means -> county local wall clock)."""
    utc = pd.date_range(hours[0] - pd.Timedelta(hours=14), hours[-1] + pd.Timedelta(hours=14), freq="h")
    s = hs.reindex(utc)
    s = s.fillna(0.0)
    loc = s.index.tz_localize("UTC").tz_convert(tz).tz_localize(None)
    s = pd.Series(s.values, index=loc).groupby(level=0).mean()
    return s.reindex(hours).ffill()


def b2_weather(fl):
    a = pd.read_parquet(WEATHER_DEV)
    a = a[a.fips.isin(fl) & (a.date >= B2_P0.normalize()) & (a.date <= pd.Timestamp("2024-12-31"))]
    b = pd.read_parquet(WEATHER25)
    b = b[b.fips.isin(fl) & (b.date >= pd.Timestamp("2025-01-01"))]
    return pd.concat([a, b], ignore_index=True).set_index(["fips", "date"]).sort_index()


def prep_b2():
    """B2 exposure panel with the panel.build rules: county local hours, fraction out = customers out / MCC, non-outage
    hour = fraction < 0.5% at every hour within +/- 72 h; calendar and weather features; frozen-G predictions."""
    t0 = time.time()
    fl = b2_counties()
    H = b2_hours()
    h, ngaps = xp.load_hourly_2024_2025()
    h = h[h.fips.isin(fl)]
    hg = dict(tuple(h.groupby("fips")))
    del h
    cty = counties().set_index("fips")
    cust = mcc()
    dates = H.normalize()
    hol = set()
    for yy in (2024, 2025):
        hol |= set(pd.Timestamp(d) for d in holidays.US(years=yy).keys())
    w = b2_weather(fl)
    wf_ = set(w.index.get_level_values(0))
    parts = []
    for f in fl:
        hs = hg[f].set_index("hour").out if f in hg else pd.Series(dtype=float)
        out = local_exposure(hs, cty.loc[f, "tzid"], H).values.astype(np.float64)
        frac = out / cust.get(f, np.nan)
        rmax = pd.Series(frac).rolling(145, center=True, min_periods=145).max().values
        df = pd.DataFrame({"fips": np.int32(f), "hour": H, "out": out.astype(np.float32), "frac": frac.astype(np.float32),
                           "nonout": rmax < 0.005, "how": (H.dayofweek * 24 + H.hour).values.astype(np.int16),
                           "month": H.month.values.astype(np.int8), "doy": H.dayofyear.values.astype(np.int16),
                           "holiday": dates.isin(hol),
                           "trend": ((H - pd.Timestamp("2019-01-01")).days.values / 365.25).astype(np.float32)})
        for v in ins.WX:
            df[v] = w.loc[f][v].reindex(dates).values.astype(np.float32) if f in wf_ else np.float32(np.nan)
        parts.append(df)
    ex = pd.concat(parts, ignore_index=True)
    os.makedirs(os.path.dirname(B2_EXPOSURE), exist_ok=True)
    ex.to_parquet(B2_EXPOSURE, index=False)
    m = load_g()
    muG = np.concatenate([ins.predict_g(m, ex.iloc[i:i + 2_000_000]) for i in range(0, len(ex), 2_000_000)]).astype(np.float32)
    pd.DataFrame({"muG": muG}).to_parquet(B2_PREDG, index=False)
    y25 = (ex.hour >= pd.Timestamp("2025-01-01")).values
    res = {"label": LABELS["PREP"], "step": "prep_b2", "counties": len(fl), "hours_per_county": len(H),
           "local_hours": [str(H[0]), str(H[-1])], "block_hours_2025": int(nhours("2025-01-01", B2_END)),
           "eaglei_gap_hours_2024_2025": ngaps,
           "counties_in_frozen_G_levels": int(np.isin(fl, list(m["levels"]["fips"])).sum()),
           "counties_in_development_panel": int(np.isin(fl, dev_panel_fips()).sum()),
           "nonout_share_2025": float(ex.nonout.values[y25].mean()),
           "weather_missing_share_2025": {v: float(np.isnan(ex[v].values[y25]).mean()) for v in ins.WX},
           "muG_finite_share_2025": float(np.isfinite(muG[y25]).mean()),
           "files": {"exposure": rel(B2_EXPOSURE), "frozen_G": rel(B2_PREDG)}, "secs": round(time.time() - t0, 1)}
    dump(res, os.path.join(PREP, "b2-exposure.json"))


def ai_daily(dirs, years):
    """panel.allinc_daily over the given folders and file years."""
    parts = []
    for d in dirs:
        if not os.path.exists(d):
            continue
        for fn in os.listdir(d):
            f, yy = map(int, fn[:-5].split("_"))
            if yy not in years:
                continue
            rows_ = json.load(open(os.path.join(d, fn)))
            if rows_:
                dd = pd.DataFrame(rows_)
                dd["date"] = pd.to_datetime(dd.INC_DATE, unit="ms", errors="coerce") if pd.api.types.is_numeric_dtype(dd.INC_DATE) \
                    else pd.to_datetime(dd.INC_DATE, errors="coerce")
                dd["fips"] = f
                parts.append(dd[["fips", "date", "n"]])
    return pd.concat(parts).groupby(["fips", "date"]).n.sum()


def ai_features(fl, H, ai):
    """panel.build's all-incident lags: count 7 days earlier, and its 7- and 28-day trailing means."""
    dates = H.normalize()
    rng_ = pd.date_range(dates[0] - pd.Timedelta(days=60), dates[-1])
    out = {k: np.full((len(fl), len(H)), np.nan, np.float32) for k in ("ai_lag7", "ai_lag7_7d", "ai_lag7_28d")}
    have = set(ai.index.get_level_values(0))
    for i, f in enumerate(fl):
        aic = ai.loc[f] if f in have else pd.Series(dtype=float)
        dd = pd.Series(aic).reindex(rng_, fill_value=0.0)
        out["ai_lag7"][i] = dd.shift(7).reindex(dates).values.astype(np.float32)
        out["ai_lag7_7d"][i] = dd.shift(7).rolling(7).mean().reindex(dates).values.astype(np.float32)
        out["ai_lag7_28d"][i] = dd.shift(7).rolling(28).mean().reindex(dates).values.astype(np.float32)
    return out


def b2_y(fl, H, rows):
    """Type-353 counts per county x local hour from assigned NFIRS rows (panel.build)."""
    rows = rows.dropna(subset=["fips", "hour"])
    ycnt = rows.assign(fips=rows.fips.astype(int)).groupby(["fips", "hour"]).size()
    y = np.zeros((len(fl), len(H)), np.float32)
    have = set(ycnt.index.get_level_values(0))
    for i, f in enumerate(fl):
        if f in have:
            yc = ycnt.loc[f]
            idx = H.get_indexer(yc.index)
            ok = idx >= 0
            y[i, idx[ok]] = yc.values[ok]
    return y


def t_instrument(y, nonout):
    """panel.build's T: mean of y at the same hour-of-week over the previous 4 weeks' non-outage hours, else the
    previous 12 weeks."""
    T = np.full(y.shape, np.nan, np.float32)
    for i in range(y.shape[0]):
        ym = np.where(nonout[i], y[i], np.nan)
        lags = np.full((12, y.shape[1]), np.nan)
        for k in range(1, 13):
            lags[k - 1, 168 * k:] = ym[:-168 * k]
        with np.errstate(invalid="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            t4 = np.nanmean(lags[:4], axis=0)
            t12 = np.nanmean(lags, axis=0)
        T[i] = np.where(np.isnan(t4), t12, t4).astype(np.float32)
    return T


def dev_rows_since(t0):
    return pq.read_table(ROWS353_DEV, columns=["fips", "hour"], filters=[("hour", ">=", pd.Timestamp(t0))]).to_pandas()


def build_b2_panel(rows_2025, allinc_dirs, lm, cmean, out_dir):
    """B2 panel (fips, hour, y, out, frac, nonout) and predictions (muT, muTf, muG, muL) on the exposure panel.
    rows_2025: assigned 2025 type-353 rows (fips, hour); allinc_dirs: daily all-incident pulls (2024 and 2025)."""
    t0 = time.time()
    ex = pd.read_parquet(B2_EXPOSURE)
    fl = sorted(ex.fips.unique().tolist())
    H = b2_hours()
    n = len(H)
    assert len(ex) == len(fl) * n
    rows = pd.concat([dev_rows_since(B2_P0), rows_2025[["fips", "hour"]]], ignore_index=True)
    y = b2_y(fl, H, rows)
    nonout = ex.nonout.values.reshape(len(fl), n)
    T = t_instrument(y, nonout)
    ai = ai_features(fl, H, ai_daily(allinc_dirs, (2024, 2025)))
    feat = ex[["fips", "how", "doy", "holiday", "trend"] + ins.WX].copy()
    feat["T"] = T.ravel()
    for k, v in ai.items():
        feat[k] = v.ravel()
    feat["cmean"] = feat.fips.map(cmean).astype(float)
    has = feat.cmean.notna().values
    muL = np.full(len(feat), np.nan)
    muL[has] = lm.predict(feat.loc[has, ins.LF].astype(float).values)
    muT = T.ravel().astype(np.float64)
    floor = np.maximum(0.1 * feat.cmean.values, 1e-4)
    muTf = np.where(np.isfinite(muT), np.maximum(muT, floor), np.nan)
    muG = pd.read_parquet(B2_PREDG).muG.values
    os.makedirs(out_dir, exist_ok=True)
    pn = ex[["fips", "hour"]].copy()
    pn["y"] = y.ravel()
    for c in ("out", "frac", "nonout"):
        pn[c] = ex[c].values
    pp, pr_ = os.path.join(out_dir, "panel.parquet"), os.path.join(out_dir, "predictions.parquet")
    pn.to_parquet(pp, index=False)
    pd.DataFrame({"muT": muT.astype(np.float32), "muTf": muTf.astype(np.float32), "muG": muG.astype(np.float32),
                  "muL": muL.astype(np.float32)}).to_parquet(pr_, index=False)
    b = (ex.hour >= pd.Timestamp("2025-01-01")).values
    return {"panel": rel(pp), "predictions": rel(pr_), "counties": len(fl), "hours_per_county": n,
            "y_total_2025": float(y.ravel()[b].sum()), "finite_share_2025": {
                k: float(np.isfinite(v[b]).mean()) for k, v in (("muT", muT), ("muG", muG), ("muL", muL))},
            "all_three_finite_share_2025": float((np.isfinite(muT) & np.isfinite(muG) & np.isfinite(muL))[b].mean()),
            "secs": round(time.time() - t0, 1)}


def prep_shadow(a="2024-09-01", b="2024-12-28"):
    """Checks the B2 builders on development hours: exposure, T (from 2024 type-353 rows), all-incident lags, weather,
    calendar and frozen G of the B2 exposure panel must equal the development panel and predictions for every
    development-panel county among the B2 counties, local hours [a, b). The development panel filled UTC hours after
    2024-12-31 23:00 with zero outage (no 2025 exposure loaded), which moves its non-outage flag up to 72 h earlier in
    counties west of UTC; b stops 72 h before that edge. a leaves 12 weeks of T lags and 35 days of all-incident lags."""
    t0 = time.time()
    ex = pd.read_parquet(B2_EXPOSURE)
    fl = sorted(ex.fips.unique().tolist())
    H = b2_hours()
    n = len(H)
    pf = dev_panel_fips()
    common = [f for f in fl if f in set(pf.tolist())]
    y = b2_y(fl, H, dev_rows_since(B2_P0)[lambda d: d.hour < pd.Timestamp("2025-01-01")])
    nonout = ex.nonout.values.reshape(len(fl), n)
    T = t_instrument(y, nonout)
    ai = ai_features(fl, H, ai_daily((os.path.join(SCR, "allinc"), ALLINC_X), (2024,)))
    muG = pd.read_parquet(B2_PREDG).muG.values.reshape(len(fl), n)
    sel = (H >= pd.Timestamp(a)) & (H < pd.Timestamp(b))
    cols = ["out", "frac", "nonout", "T", "ai_lag7", "ai_lag7_7d", "ai_lag7_28d", "how", "month", "doy", "holiday",
            "trend"] + ins.WX
    dv = pq.read_table(PANEL_DEV, columns=["fips", "hour"] + cols,
                       filters=[("hour", ">=", pd.Timestamp(a)), ("hour", "<", pd.Timestamp(b))]).to_pandas()
    nh = int(sel.sum())
    dv = dv[dv.fips.isin(common)].sort_values(["fips", "hour"]).reset_index(drop=True)
    assert len(dv) == len(common) * nh
    ix = np.array([fl.index(f) for f in common])
    mine = {c: ex[c].values.reshape(len(fl), n)[ix][:, sel].ravel() for c in cols if c in ex}
    mine["T"] = T[ix][:, sel].ravel()
    for k, v in ai.items():
        mine[k] = v[ix][:, sel].ravel()
    checks = {}
    for c in cols:
        u, v = mine[c], dv[c].values
        eq = (u == v) | (pd.isna(u) & pd.isna(v)) if u.dtype.kind == "f" else (u == v)
        checks[c] = {"rows": int(len(u)), "mismatches": int((~eq).sum())}
    t = pq.read_table(PRED_DEV, columns=["muG"]).column("muG").to_numpy().reshape(-1, DEV_DEFAULTS["NHP"])
    pos = np.searchsorted(pf, common)
    h0 = nhours("2019-01-01", a)
    ref = t[pos][:, h0:h0 + nh].ravel()
    mg = muG[ix][:, sel].ravel()
    fin = np.isfinite(ref)
    checks["muG_frozen"] = {"rows": int(len(ref)), "finite_pattern_mismatches": int((np.isfinite(mg) != fin).sum()),
                            "max_relative_difference": float(np.abs(mg[fin].astype(float) / ref[fin] - 1).max()),
                            "share_bitwise_equal": float((mg[fin] == ref[fin]).mean())}
    ok = all(v.get("mismatches", 0) == 0 for k, v in checks.items() if k != "muG_frozen") and \
        checks["muG_frozen"]["finite_pattern_mismatches"] == 0 and checks["muG_frozen"]["max_relative_difference"] <= 1e-6
    res = {"label": LABELS["PREP"], "step": "prep_shadow", "method": prep_shadow.__doc__.replace("\n", " "),
           "window_local_hours": [a, b], "b2_counties": len(fl), "counties_compared": len(common), "checks": checks,
           "pass": bool(ok), "secs": round(time.time() - t0, 1)}
    dump(res, os.path.join(PREP, "b2-shadow-check.json"))


# ----------------------------------------------------------------------------------------------- prep: windows, warnings
def prep_windows():
    """strengthen.build_windows3 for B1 and B2 (exposure, events, eligibility, DQ rule; no outcome)."""
    res = {"label": LABELS["PREP"], "step": "prep_windows",
           "share20_cutpoints_frozen_from_development": dev_cut()}
    for b in ("B1", "B2"):
        over = {"PANEL": B2_EXPOSURE, "PRED": None} if b == "B2" else {}
        S.set_block(**block_cfg(b, os.path.join(PREP, b), os.path.join(XPREP, b), LABEL=LABELS["PREP"], **over))
        S.build_windows3()
        w = pd.read_parquet(os.path.join(S.XS, "windows3.parquet"))
        ws = S.select3(w)
        O = ws[ws.role == "O"]
        el, _ = S.eligibility()
        _, ev = S.load_events()
        res[b] = {"events_pilot_definition": int(ev.pilot.sum()),
                  "events_with_dq_pass_outage_window": int(O.event_id.nunique()),
                  "events_with_placebo_window": int(ws[ws.role == "P"].event_id.nunique()),
                  "outage_windows_dq_pass": int(len(O)), "placebo_windows_primary": int((ws.role == "P").sum()),
                  "outage_counties": int(O.fips.nunique()),
                  "eligible_counties_by_year": {int(y): int(sum(1 for (f, yy), (ok, _) in el.items() if ok and yy == y))
                                                for y in S.YEARS},
                  "customers_out_peak_sum": float(O.peak_out.sum()),
                  "windows3_json": rel(os.path.join(S.OUT, "windows3.json"))}
    dump(res, os.path.join(PREP, "windows.json"))


def _warn_rows_primary(w):
    O = S.select3(w)
    O = O[O.role == "O"]
    return O[["event_id", "fips", "onset_utc"]].rename(columns={"onset_utc": "onset"})


def load_warnings():
    return pd.read_parquet(WARN, columns=["fips", "phenomena", "utc_issue", "utc_expire", "never_active"])


def warn_coverage(c, t0, t1):
    """warnings_full.assert_coverage: fail closed if a spanned month has < 25% of the median monthly county rows."""
    mon = c.groupby(c.utc_issue.dt.to_period("M")).size()
    need = pd.period_range(t0.to_period("M"), t1.to_period("M"), freq="M")
    got = mon.reindex(need, fill_value=0)
    thr = 0.25 * float(mon.median())
    bad = got[got < thr]
    if len(bad):
        raise AssertionError(f"warnings coverage gap: {bad.to_dict()} (threshold {thr:.0f} county rows/month)")
    return {"months_checked": int(len(need)), "min_county_rows_in_a_month": int(got.min()), "threshold": thr}


def classify_warnings(rows, c, hours=12):
    """Events of `rows` (event_id, fips, onset UTC) with no active NWS warning (VTEC significance W) in any listed county
    overlapping onset +/- hours (the warnings_full.classify overlap rule)."""
    wc = c[~c.never_active & c.fips.isin(rows.fips.unique())]
    byc = {f: g for f, g in wc.groupby("fips")}
    nonw, why = [], {}
    for e, g in rows.groupby("event_id", sort=True):
        hit = []
        for r in g.itertuples():
            gg = byc.get(r.fips)
            if gg is None:
                continue
            a, b = r.onset - pd.Timedelta(hours=hours), r.onset + pd.Timedelta(hours=hours)
            m = (gg.utc_issue <= b) & (gg.utc_expire >= a)
            if m.any():
                hit += gg.loc[m, "phenomena"].tolist()
        if hit:
            why[int(e)] = sorted(set(hit))
        else:
            nonw.append(int(e))
    return nonw, why


def warning_block(w, ep, c):
    """Prereg subgroup: events with no NWS warning in any outage county (DQ-pass eligible episode county, the DiD's
    outage windows) within +/- 12 h of that county's recorded onset. Sensitivity: all episode counties of the event,
    every episode onset (pilot S3 rule)."""
    rows = _warn_rows_primary(w)
    ids = sorted(rows.event_id.unique())
    epp = ep[ep.event_id.isin(ids)][["event_id", "fips", "onset"]]
    cov = warn_coverage(c, epp.onset.min() - pd.Timedelta(hours=12), epp.onset.max() + pd.Timedelta(hours=12))
    nonw, why = classify_warnings(rows, c)
    nonw_s3, _ = classify_warnings(epp, c)
    nonw_rf, _ = classify_warnings(rows, c[c.phenomena != RED_FLAG])
    return {"definition": warning_block.__doc__.replace("\n", " "), "coverage": cov, "events": len(ids),
            "no_active_warning_events": nonw, "n_no_active_warning": len(nonw),
            "A1_9_red_flag_ignored": {"definition": f"as above, ignoring red-flag warnings (VTEC {RED_FLAG}.W) in every "
                                                    "block (Amendment A1.9 sensitivity beside S2)",
                                      "no_active_warning_events": nonw_rf, "n_no_active_warning": len(nonw_rf)},
            "sensitivity_all_episode_counties": nonw_s3, "n_sensitivity_all_episode_counties": len(nonw_s3),
            "warning_phenomena_event_counts": pd.Series([p for v in why.values() for p in v]).value_counts().to_dict(),
            "warnings_table_sha256": sha(WARN)}


def window_warned(ws, c, hours=12):
    """Per window: any active NWS warning (VTEC W) in the window's county overlapping its onset +/- hours."""
    wc = c[~c.never_active & c.fips.isin(ws.fips.unique())]
    byc = {f: g for f, g in wc.groupby("fips")}
    out = np.zeros(len(ws), bool)
    for i, (f, on) in enumerate(zip(ws.fips.values, ws.onset_utc)):
        g = byc.get(f)
        if g is not None:
            a, b = on - pd.Timedelta(hours=hours), on + pd.Timedelta(hours=hours)
            out[i] = bool(((g.utc_issue <= b) & (g.utc_expire >= a)).any())
    return out


def hazard_matched(ws, X, Sx, c, seed):
    """Amendment A1.4: placebo windows restricted to those whose NWS warning status (any VTEC W within +/- 12 h of
    the window's onset) equals the event's (warned if any outage-county window is warned); events left without a
    placebo window use the pooled placebo rho (event_rho fallback). Reported, not a claim rule."""
    warn_coverage(c, ws.onset_utc.min() - pd.Timedelta(hours=12), ws.onset_utc.max() + pd.Timedelta(hours=12))
    wd = window_warned(ws, c)
    isO = (ws.role == "O").values
    evw = pd.Series(wd[isO]).groupby(ws.event_id.values[isO]).any()
    ew = ws.event_id.map(evw).fillna(False).values.astype(bool)
    keep = isO | (wd == ew)
    wk = ws[keep].reset_index(drop=True)
    Xk, Sk = {k: v[keep] for k, v in X.items()}, {k: v[keep] for k, v in Sx.items()}
    E = int(wk[wk.role == "O"].event_id.nunique())
    W = S.boot_weights(E, seed)
    names = list(X)
    out = {"definition": " ".join(hazard_matched.__doc__.split()), "seed": seed, "n_events": E,
           "events_warned": int(evw.sum()), "events_not_warned": int((~evw).sum()),
           "placebo_windows_total": int((~isO).sum()), "placebo_windows_kept": int((~isO & keep).sum()),
           "placebo_windows_warned": int((~isO & wd).sum()),
           "events_without_placebo_after_matching": int(E - wk[wk.role == "P"].event_id.nunique())}
    for mode in ("event_rho", "eb_rho"):
        rep = S.did_report(S.did_fit(wk, Xk, Sk, W, mode=mode), names)
        out[mode] = {nm: rep[nm]["per_100k_customers_out"] for nm in names}
    return out


def prep_warnings():
    c = load_warnings()
    res = {"label": LABELS["PREP"], "step": "prep_warnings"}
    for b in ("B1", "B2"):
        w = pd.read_parquet(os.path.join(XPREP, b, "windows3.parquet"))
        ep, _ = b1_events() if b == "B1" else b2_events()
        res[b] = warning_block(w, ep, c)
    res["pooled_no_active_warning_events"] = res["B1"]["n_no_active_warning"] + res["B2"]["n_no_active_warning"]
    res["pooled_no_active_warning_events_red_flag_ignored"] = sum(res[b]["A1_9_red_flag_ignored"]["n_no_active_warning"]
                                                                  for b in ("B1", "B2"))
    res["prereg_minimum_events"] = 10
    dump(res, os.path.join(PREP, "no-active-warning.json"))


# ----------------------------------------------------------------------------------------------- block pipeline
def save_windows(prefix, ws, X, Sx):
    ws.to_parquet(prefix + ".parquet", index=False)
    np.savez_compressed(prefix + ".npz", **{f"X_{k}": v for k, v in X.items()}, **{f"S_{k}": v for k, v in Sx.items()})


def load_windows(prefix):
    ws = pd.read_parquet(prefix + ".parquet")
    z = np.load(prefix + ".npz")
    return ws, {k[2:]: z[k] for k in z.files if k.startswith("X_")}, {k[2:]: z[k] for k in z.files if k.startswith("S_")}


def save_pooled_inputs():
    """Window-level excess and scale matrices of the block (the inputs of strengthen.did_fit), saved for the pooled
    B1 + B2 estimands, and checked to reproduce the block's item-3 and item-6 pooled results exactly."""
    fips = S.panel_fips()
    y = S.outcome353(fips)
    mu = S.preds()
    w = pd.read_parquet(os.path.join(S.XS, "windows3.parquet"))
    out = {}
    for tag, kw in (("primary", {}), ("no_dq_rule", {"use_dq": False}), ("placebo_radius_150km", {"radius": 150.0})):
        ws = S.select3(w, **kw)
        X, Sx, ok, _ = S.window_values(ws, y, mu)
        save_windows(os.path.join(S.XS, f"pool_353_{tag}"), ws, X, Sx)
        out[tag] = {"windows": int(len(ws)), "events": int(ws[ws.role == "O"].event_id.nunique())}
    ws, X, Sx = load_windows(os.path.join(S.XS, "pool_353_primary"))
    meta = S.event_meta(sorted(ws[ws.role == "O"].event_id.unique()))
    dump(meta, os.path.join(S.XS, "pool_meta.json"))
    x3 = json.load(open(os.path.join(S.OUT, "item3_did.json")))
    W = S.boot_weights(ws[ws.role == "O"].event_id.nunique(), SEED + 300)
    chk = {}
    for mode in S.ESTIMATORS:
        chk[f"353_{mode}"] = compare_json(rt(S.did_report(S.did_fit(ws, X, Sx, W, mode=mode), list(X))), x3[mode]["pooled"])
    del y, mu
    A, cover, _ = S.load_med(fips)
    nonout = S.exposure(("nonout",))["nonout"][:, S.H0:S.H0 + S.NH3] & cover
    wx, hol = S.weather_arrays(fips)
    wsc, X, Sx, _ = S.med_windows(S.select3(w), A["321"], nonout, wx, hol)
    save_windows(os.path.join(S.XS, "pool_321"), wsc, X, Sx)
    x6 = json.load(open(os.path.join(S.OUT, "item6_medical.json")))
    W = S.boot_weights(wsc[wsc.role == "O"].event_id.nunique(), SEED + 600)
    for mode in S.ESTIMATORS:
        chk[f"321_{mode}"] = compare_json(rt(S.did_report(S.did_fit(wsc, X, Sx, W, mode=mode), S.MED_INSTR)),
                                          x6["321"][mode]["pooled"])
    out["321"] = {"windows": int(len(wsc)), "events": int(wsc[wsc.role == "O"].event_id.nunique())}
    return {"sets": out, "reproduce_block_results": chk,
            "pass": bool(all(v["differences"] == 0 for v in chk.values()))}


def run_block_core(name, cfg, window_filter=None):
    """Frozen development steps on one block: windows (item-3 windows, DQ rule), item 3, item 5, item 6; then the saved
    pooled inputs, the no-active-warning classification and the Amendment A1 outputs. window_filter (A1.1): windows
    kept (boolean per windows3 row), applied after the windows step."""
    if name in ("B1", "B2") and name not in _UNSEALED:
        raise PermissionError(f"block {name} is sealed")
    S.set_block(**cfg)
    rec = {"block": name, "label": cfg["LABEL"], "started_utc": now(), "steps_secs": {}}
    for step, fn in (("windows", S.build_windows3), ("did", S.item3), ("ruh", S.item5), ("med", S.item6)):
        t1 = time.time()
        log(name, step)
        fn()
        if step == "windows" and window_filter is not None:
            p = os.path.join(S.XS, "windows3.parquet")
            w = pd.read_parquet(p)
            keep = np.asarray(window_filter(w), bool)
            w[keep].reset_index(drop=True).to_parquet(p, index=False)
            rec["window_filter"] = {"windows": int(len(w)), "kept": int(keep.sum())}
        rec["steps_secs"][step] = round(time.time() - t1, 1)
    rec["pooled_inputs"] = save_pooled_inputs()
    w = pd.read_parquet(os.path.join(S.XS, "windows3.parquet"))
    ep, _ = S.load_events()
    nw = warning_block(w, ep, load_warnings())
    dump({"label": cfg["LABEL"], **nw}, os.path.join(S.OUT, "no-active-warning.json"))
    rec["no_active_warning_events"] = nw["n_no_active_warning"]
    rec["a1_reproduces_item3"] = a1_block(name)["reproduces_item3"]
    rec["completed_utc"] = now()
    dump(rec, os.path.join(S.OUT, "block-run.json"))
    return rec


def staging_table(ws, y, frozen):
    """County onsets (outage windows of the primary selection) with the frozen rule's inputs and predictions: obs6
    (observed 353 in k = 0..5), B6, OUT0, E6 and E6x. Counties without a frozen cmean get B6 = 0 (excess-only rule)."""
    O = ws[ws.role == "O"].reset_index(drop=True)
    Y = S.wmat(y, O.ci.values, O.t0.values)
    k6 = (S.KS >= 0) & (S.KS <= 5)
    O["obs6"] = np.nansum(Y[:, k6], 1)
    cut = frozen["share20_cutpoints"]
    tier = np.where(O.share20.values <= cut["q33"], 0, np.where(O.share20.values <= cut["q67"], 1, 2))
    if not np.array_equal(tier, O.tier.values.astype(int)):
        raise AssertionError("share20 tiers differ from the frozen cutpoints")
    O["night"] = (O.band == 0).astype(int)
    O["cell"] = O.tier.astype(int).astype(str) + "_" + O.night.astype(str)
    O["how0"] = [(pd.Timestamp(t).dayofweek * 24 + pd.Timestamp(t).hour) for t in O.onset_local]
    prof = np.array(frozen["profile_how"], float)
    cm = O.fips.map({int(k): v for k, v in frozen["cmean_by_county"].items()}).astype(float).values
    has = np.isfinite(cm)
    O["B6"] = np.where(has, cm, 0.0) * np.array([prof[[(h + q) % 168 for q in range(6)]].sum() for h in O.how0])
    O["out0"] = O.out0.fillna(0.0)
    O["r"] = O.cell.map(frozen["r_per_100k_out0"])
    O["E6"] = O.B6 + O.out0 / 1e5 * O.r
    O["E6x"] = O.out0 / 1e5 * O.r
    return O, has


def score_staging(ws, y, frozen, seed=SEED + 501):
    """One-time scoring of the frozen staging rule (staging-rule-frozen.json) at the block's county onsets (outage
    windows of the primary selection). Counties without a frozen cmean are scored with the excess-only rule."""
    O, has = staging_table(ws, y, frozen)
    ev_u = np.array(sorted(O.event_id.unique()))
    gi = pd.Series(np.arange(len(ev_u)), index=ev_u)[O.event_id].values
    Wb = S.boot_weights(len(ev_u), seed)
    perf = {"primary_E6": S.staging_perf(O, O.E6.values, gi, len(ev_u), Wb),
            "excess_only": S.staging_perf(O, O.E6x.values, gi, len(ev_u), Wb)}
    p = perf["primary_E6"]
    oe, dif = p["triggered"]["O_over_E"]["ci95"], p["share_difference_triggered_minus_not"]["ci95"]
    succ = bool(oe[0] is not None and oe[0] <= 1 <= oe[1] and dif[0] is not None and dif[0] > 0)
    return {"rule_file": rel(STAGING), "rule_sha256": sha(STAGING), "n_county_onsets": int(len(O)),
            "n_events": int(len(ev_u)), "counties_without_frozen_cmean_scored_excess_only":
                sorted(int(f) for f in O.fips[~has].unique()),
            "onsets_without_frozen_cmean": int((~has).sum()), "performance": perf,
            "success_criteria": frozen["scoring_2025"]["success"],
            "success": {"O_over_E_ci_contains_1": bool(oe[0] is not None and oe[0] <= 1 <= oe[1]),
                        "share_difference_ci_above_0": bool(dif[0] is not None and dif[0] > 0), "rule_succeeds": succ}}


def _q(x, *path):
    for p in path:
        x = x[p]
    return x


def block_summary(out):
    x3 = json.load(open(os.path.join(out, "item3_did.json")))
    x5 = json.load(open(os.path.join(out, "item5_rescue_unit_hours.json")))
    x6 = json.load(open(os.path.join(out, "item6_medical.json")))
    nw = json.load(open(os.path.join(out, "no-active-warning.json")))
    a1 = json.load(open(os.path.join(out, "a1-block.json")))
    prim = x3[PRIM_MODE]["pooled"][PRIM_INSTR]
    pt = x3[PRIM_MODE]["pretrend"][PRIM_INSTR]
    pa = a1["primary_event_rho_L_per_100k_customers_out"]
    lo = pa["ci95"][0]
    r4 = pt["joint_wald_p"] > 0.05
    res = {"primary_event_rho_L_per_100k_customers_out": prim["per_100k_customers_out"],
           "primary_interval_method": pa["interval_method"], "primary_ci95_used": pa["ci95"],
           "primary_ci95_percentile": pa["ci95_percentile"], "primary_ci95_bca": pa["ci95_bca"],
           "primary_p_two_sided": pa["p_two_sided"], "p_value_method": a1["p_value_method"],
           "primary_offset_shift_A2_2": pa["offset_shift"], "primary_est_shifted": pa["est_shifted"],
           "primary_ci95_unshifted": pa["ci95_unshifted"], "primary_p_two_sided_unshifted": pa["p_two_sided_unshifted"],
           "coverage_below_0.90_disclosed": a1.get("coverage_below_0.90_disclosed"),
           "calibration_A2_3": a1.get("calibration_A2_3"),
           "A1_3_bounds": a1["A1_3_bounds"], "A1_6_two_clock": a1["A1_6_two_clock"],
           "A1_4_hazard_matched_event_rho_L": a1["A1_4_hazard_matched_placebo"]["event_rho"][PRIM_INSTR],
           "lower_bound_gt_0": bool(lo is not None and lo > 0),
           "R4_pretrend_joint_wald_p_-24_-7": pt["joint_wald_p"], "R4_pass_p_gt_0.05": bool(r4),
           "interpretable": bool(r4),
           "level_shift_adjusted_per_100k_customers_out": prim["level_shift_adjusted_per_100k_customers_out"],
           "n_events": x3["n_events"], "n_outage_windows": x3["n_outage_windows"],
           "n_placebo_windows": x3["n_placebo_windows"],
           "customers_out_peak_sum": x3[PRIM_MODE]["pooled"]["customers_out_peak_sum"],
           "events_using_pooled_rho_in_0_23h": x3["events_using_pooled_rho_in_0_23h"],
           "instruments_event_rho_per_100k": {k: x3[PRIM_MODE]["pooled"][k]["per_100k_customers_out"] for k in ("T", "G", "L")},
           "estimators_L_per_100k": {m: x3[m]["pooled"]["L"]["per_100k_customers_out"] for m in S.ESTIMATORS},
           "sensitivities_L_per_100k": {t: {m: x3["sensitivities"][t][m]["L"]["per_100k_customers_out"]
                                            for m in ("event_rho", "eb_rho")}
                                        for t in ("no_dq_rule", "placebo_radius_150km")},
           "leverage_event_rho_L": {k: x3[PRIM_MODE]["leverage_robust"]["L"][k]
                                    for k in ("loeo_per_100k", "median_event_rate_per_100k", "median_event_rate_per_100k_N_ge_10k")},
           "density_T3_minus_T1_event_rho_per_100k": {k: x3[PRIM_MODE]["strata"]["share20_tertile"][f"diff_T3_minus_T1_{k}"]
                                                      for k in ("T", "G", "L")},
           "rescue_unit_hours_event_rho_per_100k": {k: x5["rescue_unit_hours"]["pooled"][k]["per_100k_customers_out"]
                                                    for k in ("T", "G", "L")},
           "ems_321": {m: {"per_100k_Gm": x6["321"][m]["pooled"]["Gm"]["per_100k_customers_out"],
                           "pretrend_Gm": {kk: x6["321"][m]["pretrend"]["Gm"][kk] for kk in ("joint_wald_p", "pass")}}
                       for m in ("event_rho", "eb_rho")},
           "ems_321_events": x6["321"]["n_events"],
           "drift": x6.get("drift"),
           "no_active_warning_events": nw["n_no_active_warning"],
           "no_active_warning_events_red_flag_ignored": nw["A1_9_red_flag_ignored"]["n_no_active_warning"]}
    return res


# ----------------------------------------------------------------------------------------------- pooled estimands
def _concat(sets):
    ws = pd.concat([s[0] for s in sets], ignore_index=True)
    X = {k: np.concatenate([s[1][k] for s in sets]) for k in sets[0][1]}
    Sx = {k: np.concatenate([s[2][k] for s in sets]) for k in sets[0][2]}
    ids = [set(s[0].event_id) for s in sets]
    assert sum(len(i) for i in ids) == len(set().union(*ids)), "event ids collide across blocks"
    return ws, X, Sx


def pooled_353(sets, seed, meta):
    ws, X, Sx = _concat(sets)
    W = S.boot_weights(ws[ws.role == "O"].event_id.nunique(), seed)
    return {mode: S.item3_block(ws, X, Sx, W, list(X), meta, mode)[0] for mode in S.ESTIMATORS}


def pooled_sens(tagsets, seed):
    out = {}
    for tag, sets in tagsets.items():
        ws, X, Sx = _concat(sets)
        E = ws[ws.role == "O"].event_id.nunique()
        W = S.boot_weights(E, seed)
        out[tag] = {"n_events": int(E), "n_outage_windows": int((ws.role == "O").sum()),
                    "n_placebo_windows": int((ws.role == "P").sum())}
        for mode in ("event_rho", "eb_rho"):
            rep = S.did_report(S.did_fit(ws, X, Sx, W, mode=mode), list(X))
            out[tag][mode] = {nm: {kk: rep[nm][kk] for kk in ("total_excess", "mean_per_event", "per_100k_customers_out",
                                                               "pre_period_-24_-7")} for nm in X}
    return out


def pooled_did(sets, seed, names, modes=S.ESTIMATORS, keep=None):
    ws, X, Sx = _concat(sets)
    if keep is not None:
        m = ws.event_id.isin(keep).values
        ws, X, Sx = ws[m].reset_index(drop=True), {k: v[m] for k, v in X.items()}, {k: v[m] for k, v in Sx.items()}
    W = S.boot_weights(ws[ws.role == "O"].event_id.nunique(), seed)
    out = {}
    for mode in modes:
        f = S.did_fit(ws, X, Sx, W, mode=mode)
        full, boot, _, _ = S.profile_fit(ws, X, Sx, W, mode)
        out[mode] = {"pooled": S.did_report(f, names), "pretrend": {nm: S.pretrend(full, boot, m) for m, nm in enumerate(names)}}
    return out


def subgroup_primary(sets, seed, keep, method, shift):
    """Primary estimate (event_rho, L) of the pooled events in `keep` with the rule's interval (A2.2: shifted by the
    pooled block's offset); same weights as pooled_did(..., keep=keep) with the same seed."""
    ws, X, Sx = _concat(sets)
    m = ws.event_id.isin(keep).values
    ws, X, Sx = ws[m].reset_index(drop=True), {k: v[m] for k, v in X.items()}, {k: v[m] for k, v in Sx.items()}
    W = S.boot_weights(ws[ws.role == "O"].event_id.nunique(), seed)
    return rate_stats(S.did_fit(ws, X, Sx, W, mode=PRIM_MODE), list(X).index(PRIM_INSTR), method, shift)


def split_sets(prefix, groups):
    ws, X, Sx = load_windows(prefix)
    out = []
    for g in groups:
        m = ws.event_id.isin(g).values
        out.append((ws[m].reset_index(drop=True), {k: v[m] for k, v in X.items()}, {k: v[m] for k, v in Sx.items()}))
    return out


def verdict_rules(R1, R2, R3, R4, b2_uninformative):
    """Prereg verdict; Amendment A1.1: if B2 is uninformative (< 8 events after the completeness rule) the verdict is
    at most 'REPLICATED (B1); 2025 UNINFORMATIVE' (B1 passing R1 and R4), never CONFIRMED."""
    fail = {"B1": (not R1) or (not R4.get("B1")), "B2": (not R2) or (not R4.get("B2"))}
    if b2_uninformative:
        v = "REPLICATED (B1); 2025 UNINFORMATIVE" if not fail["B1"] else "NOT CONFIRMED"
    elif R1 and R2 and R3 and all(R4.values()):
        v = "CONFIRMED"
    elif sum(fail.values()) == 1 and R3:
        v = "PARTIAL"
    else:
        v = "NOT CONFIRMED"
    return v, fail


def _excl0(c):
    return bool(c[0] is not None and (c[0] > 0 or c[1] < 0))


def fixed_sequence(crit):
    """Amendment A1.5: secondary claims in the fixed order S1..S4; a claim is made only if every earlier one was."""
    out, prev = {}, True
    for k, v in crit.items():
        out[k] = {"criterion_met": bool(v), "claim_made": bool(prev and v)}
        prev = out[k]["claim_made"]
    return out


def pooled_core(bdirs, out_path, label, b2_uninformative=False, b2_alt=None, extras_dir=None):
    """Pooled B1 + B2: primary (R3) with its P value, instruments G and T (invariance flag), estimators, no-DQ and
    150 km sensitivities, A1.3 bounds, A1.4 hazard-matched placebo, and the A1.5 fixed-sequence secondary claims
    (S1 density gradient T3 - T1, S2 no-active-warning subgroup, S3 EMS 321 (Gm, EB placebo ratio; pre-trend), S4
    two-clock contrast); A1.9 red-flag-ignored S2 sensitivity; the verdict from the per-block rules. bdirs values of
    None (B2 with no event left by the completeness rule) are left out of the pooled sets."""
    t0 = time.time()
    B = {b: {"out": v[0], "xs": v[1]} for b, v in bdirs.items() if v}
    meta = {}
    for b in B.values():
        meta.update({int(k): v for k, v in json.load(open(os.path.join(b["xs"], "pool_meta.json"))).items()})
        b["summary"] = block_summary(b["out"])
        b["run"] = json.load(open(os.path.join(b["out"], "block-run.json")))
        if not b["run"]["pooled_inputs"]["pass"]:
            raise RuntimeError(f"saved pooled inputs of {b['out']} do not reproduce the block results")
    sets = {t: [load_windows(os.path.join(b["xs"], f"pool_353_{t}")) for b in B.values()]
            for t in ("primary", "no_dq_rule", "placebo_radius_150km")}
    s321 = [load_windows(os.path.join(b["xs"], "pool_321")) for b in B.values()]
    p353 = pooled_353(sets["primary"], POOL_SEEDS["353"], meta)
    sens = pooled_sens({t: sets[t] for t in ("no_dq_rule", "placebo_radius_150km")}, POOL_SEEDS["353_sensitivities"])
    p321 = pooled_did(s321, POOL_SEEDS["321"], S.MED_INSTR)
    method = interval_method("pooled")
    a1 = a1_estimates(_concat(sets["primary"]), _concat(s321), POOL_A1_SEEDS, method, load_warnings(), "pooled")
    pool_shift = a1["primary_event_rho_L_per_100k_customers_out"]["offset_shift"]
    nws = {b: json.load(open(os.path.join(B[b]["out"], "no-active-warning.json"))) for b in B}
    nw_ids = sorted(set().union(*[v["no_active_warning_events"] for v in nws.values()]))
    rf_ids = sorted(set().union(*[v["A1_9_red_flag_ignored"]["no_active_warning_events"] for v in nws.values()]))
    sub = pooled_did(sets["primary"], POOL_SEEDS["no_active_warning"], ["T", "G", "L"], modes=("event_rho",), keep=nw_ids) \
        if len(nw_ids) >= 10 else None
    sub_rf = pooled_did(sets["primary"], A1_SEEDS["no_active_warning_red_flag_ignored"], ["T", "G", "L"],
                        modes=("event_rho",), keep=rf_ids) if len(rf_ids) >= 10 else None
    pa = a1["primary_event_rho_L_per_100k_customers_out"]
    prim = p353[PRIM_MODE]["pooled"][PRIM_INSTR]["per_100k_customers_out"]
    if rt(pa)["est"] != prim["est"] or rt(pa)["ci95_percentile"] != rt(prim)["ci95"]:
        raise AssertionError("pooled A1 primary differs from the pooled item-3 primary")
    r = {b: B[b]["summary"] for b in B}
    R1 = r["B1"]["lower_bound_gt_0"]
    R2 = r["B2"]["lower_bound_gt_0"] if "B2" in r else False
    R3 = bool(pa["ci95"][0] is not None and pa["ci95"][0] >= MATERIALITY)
    R4 = {b: r[b]["R4_pass_p_gt_0.05"] for b in B}
    verdict, fail = verdict_rules(R1, R2, R3, R4, b2_uninformative)
    pl = {k: p353[PRIM_MODE]["pooled"][k]["per_100k_customers_out"]["est"] for k in ("T", "G", "L")}
    inv = {k: 100 * (pl[k] / pl["L"] - 1) for k in ("T", "G")}
    dens = p353[PRIM_MODE]["strata"]["share20_tertile"][f"diff_T3_minus_T1_{PRIM_INSTR}"]
    ems = p321["eb_rho"]
    ems_ci = ems["pooled"]["Gm"]["per_100k_customers_out"]["ci95"]
    ems_pt = ems["pretrend"]["Gm"]
    tc = a1["A1_6_two_clock"]
    s2 = None if sub is None else subgroup_primary(sets["primary"], POOL_SEEDS["no_active_warning"], nw_ids, method, pool_shift)
    s2_rf = None if sub_rf is None else subgroup_primary(sets["primary"], A1_SEEDS["no_active_warning_red_flag_ignored"],
                                                         rf_ids, method, pool_shift)
    crit = {"S1_density_gradient": _excl0(dens["ci95"]),
            "S2_no_active_warning": s2 is not None and _excl0(s2["ci95"]),
            "S3_ems_321": _excl0(ems_ci) and ems_pt["pass"],
            "S4_two_clock": all(q["ci95"][0] is not None and q["ci95"][0] > 0.5
                                for q in (tc["share_353_excess_k_-6_23_event_rho_L"], tc["share_321_excess_k_24_72_eb_rho_Gm"]))}
    seq = fixed_sequence(crit)
    res = {"label": label, "step": "pooled", "blocks": {b: rel(B[b]["out"]) for b in B},
           "seeds": {**POOL_SEEDS, **{f"A1_{k}": v for k, v in POOL_A1_SEEDS.items()},
                     "no_active_warning_red_flag_ignored": A1_SEEDS["no_active_warning_red_flag_ignored"]},
           "primary_pooled_event_rho_L_per_100k_customers_out": prim,
           "primary_pooled_A1": pa, "p_value_method": P_METHOD,
           "coverage_below_0.90_disclosed": coverage_disclosure("pooled"),
           "decision_rules": {"R1_B1_lower_gt_0": bool(R1), "R2_B2_lower_gt_0": bool(R2),
                              "R3_pooled_lower_ge_1.0": R3, "R4_pretrend_p_gt_0.05": R4,
                              "intervals_used": {"B1": r["B1"]["primary_interval_method"],
                                                 "B2": r["B2"]["primary_interval_method"] if "B2" in r else None,
                                                 "pooled": method},
                              "B2_uninformative_A1_1": bool(b2_uninformative),
                              "blocks_failing_R1_R2_R4": [b for b, v in fail.items() if v], "verdict": verdict},
           "per_block": r,
           "A1_3_bounds_pooled": a1["A1_3_bounds"],
           "A1_4_hazard_matched_placebo_pooled": a1["A1_4_hazard_matched_placebo"],
           "A1_5_fixed_sequence_claims": seq,
           "robustness_reports_not_claims": ["instrument_invariance", "estimator_sensitivity_L_per_100k", "A1_3_bounds_pooled",
                                             "rescue-unit-hours (per_block)", "leverage (per_block)",
                                             "A1_4_hazard_matched_placebo_pooled"],
           "instrument_invariance": {"pooled_per_100k": pl, "pct_vs_L": inv,
                                     "instrument_sensitive": bool(any(abs(v) > 25 for v in inv.values()))},
           "estimator_sensitivity_L_per_100k": {
               **{m: p353[m]["pooled"]["L"]["per_100k_customers_out"] for m in S.ESTIMATORS},
               **{t: {m: sens[t][m]["L"]["per_100k_customers_out"] for m in ("event_rho", "eb_rho")} for t in sens}},
           "density_gradient_T3_minus_T1_event_rho_L": {**dens, "S1_criterion": crit["S1_density_gradient"],
                                                        "claim": seq["S1_density_gradient"]["claim_made"]},
           "no_active_warning": {"events": nw_ids, "n": len(nw_ids), "minimum": 10, "estimate_event_rho_L": s2,
                                 "S2_criterion": crit["S2_no_active_warning"],
                                 "claim": seq["S2_no_active_warning"]["claim_made"],
                                 "A1_9_red_flag_ignored": {"events": rf_ids, "n": len(rf_ids),
                                                           "estimate_event_rho_L": s2_rf},
                                 "offset_shift_A2_2": {"shift": pool_shift, "basis": "pooled block event count"}},
           "ems_321_eb_rho_Gm": {"per_100k_customers_out": ems["pooled"]["Gm"]["per_100k_customers_out"],
                                 "pretrend": {k: ems_pt[k] for k in ("joint_wald_p", "pass", "sum_-24_-7")},
                                 "S3_criterion": crit["S3_ems_321"], "claim": seq["S3_ems_321"]["claim_made"],
                                 "offset_not_calibrated_disclosure_A2_2": True,
                                 "disclosure": "S3 uses the Gm counterfactual, which was not calibrated in A1.8; "
                                               "its interval is not shifted"},
           "offset_shift_A2_2": {"pooled_shift": pool_shift, "B1_shift": r.get("B1", {}).get("primary_offset_shift_A2_2"),
                                 "table": rel(OFFSET_SHIFT), "not_shifted": ["S1 (difference)", "S3 (disclosed)",
                                                                            "S4 (ratios)", "B2 (out of sample)"]},
           "two_clock_A1_6": {**tc, "S4_criterion": crit["S4_two_clock"], "claim": seq["S4_two_clock"]["claim_made"]},
           "detail": {"item3_pooled": p353, "sensitivities": sens, "ems_321": p321, "no_active_warning": sub,
                      "no_active_warning_red_flag_ignored": sub_rf}}
    if b2_alt is not None:
        alt = [s for b, s in zip(B, sets["primary"]) if b == "B1"] + [load_windows(os.path.join(b2_alt[1], "pool_353_primary"))]
        ws_, X_, Sx_ = _concat(alt)
        E_ = ws_[ws_.role == "O"].event_id.nunique()
        W_ = S.boot_weights(E_, POOL_SEEDS["353"])
        pw = rate_stats(S.did_fit(ws_, X_, Sx_, W_, mode=PRIM_MODE), list(X_).index(PRIM_INSTR), method,
                        offset_shift("pooled", E_))
        s2n = block_summary(b2_alt[0])
        R3n = bool(pw["ci95"][0] is not None and pw["ci95"][0] >= MATERIALITY)
        vn, _ = verdict_rules(R1, s2n["lower_bound_gt_0"], R3n, {**R4, "B2": s2n["R4_pass_p_gt_0.05"]}, False)
        res["B2_without_completeness_rule"] = {"B2": s2n, "pooled_primary": pw, "R2": s2n["lower_bound_gt_0"], "R3": R3n,
                                               "verdict_if_rule_not_applied": vn, "role": "reported (A1.1); not the result"}
    if extras_dir is not None:
        for k, fn in (("staging_rule_B2", "staging-rule-2025.json"), ("staging_comparators_B2", "staging-comparators-2025.json"),
                      ("staging_rule_B2_without_completeness_rule", "staging-rule-2025-without-completeness-rule.json"),
                      ("staging_comparators_B2_without_completeness_rule",
                       "staging-comparators-2025-without-completeness-rule.json")):
            pth = os.path.join(extras_dir, fn)
            if os.path.exists(pth):
                x = json.load(open(pth))
                res[k] = x["success"] if "success" in x else {kk: x[kk] for kk in (
                    "paired_captured_difference_frozen_minus_comparator", "frozen_rule_adds_value_beyond_outage_size",
                    "operational_rule_reported")}
    res["secs"] = round(time.time() - t0, 1)
    dump(res, out_path)
    write_summary(res, out_path.replace(".json", "-summary.md"))
    return res


def _f(q, d=2):
    if not q or q.get("est") is None:
        return "NA"
    c = q.get("ci95") or [None, None]
    return f"{q['est']:.{d}f}" if c[0] is None else f"{q['est']:.{d}f} [{c[0]:.{d}f}, {c[1]:.{d}f}]"


def _fr(q, d=2):
    """Rule-read value (A2.2): shifted estimate and interval, with the unshifted ones beside them when shifted."""
    if not q or q.get("est") is None:
        return "NA"
    c = q.get("offset_shift") or 0.0
    if not c:
        return _f(q, d)
    return (f"{_f({'est': q['est_shifted'], 'ci95': q['ci95']}, d)} shifted by {c:.3f} "
            f"(unshifted {_f({'est': q['est'], 'ci95': q['ci95_unshifted']}, d)})")


def write_summary(res, path):
    d = res["decision_rules"]
    L = [f"# Confirmatory results ({res['label']})", "",
         f"Verdict: **{d['verdict']}**. Pooled primary (event_rho, L, per 100,000 customers out, k = -6..+72): "
         f"{_fr(res['primary_pooled_A1'])}.", "",
         "| block | events | primary per 100k [95% CI the rule reads] | shift (A2.2) | unshifted [95% CI] | interval | "
         "calibration arm | P (two-sided) | lower > 0 | pre-trend joint p | R4 | level-shift adj. | observed - expected | eb_rho |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for b, s in res["per_block"].items():
        pci = {"est": s["primary_est_shifted"], "ci95": s["primary_ci95_used"]}
        uci = {"est": s["primary_event_rho_L_per_100k_customers_out"]["est"], "ci95": s["primary_ci95_unshifted"]}
        arm = (s.get("calibration_A2_3") or {}).get("arm")
        L.append(f"| {b} | {s['n_events']} | {_f(pci)} | {s['primary_offset_shift_A2_2']:.3f} | {_f(uci)} | "
                 f"{s['primary_interval_method']} | {arm} | {s['primary_p_two_sided']:.4f} | "
                 f"{s['lower_bound_gt_0']} | {s['R4_pretrend_joint_wald_p_-24_-7']:.3f} | {s['R4_pass_p_gt_0.05']} | "
                 f"{_f(s['level_shift_adjusted_per_100k_customers_out'])} | "
                 f"{_f(s['A1_3_bounds']['observed_minus_expected_no_placebo_adjustment_L_per_100k'])} | "
                 f"{_f(s['A1_3_bounds']['eb_rho_L_per_100k'])} |")
    pa = res["primary_pooled_A1"]
    b3 = res["A1_3_bounds_pooled"]
    L += ["", f"Pooled primary: {_fr(pa)} ({pa['interval_method']}); P = "
              f"{pa['p_two_sided']:.4f} (unshifted {pa['p_two_sided_unshifted']:.4f}); observed - expected {_f(b3['observed_minus_expected_no_placebo_adjustment_L_per_100k'])}; "
              f"eb_rho {_f(b3['eb_rho_L_per_100k'])}. B2 uninformative (A1.1): {d['B2_uninformative_A1_1']}."]
    iv = res["instrument_invariance"]
    L += ["", f"R1 {d['R1_B1_lower_gt_0']}, R2 {d['R2_B2_lower_gt_0']}, R3 (pooled lower >= 1.0) {d['R3_pooled_lower_ge_1.0']}, "
          f"R4 {d['R4_pretrend_p_gt_0.05']}.", "",
          f"Instrument invariance (pooled per 100k): T {iv['pooled_per_100k']['T']:.2f}, G {iv['pooled_per_100k']['G']:.2f}, "
          f"L {iv['pooled_per_100k']['L']:.2f}; % vs L {', '.join(f'{k} {v:+.1f}' for k, v in iv['pct_vs_L'].items())}; "
          f"instrument-sensitive {iv['instrument_sensitive']}.",
          "Estimator sensitivity (L, per 100k): " + "; ".join(
              f"{k} {_f(v)}" if "est" in v else f"{k} " + ", ".join(f"{m} {_f(q)}" for m, q in v.items())
              for k, v in res["estimator_sensitivity_L_per_100k"].items()) + ".",
          f"Density gradient T3 - T1 (event_rho, L, pooled): {_f(res['density_gradient_T3_minus_T1_event_rho_L'])}; "
          f"claim {res['density_gradient_T3_minus_T1_event_rho_L']['claim']}.",
          f"EMS 321 (Gm, eb_rho, pooled): {_f(res['ems_321_eb_rho_Gm']['per_100k_customers_out'])}; pre-trend p "
          f"{res['ems_321_eb_rho_Gm']['pretrend']['joint_wald_p']:.3f}; claim {res['ems_321_eb_rho_Gm']['claim']} "
          f"(Gm not calibrated in A1.8; not shifted, disclosed).",
          f"No active warning: {res['no_active_warning']['n']} events (minimum 10); estimate "
          f"{_fr(res['no_active_warning']['estimate_event_rho_L'])}; claim {res['no_active_warning']['claim']}; red-flag "
          f"ignored (A1.9): {res['no_active_warning']['A1_9_red_flag_ignored']['n']} events, estimate "
          f"{_fr(res['no_active_warning']['A1_9_red_flag_ignored']['estimate_event_rho_L'])}.",
          f"Two-clock (A1.6): 353 share in k -6..23 {_f(res['two_clock_A1_6']['share_353_excess_k_-6_23_event_rho_L'])}; "
          f"321 share in k 24..72 {_f(res['two_clock_A1_6']['share_321_excess_k_24_72_eb_rho_Gm'])}; claim "
          f"{res['two_clock_A1_6']['claim']}.",
          "Fixed sequence (A1.5): " + "; ".join(f"{k} criterion {v['criterion_met']} claim {v['claim_made']}"
                                               for k, v in res["A1_5_fixed_sequence_claims"].items()) + ".",
          f"Hazard-matched placebo (A1.4, pooled, event_rho L): "
          f"{_f(res['A1_4_hazard_matched_placebo_pooled']['event_rho']['L'])}."]
    if "B2_without_completeness_rule" in res:
        x = res["B2_without_completeness_rule"]
        L.append(f"B2 without the completeness rule (reported): B2 {_f({'est': x['B2']['primary_event_rho_L_per_100k_customers_out']['est'], 'ci95': x['B2']['primary_ci95_used']})}; "
                 f"pooled {_fr(x['pooled_primary'])}; verdict if not applied "
                 f"{x['verdict_if_rule_not_applied']}.")
    for b, s in res["per_block"].items():
        L.append(f"{b}: rescue-unit-hours per 100k (L) {_f(s['rescue_unit_hours_event_rho_per_100k']['L'])}; LOEO "
                 f"{s['leverage_event_rho_L']['loeo_per_100k']['min']:.2f}-{s['leverage_event_rho_L']['loeo_per_100k']['max']:.2f}; "
                 f"median event rate {_f(s['leverage_event_rho_L']['median_event_rate_per_100k'])}.")
    for k in ("staging_rule_B2", "staging_comparators_B2"):
        if k in res:
            L.append(f"{k}: {res[k]}.")
    with open(path, "w") as fh:
        fh.write("\n".join(L) + "\n")
    log("wrote", rel(path))


# ----------------------------------------------------------------------------------------------- dry run
def summary_sections(path, heads=("## Data-quality rule", "## Item 3.", "## Item 5.", "## Item 6.")):
    t = open(path).read().splitlines()
    out = []
    for h in heads:
        i = next(k for k, s in enumerate(t) if s.startswith(h))
        j = next((k for k in range(i + 1, len(t)) if t[k].startswith("## ")), len(t))
        out += t[i:j]
    return out


SIDE = [("PRIMARY event_rho L per 100k customers out", ("item3_did.json", "event_rho", "pooled", "L", "per_100k_customers_out"))]
for _m in ("event_rho", "eb_rho", "pooled_rho"):
    for _k in ("G", "T", "L"):
        SIDE += [(f"item3 {_m} {_k} {q}", ("item3_did.json", _m, "pooled", _k, q))
                 for q in ("total_excess", "mean_per_event", "per_100k_customers_out", "per_100k_newly_out",
                           "level_shift_adjusted_per_100k_customers_out")]
        SIDE += [(f"item3 {_m} {_k} pre-trend sum", ("item3_did.json", _m, "pretrend", _k, "sum_-24_-7")),
                 (f"item3 {_m} {_k} pre-trend joint p", ("item3_did.json", _m, "pretrend", _k, "joint_wald_p"))]
for _m in ("event_rho", "eb_rho"):
    for _k in ("G", "T", "L"):
        SIDE += [(f"item3 {_m} {_k} LOEO range", ("item3_did.json", _m, "leverage_robust", _k, "loeo_per_100k")),
                 (f"item3 {_m} {_k} without 1154", ("item3_did.json", _m, "leverage_robust", _k,
                                                    "without_top_leverage_event_1154", "per_100k_customers_out")),
                 (f"item3 {_m} {_k} median event rate", ("item3_did.json", _m, "leverage_robust", _k, "median_event_rate_per_100k")),
                 (f"item3 {_m} {_k} density T3-T1", ("item3_did.json", _m, "strata", "share20_tertile", f"diff_T3_minus_T1_{_k}"))]
    for _t in ("no_dq_rule", "placebo_radius_150km"):
        for _k in ("G", "L"):
            SIDE.append((f"item3 sensitivity {_t} {_m} {_k}", ("item3_did.json", "sensitivities", _t, _m, _k, "per_100k_customers_out")))
for _k in ("G", "T", "L"):
    SIDE.append((f"item5 rescue-unit-hours {_k} per 100k", ("item5_rescue_unit_hours.json", "rescue_unit_hours", "pooled", _k,
                                                              "per_100k_customers_out")))
SIDE += [("item5 staging in-sample primary O/E triggered", ("item5_rescue_unit_hours.json", "staging_rule",
                                                            "development_performance_in_sample", "primary_E6", "triggered", "O_over_E")),
         ("item5 staging in-sample primary share difference", ("item5_rescue_unit_hours.json", "staging_rule",
                                                               "development_performance_in_sample", "primary_E6",
                                                               "share_difference_triggered_minus_not"))]
for _c in ("321", "311", "321_311"):
    for _m in ("event_rho", "eb_rho", "pooled_rho"):
        for _k in ("Gm", "Tm"):
            SIDE += [(f"item6 {_c} {_m} {_k} per 100k", ("item6_medical.json", _c, _m, "pooled", _k, "per_100k_customers_out")),
                     (f"item6 {_c} {_m} {_k} pre-trend joint p", ("item6_medical.json", _c, _m, "pretrend", _k, "joint_wald_p"))]


def _fmt4(v):
    if isinstance(v, dict) and "est" in v:
        c = v.get("ci95") or [None, None]
        return f"{v['est']:.4f} [{c[0]:.4f}, {c[1]:.4f}]" if c[0] is not None else f"{v['est']:.4f}"
    if isinstance(v, dict) and "min" in v:
        return f"{v['min']:.4f}-{v['max']:.4f}"
    return f"{v:.4f}" if isinstance(v, float) else str(v)


def dryrun():
    """Safeguard 1: the confirmation runner (block pipeline, pooled pipeline, staging scorer, warnings classifier) on the
    development block must reproduce the development results exactly."""
    t_start = now()
    t0 = time.time()
    out, xs = os.path.join(OUTC, "dryrun"), os.path.join(XC, "dryrun")
    fresh(out, xs)
    shutil.copy2(STAGING, os.path.join(out, "staging-rule-frozen.json"))
    cfg = block_cfg("DEV", out, xs)
    rec = run_block_core("DEV", cfg)
    res = {"label": LABELS["DEV"], "step": "dryrun", "started_utc": t_start, "scripts": script_hashes(),
           "strengthen_pre_refactor_sha256": sha(os.path.join(XC, "strengthen.pre-confirm.py")),
           "block_run": rec, "checks": {}}
    C = res["checks"]
    for fn in ("windows3.json", "item3_did.json", "item5_rescue_unit_hours.json", "item6_medical.json"):
        C[f"json {fn}"] = compare_json(json.load(open(os.path.join(DEV_OUT, fn))), json.load(open(os.path.join(out, fn))))
    C["staging freeze (write-once comparison)"] = {
        "status": json.load(open(os.path.join(out, "item5_rescue_unit_hours.json")))["staging_rule"]["freeze_status"],
        "mismatch_file_written": os.path.exists(os.path.join(out, "staging-rule-recomputed-mismatch.json")),
        "differences": int(os.path.exists(os.path.join(out, "staging-rule-recomputed-mismatch.json")) or
                           sha(os.path.join(out, "staging-rule-frozen.json")) != STAGING_SHA)}
    for fn in ("item3_arrays.npz", "item6_arrays_321.npz", "item6_arrays_311.npz", "item6_arrays_321_311.npz"):
        C[f"arrays {fn}"] = {"differences": int(not arrays_equal(os.path.join(DEV_XS, fn), os.path.join(xs, fn)))}
    for fn in ("windows3.parquet", "med_intervals.parquet", "med_baseline_rates.parquet"):
        C[f"table {fn}"] = {"differences": int(not pd.read_parquet(os.path.join(DEV_XS, fn)).equals(
            pd.read_parquet(os.path.join(xs, fn))))}
    C["saved pooled inputs reproduce item3/item6"] = {"differences": int(not rec["pooled_inputs"]["pass"]),
                                                      "detail": rec["pooled_inputs"]["reproduce_block_results"]}
    S.summary()
    a, b = summary_sections(os.path.join(DEV_OUT, "strengthen-summary.md")), summary_sections(os.path.join(out, "strengthen-summary.md"))
    C["strengthen-summary.md items 3, 5, 6 (regenerated)"] = {
        "lines": len(a), "differences": sum(x != y for x, y in zip(a, b)) + abs(len(a) - len(b)),
        "first_differences": [(x, y) for x, y in zip(a, b) if x != y][:5]}
    # pooled pipeline: pseudo-blocks 2022 | 2023-2024 must reproduce the one-block development results
    x3 = json.load(open(os.path.join(DEV_OUT, "item3_did.json")))
    x6 = json.load(open(os.path.join(DEV_OUT, "item6_medical.json")))
    w = pd.read_parquet(os.path.join(xs, "windows3.parquet"))
    g = [sorted(w[w.year == 2022].event_id.unique()), sorted(w[w.year > 2022].event_id.unique())]
    meta = {int(k): v for k, v in json.load(open(os.path.join(xs, "pool_meta.json"))).items()}
    p = pooled_353(split_sets(os.path.join(xs, "pool_353_primary"), g), SEED + 300, meta)
    for mode in S.ESTIMATORS:
        C[f"pooled pipeline 353 {mode}"] = compare_json(x3[mode], rt(p[mode]))
    sens = pooled_sens({t: split_sets(os.path.join(xs, f"pool_353_{t}"), g) for t in ("no_dq_rule", "placebo_radius_150km")},
                       SEED + 302)
    C["pooled pipeline sensitivities"] = compare_json({t: x3["sensitivities"][t] for t in sens}, rt(sens))
    p6 = pooled_did(split_sets(os.path.join(xs, "pool_321"), g), SEED + 600, S.MED_INSTR)
    C["pooled pipeline 321"] = compare_json({m: {k: x6["321"][m][k] for k in ("pooled", "pretrend")} for m in S.ESTIMATORS},
                                            rt(p6))
    # staging scorer: the frozen rule scored on the development onsets reproduces the in-sample performance
    S.set_block(**cfg)
    ws = S.select3(w)
    y = S.outcome353(S.panel_fips())
    sc = score_staging(ws, y, json.load(open(STAGING)))
    x5 = json.load(open(os.path.join(DEV_OUT, "item5_rescue_unit_hours.json")))
    C["staging scorer reproduces development in-sample performance"] = compare_json(
        x5["staging_rule"]["development_performance_in_sample"], rt(sc["performance"]))
    # warnings classifier: the pilot S3 rule on the S3 population reproduces derived/strengthen/S3-rerun.json
    s3 = json.load(open(os.path.join(DEV_OUT, "S3-rerun.json")))
    ep, ev = est.load_events()
    ar = pd.read_parquet(os.path.join(SCR, "analysis_windows.parquet"))
    pv = ev[ev.pilot & ev.event_id.isin(ar.event_id.unique())]
    nonw, _ = classify_warnings(ep[ep.event_id.isin(pv.event_id)][["event_id", "fips", "onset"]], load_warnings())
    C["warnings classifier reproduces S3-rerun.json"] = {"n": len(nonw), "n_S3": len(s3["non_weather_event_ids"]),
                                                         "differences": len(set(nonw) ^ set(s3["non_weather_event_ids"]))}
    # NFIRS layer resolver (offline): the names implied by nfirs.URL resolve to nfirs.URL
    names = [u.split("/services/")[1].split("/FeatureServer")[0] for u in nfirs.URL.values()]
    C["NFIRS layer resolver (offline)"] = {"differences": sum(pick_layer(names, y_) != u for y_, u in nfirs.URL.items())}
    # prep validations (exposure-only steps)
    for lab, fn, key in (("prep frozen G recovery", "instrument-G.json", "pass"),
                         ("prep B2 builders vs development panel", "b2-shadow-check.json", "pass")):
        pth = os.path.join(PREP, fn)
        ok = os.path.exists(pth) and json.load(open(pth))[key]
        C[lab] = {"differences": int(not ok), "file": rel(pth)}
    # Amendment A1: development values of the new outputs, and their pooled-pipeline and reference checks
    a1d = json.load(open(os.path.join(out, "a1-block.json")))
    C["A1 block outputs: primary equals item3 (DEV)"] = {"differences": int(not rec["a1_reproduces_item3"])}
    a1p = a1_estimates(_concat(split_sets(os.path.join(xs, "pool_353_primary"), g)),
                       _concat(split_sets(os.path.join(xs, "pool_321"), g)), BLOCK_A1_SEEDS, "percentile", load_warnings())
    C["pooled pipeline A1 outputs (2022 | 2023-2024) reproduce the block A1 outputs"] = compare_json(
        {k: a1d[k] for k in a1p}, rt(a1p))
    tc, b3 = a1d["A1_6_two_clock"], a1d["A1_3_bounds"]
    refs = {"A1.3 observed-minus-expected (development 2.59)": (b3["observed_minus_expected_no_placebo_adjustment_L_per_100k"]["est"], 2, 2.59),
            "A1.3 eb_rho (development 2.88)": (b3["eb_rho_L_per_100k"]["est"], 2, 2.88),
            "A1.6 353 share k -6..23 (development 0.86)": (tc["share_353_excess_k_-6_23_event_rho_L"]["est"], 2, 0.86),
            "A1.6 321 share k 24..72 (development 0.83)": (tc["share_321_excess_k_24_72_eb_rho_Gm"]["est"], 2, 0.83)}
    C["A1 development reference values (amendment text)"] = {
        "values": {k: v[0] for k, v in refs.items()},
        "differences": sum(round(v[0], v[1]) != v[2] for v in refs.values())}
    c = load_warnings()
    nw_rf, _ = classify_warnings(ep[ep.event_id.isin(pv.event_id)][["event_id", "fips", "onset"]], c[c.phenomena != RED_FLAG])
    C["A1.9 S3 population unchanged when red-flag warnings are ignored (19 of 152)"] = {
        "events": int(pv.event_id.nunique()), "n": len(nonw), "n_red_flag_ignored": len(nw_rf),
        "differences": len(set(nw_rf) ^ set(nonw))}
    nwd = json.load(open(os.path.join(out, "no-active-warning.json")))
    sub = {}
    for tag, ids, sd in (("S2_no_active_warning", nwd["no_active_warning_events"], POOL_SEEDS["no_active_warning"]),
                         ("S2_red_flag_ignored_A1_9", nwd["A1_9_red_flag_ignored"]["no_active_warning_events"],
                          A1_SEEDS["no_active_warning_red_flag_ignored"])):
        p_ = pooled_did(split_sets(os.path.join(xs, "pool_353_primary"), g), sd, ["T", "G", "L"], modes=("event_rho",), keep=ids)
        sub[tag] = {"events": len(ids), "seed": sd, "event_rho_L_per_100k": p_["event_rho"]["pooled"]["L"]["per_100k_customers_out"]}
    dens = p[PRIM_MODE]["strata"]["share20_tertile"][f"diff_T3_minus_T1_{PRIM_INSTR}"]
    ems_ci = p6["eb_rho"]["pooled"]["Gm"]["per_100k_customers_out"]
    ems_pt = p6["eb_rho"]["pretrend"]["Gm"]
    crit = {"S1_density_gradient": _excl0(dens["ci95"]),
            "S2_no_active_warning": _excl0(sub["S2_no_active_warning"]["event_rho_L_per_100k"]["ci95"]),
            "S3_ems_321": _excl0(ems_ci["ci95"]) and ems_pt["pass"],
            "S4_two_clock": all(q["ci95"][0] is not None and q["ci95"][0] > 0.5
                                for q in (tc["share_353_excess_k_-6_23_event_rho_L"], tc["share_321_excess_k_24_72_eb_rho_Gm"]))}
    seq_dev = {"seeds": "item3 (SEED + 300), item6 (SEED + 600), S2 (SEED + 920)",
               "S1_density_T3_minus_T1_event_rho_L": dens, "S2_no_active_warning_event_rho_L":
                   sub["S2_no_active_warning"]["event_rho_L_per_100k"],
               "S3_ems_321_eb_rho_Gm": {"per_100k_customers_out": ems_ci,
                                        "pretrend": {k: ems_pt[k] for k in ("joint_wald_p", "pass")}},
               "S4_two_clock_lower_bounds": {k: tc[k]["ci95"][0] for k in ("share_353_excess_k_-6_23_event_rho_L",
                                                                          "share_321_excess_k_24_72_eb_rho_Gm")},
               "claims": fixed_sequence(crit)}
    cmpf = json.load(open(COMPARATORS))
    cmpr = comparators_compute()
    C["A1.7 comparator thresholds recomputed equal the frozen file"] = compare_json(
        {k: v for k, v in cmpf.items() if k != "frozen_utc"}, cmpr)
    for lab, pth in (("A1 item 1 L refit reproduces predictions.parquet", os.path.join(INSTR, "instrument-L-refit.json")),
                     ("A1.2 2024 prediction path", A12)):
        C[lab] = {"differences": int(not (os.path.exists(pth) and json.load(open(pth))["pass"])), "file": rel(pth)}
    a18 = json.load(open(A18))
    C["A1.8 calibration and interval configuration present"] = {
        "differences": int(json.load(open(INTERVAL_CFG))["source_sha256"] != sha(A18))}
    icf = json.load(open(INTERVAL_CFG))
    C["A2.1 interval configuration recomputed from a1_8-calibration.json equals the file"] = compare_json(
        {k: icf[k] for k in ("interval_by_block", "coverage_disclosure", "decisions")},
        rt({k: v for k, v in interval_config().items() if k in ("interval_by_block", "coverage_disclosure", "decisions")}))
    osf = json.load(open(OFFSET_SHIFT))
    C["A2.2 offset-shift table recomputed from a1_8-calibration.json equals the file"] = compare_json(
        {k: v for k, v in osf.items() if k != "written_utc"}, rt(offset_table()))
    tab = osf["null_mean_by_events"]
    probes = {"46": 0.187, "47": 0.192, "90": 0.189, "136": 0.183, "137": 0.187, "147": 0.180,
              "20": 0.187, "200": 0.180, "113": 0.189 + (0.183 - 0.189) * 23 / 46}
    C["A2.2 shift interpolation (tabulated, nearest-end, linear)"] = {
        "values": {n: interp_shift(tab, int(n)) for n in probes},
        "differences": sum(abs(interp_shift(tab, int(n)) - v) > 1e-12 for n, v in probes.items())}
    dev_shift = interp_shift(tab, int(a1d["primary_event_rho_L_per_100k_customers_out"]["n_events"]))
    wsd, Xd, Sd = load_windows(os.path.join(xs, "pool_353_primary"))
    fdev = S.did_fit(wsd, Xd, Sd, S.boot_weights(wsd[wsd.role == "O"].event_id.nunique(), BLOCK_A1_SEEDS["353"]), mode=PRIM_MODE)
    dev_sh = rate_stats(fdev, list(Xd).index(PRIM_INSTR), "bca", dev_shift)
    C["A2 development shifted primary: unshifted values equal the block A1 primary"] = {"differences": sum(
        rt(dev_sh)[k] != a1d["primary_event_rho_L_per_100k_customers_out"][k]
        for k in ("est", "ci95_percentile", "ci95_bca", "p_two_sided_percentile_inversion", "p_two_sided_bca_inversion"))}
    lay = json.load(open(LAYER25))
    res["a1_development_values"] = {
        "label": "EXPLORATORY/dev: development (2022-2024) values of the Amendment A1 outputs, computed by the "
                 "confirmation runner",
        "A1_5_primary_p_value": {k: a1d["primary_event_rho_L_per_100k_customers_out"][k] for k in (
            "est", "ci95_percentile", "ci95_bca", "bca_z0", "bca_acceleration", "p_two_sided_percentile_inversion",
            "p_two_sided_bca_inversion", "n_bootstrap", "n_events")},
        "p_value_method": P_METHOD,
        "A1_3_bounds": b3, "A1_6_two_clock": tc, "A1_5_fixed_sequence": rt(seq_dev),
        "A1_4_hazard_matched_placebo": a1d["A1_4_hazard_matched_placebo"],
        "A1_9_no_active_warning": {"n": nwd["n_no_active_warning"], "n_red_flag_ignored": nwd["A1_9_red_flag_ignored"]["n_no_active_warning"],
                                   "S3_population": C["A1.9 S3 population unchanged when red-flag warnings are ignored (19 of 152)"],
                                   "subgroup_estimates": sub},
        "A1_7_comparators": {"thresholds": cmpf["thresholds"], "development_trigger_count_frozen_rule":
                             cmpf["development_trigger_count_frozen_rule"],
                             "development_performance_in_sample": cmpf["development_performance_in_sample_EXPLORATORY_dev"]},
        "A1_8_calibration": {"file": rel(A18), "sha256": sha(A18), "switch_rule": a18["switch_rule"],
                             "interval_config": json.load(open(INTERVAL_CFG))["interval_by_block"]},
        "A1_2_prediction_path": {k: json.load(open(A12))[k] for k in ("window_local_hours", "counties_compared", "check_window", "pass")},
        "item1_L_refit": {k: json.load(open(os.path.join(INSTR, "instrument-L-refit.json")))[k] for k in ("attempts", "pass", "files")},
        "item10_nfirs_2025_layer": {k: lay.get(k) for k in ("exists", "url", "service", "missing_required", "schema_vs_2024")},
        "A2_2_development_primary_shifted": {
            "shift": dev_shift, "basis": "A1.8 main-arm null mean at 147 events (offset-shift.json)",
            "interval": "bca (as B1 and pooled)",
            "est_shifted": dev_sh["est_shifted"], "ci95_bca_shifted": dev_sh["ci95_bca_shifted"],
            "p_two_sided_bca_inversion_shifted": dev_sh["p_two_sided_bca_inversion_shifted"],
            "ci95_percentile_shifted": dev_sh["ci95_percentile_shifted"],
            "p_two_sided_percentile_inversion_shifted": dev_sh["p_two_sided_percentile_inversion_shifted"],
            "unshifted": {k: dev_sh[k] for k in ("est", "ci95_bca", "ci95_percentile", "p_two_sided_bca_inversion",
                                                 "p_two_sided_percentile_inversion")}},
        "A2_1_interval_config": {b: {k: d[k] for k in ("arm", "interval", "false_positive_rate_percentile",
                                                       "coverage_used_interval")} for b, d in icf["decisions"].items()},
        "A2_2_offset_shift_table": tab}
    # side by side
    side = []
    for lab, path in SIDE:
        dv = _q(json.load(open(os.path.join(DEV_OUT, path[0]))), *path[1:])
        dr = _q(json.load(open(os.path.join(out, path[0]))), *path[1:])
        side.append({"quantity": lab, "development": _fmt4(dv), "dry_run": _fmt4(dr), "identical": bool(compare_json(
            {"v": dv}, {"v": dr})["differences"] == 0)})
    res["side_by_side"] = side
    prim_dev = _q(x3, "event_rho", "pooled", "L", "per_100k_customers_out")
    prim_dry = _q(json.load(open(os.path.join(out, "item3_did.json"))), "event_rho", "pooled", "L", "per_100k_customers_out")
    res["primary_endpoint"] = {"quantity": "event_rho x L, per 100,000 customers out, k = -6..+72",
                               "development_item3_did_json": prim_dev, "dry_run": prim_dry,
                               "development_4dp": _fmt4(prim_dev), "dry_run_4dp": _fmt4(prim_dry),
                               "identical_to_4dp": _fmt4(prim_dev) == _fmt4(prim_dry),
                               "identical_exact": prim_dev == prim_dry}
    nd = sum(v.get("differences", 0) for v in C.values())
    res["total_differences"] = int(nd)
    res["numeric_values_compared"] = int(sum(v.get("numeric_leaves", 0) for v in C.values()))
    res["status"] = "PASS" if nd == 0 and res["primary_endpoint"]["identical_exact"] and all(s["identical"] for s in side) else "FAIL"
    res["completed_utc"] = now()
    res["secs"] = round(time.time() - t0, 1)
    dump(res, DRYRUN)
    log("DRY RUN", res["status"], "differences", nd, "primary", res["primary_endpoint"]["dry_run_4dp"])


# ----------------------------------------------------------------------------------------------- sealed: NFIRS pulls
def pick_layer(names, year):
    hits = sorted(n for n in names if re.fullmatch(rf"NFIRS_PDR_Light(?:_Service)?_{year}", n))
    if len(hits) != 1:
        raise RuntimeError(f"NFIRS PDR Light service for {year}: {hits or 'none'} in the catalog")
    return f"{nfirs._ROOT}/{hits[0]}/FeatureServer/0/query"


def _get_json(url, purpose, layer=None):
    r = json.load(urllib.request.urlopen(url, timeout=180))
    nfirs._log({"layer": layer, "kind": "metadata", "url": url, "rows": None, "purpose": purpose})
    return r


def _tag(block):
    return f"CONFIRM {block} (unsealed)" if block in ("B1", "B2") else f"CONFIRM {block}"


@sealed("B2")
def open_layer_2025():
    """Re-check the 2025 NFIRS layer resolved before unsealing (derived/confirm/prep/nfirs-layer-2025.json): same URL
    and field schema (metadata only); then enable it for the B2 pulls."""
    fz = json.load(open(LAYER25))
    cat = _get_json(nfirs._ROOT + "?f=json", "CONFIRM B2 (unsealed): service catalog, re-check the 2025 NFIRS layer")
    url = pick_layer([s["name"] for s in cat.get("services", []) if s.get("type") == "FeatureServer"], 2025)
    lay = _get_json(url.replace("/query", "?f=json"), "CONFIRM B2 (unsealed): 2025 layer definition re-check", 2025)
    fields = {f["name"] for f in lay.get("fields", [])}
    miss = sorted(set(fz["required_fields"]) - fields)
    if url != fz["url"] or miss:
        raise RuntimeError(f"2025 NFIRS layer differs from the frozen resolution: url {url} vs {fz['url']}, missing {miss}")
    nfirs.URL[2025] = url
    return {"url": url, "frozen_resolution": rel(LAYER25), "fields_checked": fz["required_fields"],
            "fields_now": len(fields), "fields_frozen": len(fz["fields"])}


def _write_rows(path, rows, drop=()):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with gzip.open(path + ".tmp", "wt") as f:
        for r in rows:
            for k in drop:
                r.pop(k, None)
            f.write(json.dumps(r) + "\n")
    os.replace(path + ".tmp", path)


def _t353(block, year, path):
    if os.path.exists(path):
        return "exists"
    rows = nfirs.rows(year, "INC_TYPE='353'", sp.T353_FIELDS, geometry=False,
                      purpose=f"{_tag(block)}: 353 time/apparatus fields, {year}, no geometry (item-5 "
                              "rescue-unit-hours)")
    _write_rows(path, rows, drop=("x", "y"))
    return len(rows)


def _med_job(a):
    block, fips, year, ta, tb, geom, med = a
    path = os.path.join(med, f"{fips}_{pd.Timestamp(ta):%Y%m%d%H}_{pd.Timestamp(tb):%Y%m%d%H}.json")
    if os.path.exists(path):
        return "exists"
    where = (f"INC_TYPE IN ('311','321') AND {sp.AID} AND ALARM >= timestamp '{sp._ts(ta)}' AND "
             f"ALARM < timestamp '{sp._ts(tb)}'")
    r = nfirs.stats(year, where, sp.HOURLY, geometry=geom,
                    purpose=f"{_tag(block)}: 311/321 county x local-hour counts, county {fips}, "
                            f"{sp._ts(ta)}..{sp._ts(tb)} (block item-6 windows and 57-day pre-window baselines)")
    with open(path + ".tmp", "w") as f:
        json.dump(r, f)
    os.replace(path + ".tmp", path)
    return len(r)


def med_jobs(block, iv, med, gm):
    jobs = []
    for r in iv.itertuples():
        g = pull_allinc.esri(gm[int(r.fips)])
        a = r.a
        while a < r.b:
            b = min(r.b, a + pd.Timedelta(days=sp.CHUNK_DAYS))
            jobs.append((block, int(r.fips), int(r.year), a, b, g, med))
            a = b
    return jobs


def _drift_job(a):
    block, fips, year, geom, path = a
    if os.path.exists(path):
        return "exists"
    r = nfirs.stats(year, f"INC_TYPE IN ('311','321') AND {sp.AID}", "INC_TYPE", geometry=geom,
                    purpose=f"{_tag(block)}: drift, annual 311/321 totals, county {fips}, {year}")
    with open(path + ".tmp", "w") as f:
        json.dump(r, f)
    os.replace(path + ".tmp", path)
    return len(r)


def pull_common(block, cfg, new_years, ref_years):
    """Item-6 311/321 aggregates over the block's (frozen prep) pull intervals and the drift aggregates."""
    iv = pd.read_parquet(os.path.join(XPREP, block, "med_intervals.parquet"))
    assert iv.year.isin(cfg["YEARS"]).all()
    os.makedirs(cfg["MED"], exist_ok=True)
    os.makedirs(cfg["DRIFT"], exist_ok=True)
    gm = sp.geoms()
    jobs = med_jobs(block, iv, cfg["MED"], gm)
    res = {"med_queries": len(jobs)}
    done = 0
    with ThreadPoolExecutor(sp.THREADS) as ex:
        for n in ex.map(_med_job, jobs):
            done += 1
            if isinstance(n, int) and n >= 2000:
                raise RuntimeError("an aggregated 311/321 query reached the 2,000-row page")
            if done % 100 == 0:
                log(block, "med", done, len(jobs))
    for yy in new_years:
        for tag, where, gb in (("state_med", f"INC_TYPE IN ('311','321') AND {sp.AID}", "STATE,INC_TYPE"),
                               ("state_all", "1=1", "STATE")):
            path = os.path.join(cfg["DRIFT"], f"{tag}_{yy}.json")
            if not os.path.exists(path):
                r = nfirs.stats(yy, where, gb, purpose=f"{_tag(block)}: drift, {tag} annual totals by state, {yy}")
                json.dump(r, open(path, "w"))
    djobs = [(block, int(f), yy, pull_allinc.esri(gm[int(f)]), os.path.join(cfg["DRIFT"], f"county_{int(f)}_{yy}.json"))
             for f in sorted(iv.fips.unique()) for yy in list(new_years) + list(ref_years)
             if not os.path.exists(os.path.join(DEV_XS, "drift", f"county_{int(f)}_{yy}.json"))]
    with ThreadPoolExecutor(sp.THREADS) as ex:
        list(ex.map(_drift_job, djobs))
    res.update(drift_county_queries=len(djobs), counties=int(iv.fips.nunique()))
    return res


@sealed("B1")
def pulls_b1(cfg):
    res = {"t353": {yy: _t353("B1", yy, cfg["T353"].format(yy)) for yy in (2020, 2021)}}
    res.update(pull_common("B1", cfg, (2020, 2021), (2019, 2022)))
    return res


def _allinc25_job(a):
    fips, geom, path = a
    if os.path.exists(path):
        return "exists"
    r = nfirs.stats(2025, "1=1", "INC_DATE", geometry=geom,
                    purpose=f"CONFIRM B2 (unsealed): daily all-incident counts (frozen-L lag features), county {fips}, 2025")
    with open(path + ".tmp", "w") as f:
        json.dump(r, f)
    os.replace(path + ".tmp", path)
    return len(r)


def assign_353(raw, out_rows, out_t):
    """nfirs_county.assign (AID filter, point-in-polygon with ZIP fallback, local hour) on a raw 353 pull; the
    item-5 time/apparatus fields go to a separate file keyed by OBJECTID as in the development pull."""
    import geopandas as gpd
    with gzip.open(raw, "rt") as f:
        d = pd.DataFrame([json.loads(line) for line in f])
    d["layer"] = int(re.search(r"_(\d{4})\.jsonl\.gz$", raw).group(1))
    cty_geom = gpd.GeoDataFrame(pd.read_parquet(os.path.join(SCR, "geo", "counties_geom.parquet")).assign(
        geometry=lambda df: gpd.GeoSeries.from_wkb(df.geometry)), geometry="geometry", crs="EPSG:4269").to_crs(4326)
    z = pd.read_parquet(os.path.join(SCR, "geo", "zcta_county.parquet"))
    a, diag = nfirs_county.assign(d, cty_geom, dict(zip(z.zip5, z.fips)))
    keep = ["OBJECTID", "layer", "STATE", "FDID", "ZIP5", "PROP_USE", "AID", "fips", "how", "inc_date", "alarm_local", "hour"]
    a[keep].to_parquet(out_rows, index=False)
    tf = ["OBJECTID"] + sp.T353_FIELDS.split(",")
    _write_rows(out_t, d[tf].to_dict("records"))
    return diag


@sealed("B2")
def pulls_b2(cfg, cmean):
    res = {"layer": open_layer_2025()}
    raw = os.path.join(RAWC, "confirm_B2", "nfirs_353_2025.jsonl.gz")
    if not os.path.exists(raw):
        fields = ",".join(dict.fromkeys((pull_nfirs_rows.FIELDS + "," + sp.T353_FIELDS).split(",")))
        rows = nfirs.rows(2025, "INC_TYPE='353'", fields,
                          purpose="CONFIRM B2 (unsealed): all INC_TYPE 353 incidents 2025 with geocoded point and item-5 "
                                  "time/apparatus fields")
        _write_rows(raw, rows)
    res["assign_353"] = assign_353(raw, cfg["ROWS353"][0], cfg["T353"].format(2025))
    fl = sorted(pd.read_parquet(B2_EXPOSURE, columns=["fips"]).fips.unique().tolist())
    ai_dir = os.path.join(XC, "B2", "allinc")
    os.makedirs(ai_dir, exist_ok=True)
    gm = sp.geoms()
    jobs = [(f, pull_allinc.esri(gm[f]), os.path.join(ai_dir, f"{f}_2025.json")) for f in fl if f in cmean.index]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(_allinc25_job, jobs))
    res["allinc_2025_counties"] = len(jobs)
    cref = json.load(open(os.path.join(PREP, "completeness-reference.json")))
    cdir, ndir = b2_completeness_dirs(os.path.join(XC, "B2"))
    cj = [(f, 2025, pull_allinc.esri(gm[f]), os.path.join(cdir, f"{f}_2025.json"),
           f"CONFIRM B2 (unsealed): A1.1 completeness, daily incident counts excluding INC_TYPE 321 and 353, county {f}, 2025")
          for f in cref["counties"]]
    with ThreadPoolExecutor(4) as ex:
        list(ex.map(_excl_job, cj))
    npath = os.path.join(ndir, "national_2025.json")
    if not os.path.exists(npath):
        r = nfirs.stats(2025, EXCL_WHERE, "INC_DATE", purpose="CONFIRM B2 (unsealed): A1.1 completeness, national daily "
                        "incident counts excluding INC_TYPE 321 and 353, 2025")
        os.makedirs(ndir, exist_ok=True)
        json.dump(r, open(npath, "w"))
    res["completeness_2025"] = {"county_queries": len(cj), "national_queries": 1}
    res.update(pull_common("B2", cfg, (2025,), (2024,)))
    return res


def b2_completeness_dirs(root):
    return os.path.join(root, "completeness", "county"), os.path.join(root, "completeness", "national")


def b2_after_pulls(name, cfg, lm, cmean, rows25, allinc_dirs, panel_dir, comp_root):
    """B2 after its reads (shared by the unseal and the rehearsal): panel build with the saved L, the block without the
    A1.1 completeness rule (reported), the completeness rule, the block with the rule (the B2 result for R2 and the
    pooled estimands unless fewer than 8 events remain), and one-time staging-rule and comparator scoring."""
    out, xs = cfg["OUT"], cfg["XS"]
    lab = cfg["LABEL"]
    pb = build_b2_panel(rows25, allinc_dirs, lm, cmean, panel_dir)
    dump({"label": lab, **pb}, os.path.join(out, "panel-build.json"))
    rec = run_block_core(name, cfg)
    frozen, comp = json.load(open(STAGING)), json.load(open(COMPARATORS))
    S.set_block(**cfg)
    w = pd.read_parquet(os.path.join(xs, "windows3.parquet"))
    y = S.outcome353(S.panel_fips())
    ws = S.select3(w)
    dump({"label": lab, "t_utc": now(), "population": "without the A1.1 completeness rule (reported)",
          **score_staging(ws, y, frozen)}, os.path.join(out, "staging-rule-2025-without-completeness-rule.json"))
    dump({"label": lab, "t_utc": now(), "population": "without the A1.1 completeness rule (reported)",
          **score_comparators(ws, y, frozen, comp)}, os.path.join(out, "staging-comparators-2025-without-completeness-rule.json"))
    cdir, ndir = b2_completeness_dirs(comp_root)
    cnt, nat = load_completeness((os.path.join(COMPLETE_X, "county"), cdir), (os.path.join(COMPLETE_X, "national"), ndir))
    keep, tab = completeness_rule(w, cnt, nat)
    tab.to_csv(os.path.join(out, "completeness-windows.csv"), index=False)
    kept = S.select3(w[keep])
    n_ev = int(kept[kept.role == "O"].event_id.nunique())
    uninf = n_ev < B2_MIN_EVENTS
    keys = set(zip(w.event_id[keep], w.fips[keep], w.role[keep]))
    rep = {"label": lab, "rule": " ".join(completeness_rule.__doc__.split()), "where": EXCL_WHERE,
           "windows": int(len(w)), "windows_kept": int(keep.sum()),
           "primary_outage_windows": int((ws.role == "O").sum()), "primary_outage_windows_kept": int((kept.role == "O").sum()),
           "primary_placebo_windows": int((ws.role == "P").sum()), "primary_placebo_windows_kept": int((kept.role == "P").sum()),
           "events_without_rule": int(ws[ws.role == "O"].event_id.nunique()), "events_with_rule": n_ev,
           "minimum_events": B2_MIN_EVENTS, "B2_uninformative": bool(uninf),
           "national_months_failing_b": sorted({str(pd.Timestamp(o).to_period("M")) for o, p in zip(tab.onset_local, tab.pass_b) if not p}),
           "consequence": "B2 uninformative: verdict at most 'REPLICATED (B1); 2025 UNINFORMATIVE', never CONFIRMED"
                          if uninf else "B2 result (R2, pooled estimands) uses the windows kept by the rule"}
    dump(rep, os.path.join(out, "completeness.json"))
    rule = None
    if n_ev >= 1:
        cfg_r = dict(cfg, OUT=os.path.join(out, "completeness_rule"), XS=xs + "_rule")
        try:
            run_block_core(name, cfg_r, window_filter=lambda d: np.array(
                [k in keys for k in zip(d.event_id, d.fips, d.role)], bool))
            S.set_block(**cfg_r)
            wr = S.select3(pd.read_parquet(os.path.join(cfg_r["XS"], "windows3.parquet")))
            dump({"label": lab, "t_utc": now(), "population": "with the A1.1 completeness rule",
                  **score_staging(wr, y, frozen)}, os.path.join(out, "staging-rule-2025.json"))
            dump({"label": lab, "t_utc": now(), "population": "with the A1.1 completeness rule",
                  **score_comparators(wr, y, frozen, comp)}, os.path.join(out, "staging-comparators-2025.json"))
            rule = block_summary(cfg_r["OUT"])
        except Exception as e:  # noqa: BLE001
            if not uninf:
                raise
            rep["rule_run_error"] = f"{type(e).__name__}: {e}"
            dump(rep, os.path.join(out, "completeness.json"))
    summ = {"label": lab, "B2_uninformative": bool(uninf), "result_for_R2": "with_completeness_rule",
            "with_completeness_rule": rule, "without_completeness_rule": block_summary(out),
            "completeness": {k: rep[k] for k in ("events_without_rule", "events_with_rule", "windows", "windows_kept",
                                                 "national_months_failing_b")}}
    dump(summ, os.path.join(out, "block-summary.json"))
    return rec, summ


# ----------------------------------------------------------------------------------------------- sealed: block runs
def _drift_counties(block):
    return set(int(f) for f in pd.read_parquet(os.path.join(XPREP, block, "med_intervals.parquet")).fips.unique())


def _windows_match(block, xs):
    return bool(pd.read_parquet(os.path.join(xs, "windows3.parquet")).equals(
        pd.read_parquet(os.path.join(XPREP, block, "windows3.parquet"))))


def run_b1(repair):
    unseal_guard("B1", repair)
    out, xs = os.path.join(OUTC, "B1"), os.path.join(XC, "B1", "block")
    try:
        cfg = block_cfg("B1", out, xs, DRIFT_COUNTIES=_drift_counties("B1"))
        pulls = pulls_b1(cfg)
        dump({"label": LABELS["B1"], "t_utc": now(), **pulls}, os.path.join(out, "pulls.json"))
        rec = run_block_core("B1", cfg)
        dump({"label": LABELS["B1"], "windows_equal_frozen_prep": _windows_match("B1", xs), **block_summary(out)},
             os.path.join(out, "block-summary.json"))
        close_lock("B1", True, extra={"steps_secs": rec["steps_secs"]})
    except BaseException as e:
        close_lock("B1", False, err=f"{type(e).__name__}: {e}\n{traceback.format_exc()[-2000:]}")
        raise


def run_b2(repair):
    unseal_guard("B2", repair)
    out, xs = os.path.join(OUTC, "B2"), os.path.join(XC, "B2", "block")
    try:
        lm, cmean = load_l()
        cfg = block_cfg("B2", out, xs, DRIFT_COUNTIES=_drift_counties("B2"))
        pulls = pulls_b2(cfg, cmean)
        dump({"label": LABELS["B2"], "t_utc": now(), "L_model": {"path": rel(L_MODEL), "sha256": sha(L_MODEL)}, **pulls},
             os.path.join(out, "pulls.json"))
        rows25 = pd.read_parquet(cfg["ROWS353"][0])
        rec, _ = b2_after_pulls("B2", cfg, lm, cmean, rows25,
                                (os.path.join(SCR, "allinc"), ALLINC_X, os.path.join(XC, "B2", "allinc")),
                                os.path.join(XC, "B2"), os.path.join(XC, "B2"))
        dump({"windows_equal_frozen_prep": _windows_match("B2", xs)}, os.path.join(out, "windows-check.json"))
        close_lock("B2", True, extra={"steps_secs": rec["steps_secs"]})
    except BaseException as e:
        close_lock("B2", False, err=f"{type(e).__name__}: {e}\n{traceback.format_exc()[-2000:]}")
        raise


def pooled():
    verify_freeze()
    for b in ("B1", "B2"):
        lk = json.load(open(lock_path(b))) if os.path.exists(lock_path(b)) else {}
        if lk.get("status") != "completed":
            raise PermissionError(f"pooled estimands need both blocks completed ({b}: {lk.get('status')})")
    pooled_b2(os.path.join(OUTC, "B1"), os.path.join(XC, "B1", "block"), os.path.join(OUTC, "B2"),
              os.path.join(XC, "B2", "block"), os.path.join(OUTC, "pooled.json"), "CONFIRMATORY pooled B1 + B2")


def pooled_b2(o1, x1, o2, x2, out_path, label):
    """Pooled B1 + B2 with B2 under the A1.1 completeness rule (its windows kept by the rule); B2 without the rule is
    reported beside it."""
    comp = json.load(open(os.path.join(o2, "completeness.json")))
    ro = os.path.join(o2, "completeness_rule")
    b2 = (ro, x2 + "_rule") if os.path.exists(os.path.join(ro, "a1-block.json")) else None
    return pooled_core({"B1": (o1, x1), "B2": b2}, out_path, label, b2_uninformative=comp["B2_uninformative"],
                       b2_alt=(o2, x2), extras_dir=o2)


# ----------------------------------------------------------------------------------------------- rehearsal
def _mock_rows(fl, H, y, rng, layer_from_hour=True):
    ci, hi = np.nonzero(y)
    k = y[ci, hi].astype(int)
    ci, hi = np.repeat(ci, k), np.repeat(hi, k)
    hour = H[hi]
    alarm = hour + pd.to_timedelta(rng.integers(0, 60, len(hi)), unit="m")
    d = pd.DataFrame({"OBJECTID": np.arange(1, len(hi) + 1, dtype=np.int64), "layer": hour.year.values.astype(np.int64),
                      "STATE": "XX", "FDID": "00000", "ZIP5": "00000", "PROP_USE": "429", "AID": "N",
                      "fips": np.asarray(fl, float)[ci], "how": "point", "inc_date": hour.normalize(),
                      "alarm_local": alarm.astype("datetime64[ms]"), "hour": hour.astype("datetime64[ms]")})
    return d


def _mock_t353(rows, path_tpl, rng):
    ms = rows.alarm_local.astype("int64").values
    t = pd.DataFrame({"OBJECTID": rows.OBJECTID.values, "ALARM": ms,
                      "ARRIVAL": ms + rng.integers(3, 15, len(rows)) * 60000, "LU_CLEAR": ms + rng.integers(10, 90, len(rows)) * 60000,
                      "SUP_APP": rng.integers(0, 3, len(rows)), "EMS_APP": rng.integers(0, 2, len(rows)),
                      "OTH_APP": rng.integers(0, 2, len(rows)), "SUP_PER": None, "EMS_PER": None, "OTH_PER": None})
    for yy, g in t.groupby(rows.layer.values):
        _write_rows(path_tpl.format(int(yy)), g.to_dict("records"))


def _mock_med(iv, med, rng):
    os.makedirs(med, exist_ok=True)
    for r in iv.itertuples():
        a = r.a
        while a < r.b:
            b = min(r.b, a + pd.Timedelta(days=sp.CHUNK_DAYS))
            hrs = pd.date_range(a, b - pd.Timedelta(hours=1), freq="h")
            rows_ = []
            for code, lam in (("321", 0.6), ("311", 0.15)):
                n = rng.poisson(lam, len(hrs))
                rows_ += [{"INC_TYPE": code, "EXPR_1": int(h.year), "EXPR_2": int(h.month), "EXPR_3": int(h.day),
                           "EXPR_4": int(h.hour), "n": int(k)} for h, k in zip(hrs, n) if k > 0]
            json.dump(rows_, open(os.path.join(med, f"{int(r.fips)}_{pd.Timestamp(a):%Y%m%d%H}_{pd.Timestamp(b):%Y%m%d%H}.json"), "w"))
            a = b


def _mock_drift(drift, years, fl, rng):
    os.makedirs(drift, exist_ok=True)
    for yy in years:
        json.dump([{"STATE": s, "INC_TYPE": c, "n": int(rng.integers(1e4, 1e5))} for s in ("TX", "CA", "FL") for c in ("321", "311")],
                  open(os.path.join(drift, f"state_med_{yy}.json"), "w"))
        json.dump([{"STATE": s, "n": int(rng.integers(1e5, 1e6))} for s in ("TX", "CA", "FL")],
                  open(os.path.join(drift, f"state_all_{yy}.json"), "w"))
        for f in fl:
            json.dump([{"INC_TYPE": "321", "n": int(rng.integers(100, 5000))}, {"INC_TYPE": "311", "n": int(rng.integers(10, 900))}],
                      open(os.path.join(drift, f"county_{f}_{yy}.json"), "w"))


def _run_mock(name, cfg):
    try:
        rec = run_block_core(name, cfg)
        bs = block_summary(cfg["OUT"])
        return {"ok": True, "pooled_inputs_reproduce": rec["pooled_inputs"]["pass"], "steps_secs": rec["steps_secs"],
                "primary": bs["primary_event_rho_L_per_100k_customers_out"], "n_events": bs["n_events"]}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}", "traceback": traceback.format_exc()[-3000:]}


def mock_b1(rng):
    out, xs = os.path.join(OUTC, "rehearsal", "B1"), os.path.join(XC, "rehearsal", "B1")
    fresh(out, xs)
    t = pq.read_table(PANEL_DEV, columns=["fips", "hour", "out", "frac", "nonout"])
    muG = pq.read_table(PRED_DEV, columns=["muG"]).column("muG").to_numpy()
    lam = np.where(np.isfinite(muG), muG, 0.02).astype(float)
    y = rng.poisson(lam).astype(np.float32)
    t = t.append_column("y", pa.array(y))
    pq.write_table(t, os.path.join(xs, "panel.parquet"))
    pd.DataFrame({"muT": muG * np.float32(0.95), "muTf": muG, "muG": muG, "muL": muG * np.float32(1.02)}).to_parquet(
        os.path.join(xs, "predictions.parquet"), index=False)
    fl = np.unique(t.column("fips").to_numpy())
    nh = nhours("2019-01-01", "2025-01-01")
    H = pd.date_range("2019-01-01", periods=nh, freq="h")
    b = (H >= pd.Timestamp("2020-01-01")) & (H < pd.Timestamp("2022-01-01"))
    Y = y.reshape(len(fl), nh)[:, b]
    del t, y, lam
    rows = _mock_rows(fl.tolist(), H[b], Y, rng)
    rows.to_parquet(os.path.join(xs, "rows_353.parquet"), index=False)
    tpl = os.path.join(xs, "nfirs_353t_{}.jsonl.gz")
    _mock_t353(rows, tpl, rng)
    iv = pd.read_parquet(os.path.join(XPREP, "B1", "med_intervals.parquet"))
    _mock_med(iv, os.path.join(xs, "block", "med"), rng)
    dc = sorted(int(f) for f in iv.fips.unique())
    _mock_drift(os.path.join(xs, "block", "drift"), (2019, 2020, 2021, 2022), dc, rng)
    cfg = block_cfg("B1", out, os.path.join(xs, "block"), LABEL=LABELS["MOCK"], PANEL=os.path.join(xs, "panel.parquet"),
                    PRED=os.path.join(xs, "predictions.parquet"), ROWS353=(os.path.join(xs, "rows_353.parquet"),), T353=tpl,
                    DRIFT_DIRS=(os.path.join(xs, "block", "drift"),), DRIFT_COUNTIES=set(dc))
    r = _run_mock("MOCK_B1", cfg)
    r["windows_equal_frozen_prep"] = _windows_match("B1", os.path.join(xs, "block")) if r["ok"] else None
    return r


def _mock_completeness(root, rng):
    """Synthetic 2025 completeness counts: each county's 2024 daily counts shifted one year with Poisson noise, about
    15% of counties at 30% (fail rule a), and national 2025 counts at 97% of 2024 except November at 50% (fails b)."""
    cdir, ndir = b2_completeness_dirs(root)
    os.makedirs(cdir, exist_ok=True)
    os.makedirs(ndir, exist_ok=True)
    cref = json.load(open(os.path.join(PREP, "completeness-reference.json")))
    cnt, nat = load_completeness((os.path.join(COMPLETE_X, "county"),), (os.path.join(COMPLETE_X, "national"),))
    low = set(rng.choice(cref["counties"], max(1, len(cref["counties"]) * 15 // 100), replace=False).tolist())
    for f in cref["counties"]:
        s = cnt.get(f, pd.Series(dtype=float))
        s = s[s.index.year == 2024]
        k = rng.poisson(s.values * (0.3 if f in low else 1.0))
        d = s.index + pd.DateOffset(years=1)
        json.dump([{"INC_DATE": int(t.value // 10 ** 6), "n": int(v)} for t, v in zip(d, k) if t.year == 2025 and v > 0],
                  open(os.path.join(cdir, f"{f}_2025.json"), "w"))
    n24 = nat[nat.index.year == 2024]
    d = n24.index + pd.DateOffset(years=1)
    json.dump([{"INC_DATE": int(t.value // 10 ** 6), "n": int(v * (0.5 if t.month == 11 else 0.97))}
               for t, v in zip(d, n24.values) if t.year == 2025], open(os.path.join(ndir, "national_2025.json"), "w"))
    return {"counties": len(cref["counties"]), "counties_at_30pct": len(low)}


def mock_b2(rng):
    out, xs = os.path.join(OUTC, "rehearsal", "B2"), os.path.join(XC, "rehearsal", "B2")
    fresh(out, xs)
    ex = pd.read_parquet(B2_EXPOSURE, columns=["fips"])
    fl = sorted(ex.fips.unique().tolist())
    H = b2_hours()
    b = H >= pd.Timestamp("2025-01-01")
    Y = rng.poisson(0.03, (len(fl), int(b.sum()))).astype(np.float32)
    rows25 = _mock_rows(fl, H[b], Y, rng)
    rows25.to_parquet(os.path.join(xs, "rows_353_2025.parquet"), index=False)
    tpl = os.path.join(xs, "nfirs_353t_{}.jsonl.gz")
    _mock_t353(rows25, tpl, rng)
    lm, cmean = load_l()
    ai_dir = os.path.join(xs, "allinc")
    os.makedirs(ai_dir)
    days = pd.date_range("2025-01-01", "2025-12-31")
    for f in fl:
        if f in cmean.index:
            json.dump([{"INC_DATE": int(d.value // 10 ** 6), "n": int(k)} for d, k in zip(days, rng.poisson(40, len(days)))],
                      open(os.path.join(ai_dir, f"{f}_2025.json"), "w"))
    mc = _mock_completeness(xs, rng)
    iv = pd.read_parquet(os.path.join(XPREP, "B2", "med_intervals.parquet"))
    _mock_med(iv, os.path.join(xs, "block", "med"), rng)
    dc = sorted(int(f) for f in iv.fips.unique())
    _mock_drift(os.path.join(xs, "block", "drift"), (2024, 2025), dc, rng)
    cfg = block_cfg("B2", out, os.path.join(xs, "block"), LABEL=LABELS["MOCK"], PANEL=os.path.join(xs, "panel.parquet"),
                    PRED=os.path.join(xs, "predictions.parquet"), ROWS353=(os.path.join(xs, "rows_353_2025.parquet"),),
                    T353=tpl, DRIFT_DIRS=(os.path.join(xs, "block", "drift"),), DRIFT_COUNTIES=set(dc))
    try:
        rec, summ = b2_after_pulls("MOCK_B2", cfg, lm, cmean, rows25, (os.path.join(SCR, "allinc"), ALLINC_X, ai_dir), xs, xs)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"{type(e).__name__}: {e}", "traceback": traceback.format_exc()[-3000:]}
    wr = summ["with_completeness_rule"] or {}
    return {"ok": True, "pooled_inputs_reproduce": rec["pooled_inputs"]["pass"], "steps_secs": rec["steps_secs"],
            "L_model": rel(L_MODEL), "mock_completeness": mc, "completeness": summ["completeness"],
            "B2_uninformative": summ["B2_uninformative"],
            "primary_without_rule": summ["without_completeness_rule"]["primary_event_rho_L_per_100k_customers_out"],
            "primary_with_rule": wr.get("primary_event_rho_L_per_100k_customers_out"),
            "rule_run_a1_reproduces": json.load(open(os.path.join(out, "completeness_rule", "block-run.json")))["a1_reproduces_item3"]
            if os.path.exists(os.path.join(out, "completeness_rule", "block-run.json")) else None,
            "staging_scored": os.path.exists(os.path.join(out, "staging-rule-2025.json")),
            "comparators_scored": os.path.exists(os.path.join(out, "staging-comparators-2025.json")),
            "windows_equal_frozen_prep": _windows_match("B2", os.path.join(xs, "block"))}


def query_checks():
    """Query builders of the sealed pulls, run once on development years and compared with the development files."""
    out = {}
    iv = pd.read_parquet(os.path.join(DEV_XS, "med_intervals.parquet")).iloc[0]
    gm = sp.geoms()
    tmp = os.path.join(XC, "rehearsal", "query_checks")
    fresh(tmp)
    job = med_jobs("REHEARSAL (development year; no block unsealed)", pd.DataFrame([iv]), tmp, gm)[0]
    _med_job(job)
    fn = os.listdir(tmp)[0]
    a = json.load(open(os.path.join(tmp, fn)))
    b = json.load(open(os.path.join(DEV_XS, "med", fn)))
    key = lambda L: sorted(json.dumps(r, sort_keys=True) for r in L)  # noqa: E731
    out["med_aggregate_query"] = {"file": fn, "rows": len(a), "identical_to_development_pull": key(a) == key(b)}
    f0 = int(iv.fips)
    p = os.path.join(tmp, f"county_{f0}_2023.json")
    _drift_job(("REHEARSAL (development year; no block unsealed)", f0, 2023, pull_allinc.esri(gm[f0]), p))
    out["drift_county_query"] = {"identical_to_development_pull": key(json.load(open(p))) ==
                                 key(json.load(open(os.path.join(DEV_XS, "drift", f"county_{f0}_2023.json"))))}
    def read_gz(p):
        with gzip.open(p, "rt") as fh:
            return pd.DataFrame([json.loads(line) for line in fh])
    tdev = read_gz(os.path.join(RAW, "nfirs", "nfirs_353t_2024.jsonl.gz"))
    comb = read_gz(os.path.join(RAW, "nfirs", "nfirs_353_2024.jsonl.gz")).merge(
        tdev.drop(columns=["ALARM"]), on="OBJECTID", how="left", validate="one_to_one")
    raw = os.path.join(tmp, "combined_353_2024.jsonl.gz")
    _write_rows(raw, comb.to_dict("records"))
    rows_p, t_p = os.path.join(tmp, "rows_353_2024.parquet"), os.path.join(tmp, "nfirs_353t_2024.jsonl.gz")
    diag = assign_353(raw, rows_p, t_p)
    m = pd.read_parquet(rows_p).sort_values("OBJECTID").reset_index(drop=True)
    r = pq.read_table(ROWS353_DEV, filters=[("layer", "==", 2024)]).to_pandas().sort_values("OBJECTID").reset_index(drop=True)
    tm = read_gz(t_p).sort_values("OBJECTID").reset_index(drop=True)
    td = tdev.sort_values("OBJECTID").reset_index(drop=True)[tm.columns]
    out["assign_353_offline_2024"] = {"rows": len(m), "reference_rows": len(r), "diag": diag,
                                      "fips_hour_identical": bool(len(m) == len(r) and m.fips.equals(r.fips) and
                                                                  (m.hour.values == r.hour.values).all()),
                                      "time_fields_identical": bool(tm.astype(str).equals(td.astype(str)))}
    out["pass"] = bool(out["med_aggregate_query"]["identical_to_development_pull"] and
                       out["drift_county_query"]["identical_to_development_pull"] and
                       out["assign_353_offline_2024"]["fips_hour_identical"] and
                       out["assign_353_offline_2024"]["time_fields_identical"])
    return out


@sealed("B1")
def _probe_b1():
    return True


@sealed("B2")
def _probe_b2():
    return True


def a2_pipeline_checks(pr):
    """Amendment A2 in the synthetic pooled run: B1 and pooled read the BCa interval shifted by the tabulated offset at
    their event counts, B2 the unshifted percentile interval; R1/R3/S2 and the P values read the shifted interval."""
    tab = json.load(open(OFFSET_SHIFT))["null_mean_by_events"]
    out, bad = {}, []
    for b, s in pr["per_block"].items():
        want = {"B1": interp_shift(tab, s["n_events"]), "B2": 0.0}[b]
        iv = interval_method(b)
        base = s["primary_ci95_bca" if iv == "bca" else "primary_ci95_percentile"]
        c = s["primary_ci95_used"]
        ok = (abs(s["primary_offset_shift_A2_2"] - want) < 1e-12 and s["primary_interval_method"] == iv
              and all(abs(c[i] - (base[i] - want)) < 1e-12 for i in (0, 1))
              and s["lower_bound_gt_0"] == (c[0] > 0) and (s["primary_p_two_sided"] < 0.05) == _excl0(c))
        out[b] = {"events": s["n_events"], "shift": s["primary_offset_shift_A2_2"], "expected_shift": want,
                  "interval": iv, "ci95_rule": c, "ci95_unshifted": s["primary_ci95_unshifted"],
                  "p_rule": s["primary_p_two_sided"], "p_unshifted": s["primary_p_two_sided_unshifted"], "ok": bool(ok)}
        bad += [] if ok else [b]
    pa = pr["primary_pooled_A1"]
    want = interp_shift(tab, pa["n_events"])
    c = pa["ci95"]
    okp = (abs(pa["offset_shift"] - want) < 1e-12 and pr["decision_rules"]["R3_pooled_lower_ge_1.0"] == (c[0] >= MATERIALITY)
           and all(abs(c[i] - (pa["ci95_bca"][i] - want)) < 1e-12 for i in (0, 1)) and (pa["p_two_sided"] < 0.05) == _excl0(c))
    s2 = pr["no_active_warning"]["estimate_event_rho_L"]
    oks2 = s2 is None or (abs(s2["offset_shift"] - want) < 1e-12 and
                          pr["no_active_warning"]["S2_criterion"] == _excl0(s2["ci95"]))
    oks3 = pr["ems_321_eb_rho_Gm"].get("offset_not_calibrated_disclosure_A2_2") is True
    out["pooled"] = {"events": pa["n_events"], "shift": pa["offset_shift"], "expected_shift": want, "ci95_rule": c,
                     "ci95_unshifted": pa["ci95_unshifted"], "p_rule": pa["p_two_sided"],
                     "p_unshifted": pa["p_two_sided_unshifted"], "ok": bool(okp),
                     "S2_shift": None if s2 is None else s2["offset_shift"], "S2_ok": bool(oks2), "S3_disclosure": oks3}
    out["pass"] = bool(not bad and okp and oks2 and oks3)
    return out


def a2_shift_logic(rng):
    """Amendment A2 decision logic on synthetic bootstrap distributions: a B1 estimate whose BCa lower bound is > 0
    unshifted and < 0 after the 90-event shift flips R1 (CONFIRMED -> PARTIAL), and a pooled estimate whose lower
    bound is >= 1.0 unshifted and < 1.0 after the 136-event shift flips R3 (CONFIRMED -> NOT CONFIRMED); the P value
    inverts the shifted interval."""
    tab = json.load(open(OFFSET_SHIFT))["null_mean_by_events"]
    out = {}
    for tag, E, est, sd in (("B1_R1_flip", 90, 0.30, 0.08), ("pooled_R3_flip", 136, 1.25, 0.04)):
        boot = est + sd * rng.standard_normal(2000)
        jack = est + sd / np.sqrt(E - 1) * rng.standard_normal(E)
        c = interp_shift(tab, E)
        un, sh = interval_stats(est, boot, jack, E, "bca", 0.0), interval_stats(est, boot, jack, E, "bca", c)
        if tag.startswith("B1"):
            r_un, r_sh = un["ci95"][0] > 0, sh["ci95"][0] > 0
        else:
            r_un, r_sh = un["ci95"][0] >= MATERIALITY, sh["ci95"][0] >= MATERIALITY
        if tag.startswith("B1"):
            v_un = verdict_rules(r_un, True, True, {"B1": True, "B2": True}, False)[0]
            v_sh = verdict_rules(r_sh, True, True, {"B1": True, "B2": True}, False)[0]
            want = ("CONFIRMED", "PARTIAL")
        else:
            v_un = verdict_rules(True, True, r_un, {"B1": True, "B2": True}, False)[0]
            v_sh = verdict_rules(True, True, r_sh, {"B1": True, "B2": True}, False)[0]
            want = ("CONFIRMED", "NOT CONFIRMED")
        ok = (r_un and not r_sh and (v_un, v_sh) == want and abs(sh["ci95"][0] - (un["ci95"][0] - c)) < 1e-12
              and (sh["p_two_sided"] < 0.05) == _excl0(sh["ci95"]) and (un["p_two_sided"] < 0.05) == _excl0(un["ci95"]))
        out[tag] = {"events": E, "shift": c, "ci95_bca_unshifted": un["ci95"], "ci95_bca_shifted": sh["ci95"],
                    "p_unshifted": un["p_two_sided"], "p_shifted": sh["p_two_sided"], "rule_unshifted": bool(r_un),
                    "rule_shifted": bool(r_sh), "verdict_unshifted": v_un, "verdict_shifted": v_sh, "ok": bool(ok)}
    probes = {20: 0.187, 46: 0.187, 90: 0.189, 113: 0.186, 147: 0.180, 200: 0.180}
    out["interpolation"] = {str(n): interp_shift(tab, n) for n in probes}
    out["pass"] = bool(all(out[k]["ok"] for k in ("B1_R1_flip", "pooled_R3_flip"))
                       and all(abs(interp_shift(tab, n) - v) < 1e-9 for n, v in probes.items()))
    return out


def rehearsal():
    """Sealed code paths on SYNTHETIC outcomes: B1 block (mock panel y, 353 rows and time fields, 311/321 aggregates,
    drift), B2 panel build (mock 2025 rows and all-incident counts, development-only L stand-in) and B2 block with
    staging scoring, pooled B1 + B2 and the verdict. Exposure, events, eligibility, windows and weather are the real
    frozen prep. Also the NFIRS query builders on development years. No sealed outcome is read."""
    t0 = time.time()
    rng = np.random.default_rng(SEED + 9001)
    res = {"label": LABELS["MOCK"], "step": "rehearsal", "method": rehearsal.__doc__.replace("\n", " "),
           "started_utc": now(), "scripts": script_hashes()}
    res["B1"] = mock_b1(rng)
    log("mock B1", res["B1"].get("ok"), res["B1"].get("error", ""))
    res["B2"] = mock_b2(rng)
    log("mock B2", res["B2"].get("ok"), res["B2"].get("error", ""))
    o1, x1 = os.path.join(OUTC, "rehearsal", "B1"), os.path.join(XC, "rehearsal", "B1", "block")
    if res["B1"]["ok"] and res["B2"]["ok"]:
        try:
            pr = pooled_b2(o1, x1, os.path.join(OUTC, "rehearsal", "B2"), os.path.join(XC, "rehearsal", "B2", "block"),
                           os.path.join(OUTC, "rehearsal", "pooled.json"), LABELS["MOCK"])
            res["pooled"] = {"ok": True, "verdict": pr["decision_rules"]["verdict"],
                             "intervals_used": pr["decision_rules"]["intervals_used"],
                             "primary_p_two_sided": pr["primary_pooled_A1"]["p_two_sided"],
                             "fixed_sequence": pr["A1_5_fixed_sequence_claims"],
                             "no_active_warning_n": pr["no_active_warning"]["n"],
                             "B2_without_rule_reported": "B2_without_completeness_rule" in pr,
                             "staging_keys": [k for k in pr if k.startswith("staging_")]}
            res["A2_shift_pipeline"] = a2_pipeline_checks(pr)
            pu = pooled_core({"B1": (o1, x1), "B2": None}, os.path.join(OUTC, "rehearsal", "pooled-b2-uninformative.json"),
                             LABELS["MOCK"], b2_uninformative=True)
            dr = pu["decision_rules"]
            b1_passes = dr["R1_B1_lower_gt_0"] and dr["R4_pretrend_p_gt_0.05"]["B1"]
            expect = "REPLICATED (B1); 2025 UNINFORMATIVE" if b1_passes else "NOT CONFIRMED"
            res["pooled_b2_uninformative_path"] = {"ok": dr["verdict"] == expect and dr["B2_uninformative_A1_1"],
                                                   "verdict": dr["verdict"], "expected_from_mock_B1": expect,
                                                   "intervals_used": dr["intervals_used"]}
        except Exception as e:  # noqa: BLE001
            res["pooled"] = {"ok": False, "error": f"{type(e).__name__}: {e}", "traceback": traceback.format_exc()[-3000:]}
    else:
        res["pooled"] = {"ok": False, "error": "skipped: a mock block failed"}
    vt = {"uninformative_B1_passes": verdict_rules(True, False, False, {"B1": True}, True)[0],
          "uninformative_B1_fails": verdict_rules(False, False, True, {"B1": True}, True)[0],
          "all_pass": verdict_rules(True, True, True, {"B1": True, "B2": True}, False)[0],
          "B2_fails_R3_passes": verdict_rules(True, False, True, {"B1": True, "B2": True}, False)[0],
          "sequence_S2_fails": fixed_sequence({"S1": True, "S2": False, "S3": True, "S4": True})}
    res["verdict_logic"] = {**vt, "pass": bool(
        vt["uninformative_B1_passes"] == "REPLICATED (B1); 2025 UNINFORMATIVE" and vt["uninformative_B1_fails"] == "NOT CONFIRMED"
        and vt["all_pass"] == "CONFIRMED" and vt["B2_fails_R3_passes"] == "PARTIAL"
        and [v["claim_made"] for v in vt["sequence_S2_fails"].values()] == [True, False, False, False])}
    res["A2_shift_logic"] = a2_shift_logic(np.random.default_rng(SEED + 9002))
    try:
        res["query_checks"] = query_checks()
    except Exception as e:  # noqa: BLE001
        res["query_checks"] = {"pass": False, "error": f"{type(e).__name__}: {e}", "traceback": traceback.format_exc()[-3000:]}
    sealed_fns = {fn.__name__: getattr(fn, "sealed_block", None) for fn in (pulls_b1, pulls_b2, open_layer_2025)}
    for b, probe in (("B1", _probe_b1), ("B2", _probe_b2)):
        try:
            probe()
            res[f"guard_{b}"] = "NOT ENFORCED"
        except PermissionError:
            res[f"guard_{b}"] = "enforced"
    res["sealed_functions"] = sealed_fns
    try:
        run_block_core("B1", block_cfg("B1", os.path.join(XC, "rehearsal", "noop"), os.path.join(XC, "rehearsal", "noop")))
        res["guard_block_core"] = "NOT ENFORCED"
    except PermissionError:
        res["guard_block_core"] = "enforced"
    ok = (res["B1"].get("ok") and res["B1"].get("pooled_inputs_reproduce") and res["B1"].get("windows_equal_frozen_prep")
          and res["B2"].get("ok") and res["B2"].get("pooled_inputs_reproduce") and res["B2"].get("windows_equal_frozen_prep")
          and res["B2"].get("comparators_scored") and res["B2"].get("staging_scored")
          and res["pooled"].get("ok") and res["query_checks"].get("pass") and res["verdict_logic"]["pass"]
          and res.get("A2_shift_pipeline", {}).get("pass") and res["A2_shift_logic"]["pass"]
          and res.get("pooled_b2_uninformative_path", {}).get("ok")
          and res["guard_B1"] == res["guard_B2"] == res["guard_block_core"] == "enforced"
          and sealed_fns == {"pulls_b1": "B1", "pulls_b2": "B2", "open_layer_2025": "B2"})
    res["status"] = "PASS" if ok else "FAIL"
    res["completed_utc"] = now()
    res["secs"] = round(time.time() - t0, 1)
    dump(res, REHEARSAL)
    log("REHEARSAL", res["status"])


# ----------------------------------------------------------------------------------------------- A1: intervals, P values
IP = [S.SEGN.index(s) for s in S.POST]


def bca(est, boot, jack, alpha=0.05):
    """BCa interval of a bootstrap distribution (bias correction z0 from the share of resamples below the estimate,
    acceleration from the leave-one-event-out jackknife)."""
    from scipy.stats import norm
    b = np.asarray(boot, float)
    b = b[np.isfinite(b)]
    j = np.asarray(jack, float)
    j = j[np.isfinite(j)]
    if len(b) == 0 or not np.isfinite(est) or len(j) < 2:
        return [None, None], None, None
    B = len(b)
    z0 = float(norm.ppf(np.clip((b < est).mean(), 0.5 / B, 1 - 0.5 / B)))
    d = j.mean() - j
    ss = float((d ** 2).sum())
    a = float((d ** 3).sum() / (6 * ss ** 1.5)) if ss > 0 else 0.0
    out = []
    for q in (alpha / 2, 1 - alpha / 2):
        z = norm.ppf(q)
        out.append(float(np.percentile(b, 100 * norm.cdf(z0 + (z0 + z) / (1 - a * (z0 + z))))))
    return out, z0, a


def p_values(boot, z0, a, null=0.0):
    """Two-sided P values for H0: rate = null by test inversion of the event-bootstrap intervals: the smallest alpha
    at which the (1 - alpha) percentile (or BCa) interval excludes `null`, with the (k + 1) / (B + 1) resample
    correction (BCa: tail level (#{b <= null} + 1) / (B + 2), kept inside (0, 1)). An interval shifted down by c
    excludes 0 exactly when the unshifted interval excludes c (BCa z0 and acceleration are shift-invariant), so
    null = c inverts the shifted interval."""
    from scipy.stats import norm
    b = np.asarray(boot, float)
    b = b[np.isfinite(b)]
    B = len(b)
    k = min(int((b <= null).sum()), int((b >= null).sum()))
    p_pct = min(1.0, 2 * (k + 1) / (B + 1))
    p_bca = None
    if z0 is not None:
        F = ((b <= null).sum() + 1) / (B + 2)
        w = norm.ppf(F) - z0
        u = w / (1 + a * w) if (1 + a * w) != 0 else np.inf
        z = u - z0
        p_bca = float(min(1.0, 2 * min(norm.cdf(z), 1 - norm.cdf(z))))
    return p_pct, p_bca


def _shifted(c, s):
    return [None, None] if c is None or c[0] is None else [c[0] - s, c[1] - s]


def interval_stats(est, boot, jack, E, method="percentile", shift=0.0):
    """Estimate, percentile and BCa intervals and test-inversion P values of a bootstrap distribution. Amendment A2.2:
    'ci95' and 'p_two_sided' are what the decision rule reads, i.e. the `method` interval shifted down by `shift`
    (0 unless the block is B1 or pooled) and its inversion; the unshifted values are kept beside them."""
    iv, z0, a = bca(est, boot, jack)
    p_pct, p_bca = p_values(boot, z0, a)
    pct = S.ci(boot)
    sp_pct, sp_bca = p_values(boot, z0, a, null=shift) if shift else (p_pct, p_bca)
    use_bca = method == "bca"
    return {"est": float(est), "ci95_percentile": pct, "ci95_bca": iv, "bca_z0": z0, "bca_acceleration": a,
            "p_two_sided_percentile_inversion": p_pct, "p_two_sided_bca_inversion": p_bca, "interval_method": method,
            "offset_shift": float(shift), "est_shifted": float(est - shift),
            "ci95_percentile_shifted": _shifted(pct, shift), "ci95_bca_shifted": _shifted(iv, shift),
            "p_two_sided_percentile_inversion_shifted": sp_pct, "p_two_sided_bca_inversion_shifted": sp_bca,
            "ci95_unshifted": iv if use_bca else pct, "p_two_sided_unshifted": p_bca if use_bca else p_pct,
            "ci95": _shifted(iv if use_bca else pct, shift), "p_two_sided": sp_bca if use_bca else sp_pct,
            "n_bootstrap": int(len(boot)), "n_events": int(E)}


def rate_stats(f, m, method="percentile", shift=0.0):
    """Per-100k rate (post segments, stratum 0) of instrument m of a did_fit result, via interval_stats."""
    est = 1e5 * f["full"][0, IP, m].sum() / f["N"][:, 0].sum()
    boot = 1e5 * f["boot"][:, 0, IP, m].sum(1) / (f["W"] @ f["N"][:, 0])
    E = len(f["ev_ids"])
    jack = S.rate_under(f, 1.0 - np.eye(E), m)[0]
    return interval_stats(est, boot, jack, E, method, shift)


P_METHOD = ("two-sided P value by inversion of the interval the block's decision rule reads (Amendments A1.11, A2.2): "
            "the smallest alpha at which the (1 - alpha) event-bootstrap interval excludes 0 - for B1 and pooled the "
            "BCa interval shifted down by the A1.8 main-arm null mean at the block's event count (offset-shift.json), "
            "i.e. H0: rate = shift; for B2 the unshifted percentile interval (interval-config.json). Resample "
            "correction (k + 1) / (B + 1), k = min(#{b <= shift}, #{b >= shift}) of the B = 2,000 resamples (BCa: "
            "tail level (#{b <= shift} + 1) / (B + 2) mapped through the BCa bias and acceleration). The unshifted "
            "P value is reported beside it.")

SHIFT_SIZES = (46, 47, 90, 136, 137, 147)
BLOCK_ARMS = {"B1": ("main", (90,)), "B2": ("sensitivity_validation_hours", (46, 47)), "pooled": ("main", (136, 137))}


def interp_shift(table, n):
    """Linear interpolation by event count between tabulated sizes; the nearest-end value outside the range."""
    xs = sorted(int(k) for k in table)
    return float(np.interp(n, xs, [table[str(x)] for x in xs]))


def offset_shift(block, n):
    """Amendment A2.2 shift for a decision rule on `block` at n events (0 for blocks it does not apply to)."""
    if block not in ("B1", "B2", "pooled"):
        return 0.0
    t = json.load(open(OFFSET_SHIFT))
    return interp_shift(t["null_mean_by_events"], n) if block in t["applies_to"] else 0.0


def switch_decisions(cal):
    """Amendment A2.1: each block's A1.8 switch rule reads the calibration arm matching its relation to L's training
    rows - B1 and pooled the main (in-sample) arm, B2 the validation-hours (out-of-sample) arm. A block uses BCa if
    that arm's percentile false-positive rate exceeds 10% at any of its sizes; coverage below 0.90 of the interval
    used is disclosed (A2.3)."""
    dec = {}
    for b, (arm, ns) in BLOCK_ARMS.items():
        A = {str(n): cal[arm][str(n)] for n in ns}
        fpr = {n: v["null"]["percentile"]["share_interval_excludes_0"] for n, v in A.items()}
        iv = "bca" if any(v > 0.10 for v in fpr.values()) else "percentile"
        cov = {n: v["injected"][iv]["coverage_of_target"] for n, v in A.items()}
        dec[b] = {"arm": arm, "sizes": list(ns), "false_positive_rate_percentile": fpr,
                  "false_positive_rate_bca": {n: v["null"]["bca"]["share_interval_excludes_0"] for n, v in A.items()},
                  "switch_to_bca": iv == "bca", "interval": iv,
                  "false_positive_rate_used_interval": {n: v["null"][iv]["share_interval_excludes_0"] for n, v in A.items()},
                  "coverage_used_interval": cov,
                  "power_lower_gt_0_used_interval": {n: v["injected"][iv]["share_lower_gt_0"] for n, v in A.items()},
                  "null_mean_estimate": {n: v["null"]["mean_estimate"] for n, v in A.items()},
                  "coverage_below_0.90_disclose": bool(any(v < 0.90 for v in cov.values()))}
    return dec


def interval_config():
    dec = switch_decisions(json.load(open(A18)))
    return {"label": "Interval used by each block's decision rule, decided from a1_8-calibration.json before unsealing "
                     "(Amendment A2.1: block-matched calibration arm)",
            "source": rel(A18), "source_sha256": sha(A18), "rule": " ".join(switch_decisions.__doc__.split()),
            "interval_by_block": {b: d["interval"] for b, d in dec.items()},
            "coverage_disclosure": {b: d["coverage_below_0.90_disclose"] for b, d in dec.items()},
            "decisions": dec,
            "superseded": "A1.8 decisions stored in a1_8-calibration.json['switch_rule'] (main arm for every block)"}


def offset_table():
    cal = json.load(open(A18))
    return {"label": "Amendment A2.2 offset shift: A1.8 main-arm (in-sample) null mean of the primary estimate, per "
                     "100,000 customers out, by event count (development data only)",
            "source": rel(A18), "source_sha256": sha(A18),
            "null_mean_by_events": {str(n): round(cal["main"][str(n)]["null"]["mean_estimate"], 3) for n in SHIFT_SIZES},
            "null_mean_by_events_unrounded": {str(n): cal["main"][str(n)]["null"]["mean_estimate"] for n in SHIFT_SIZES},
            "applies_to": ["B1", "pooled"],
            "not_applied": {"B2": "every 2025 hour is outside L's training rows (validation-hours arm offset ~0)",
                            "S1": "difference between tertiles", "S4": "ratios",
                            "S3": "Gm counterfactual not calibrated in A1.8; unshifted, disclosed"},
            "interpolation": "linear in the realised event count between tabulated sizes; nearest-end value outside "
                             "46..147",
            "rules_reading_the_shift": ["R1 (B1)", "R3 (pooled)", "S2 (pooled no-active-warning, shift at the pooled "
                                        "event count)", "A1.11 P value of B1 and pooled"],
            "development_report_shift_147": round(cal["main"]["147"]["null"]["mean_estimate"], 3)}


def prep_a2():
    """Amendment A2 (before unsealing): interval-config.json from the block-matched calibration arms (A2.1) and the
    frozen offset-shift table (A2.2), both derived from a1_8-calibration.json. offset-shift.json is write-once."""
    ot = offset_table()
    if os.path.exists(OFFSET_SHIFT):
        old = json.load(open(OFFSET_SHIFT))
        if {k: v for k, v in old.items() if k != "written_utc"} != rt(ot):
            raise RuntimeError("offset-shift.json exists and differs from the recomputation: not overwritten")
        log("offset-shift.json exists and equals the recomputation")
    else:
        dump({**ot, "written_utc": now()}, OFFSET_SHIFT)
    dump({**interval_config(), "decided_utc": now()}, INTERVAL_CFG)


def interval_method(block):
    if block not in ("B1", "B2", "pooled"):
        return "percentile"
    cfg = json.load(open(INTERVAL_CFG))
    return cfg["interval_by_block"][block]


def coverage_disclosure(block):
    if block not in ("B1", "B2", "pooled") or not os.path.exists(INTERVAL_CFG):
        return None
    return json.load(open(INTERVAL_CFG))["coverage_disclosure"][block]


def calibration_disclosure(block):
    """Amendment A2.3: calibration arm used, its false-positive rate and coverage at the block's sizes."""
    if block not in ("B1", "B2", "pooled") or not os.path.exists(INTERVAL_CFG):
        return None
    return json.load(open(INTERVAL_CFG))["decisions"][block]


# ----------------------------------------------------------------------------------------------- A1: block outputs
BLOCK_A1_SEEDS = {"353": SEED + 300, "321": SEED + 600, "hazard": A1_SEEDS["hazard_matched"]}
POOL_A1_SEEDS = {"353": POOL_SEEDS["353"], "321": POOL_SEEDS["321"], "hazard": A1_SEEDS["pool_hazard_matched"]}
TWO_CLOCK_DEF = ("A1.6: share of the total excess over k = -6..+72 that falls in k = -6..+23 (lead and first-day "
                 "segments) for 353 (primary: event_rho, L) and in k = +24..+72 for 321 (eb_rho, Gm); event-bootstrap "
                 "percentile intervals of the ratio; S4 claim criterion: both lower bounds > 0.5")


def oe_rate(f, m):
    """Observed minus expected over k = -6..72 in outage-county windows per 100k customers out (no placebo)."""
    xo = f["XO"][:, 0, IP, m].sum(1)
    N, W = f["N"][:, 0], f["W"]
    return S.pk(1e5 * xo.sum() / N.sum(), 1e5 * (W @ xo) / (W @ N))


def seg_share(f, m, segs):
    iS = [S.SEGN.index(s) for s in segs]
    num, den = f["full"][0, iS, m].sum(), f["full"][0, IP, m].sum()
    bn, bd = f["boot"][:, 0, iS, m].sum(1), f["boot"][:, 0, IP, m].sum(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return S.pk(num / den, bn / bd)


def a1_estimates(s353, s321, seeds, method, c, block="DEV"):
    """Amendment A1 outputs of a set of windows (a block or the pooled union): primary with percentile and BCa
    intervals and its P value (A1.5; A2.2 offset shift for B1 and pooled), unadjusted observed-minus-expected rate
    and eb_rho (A1.3), two-clock shares (A1.6) and the hazard-matched placebo sensitivity (A1.4)."""
    ws, X, Sx = s353
    names = list(X)
    m = names.index(PRIM_INSTR)
    E = ws[ws.role == "O"].event_id.nunique()
    W = S.boot_weights(E, seeds["353"])
    fe = S.did_fit(ws, X, Sx, W, mode=PRIM_MODE)
    feb = S.did_fit(ws, X, Sx, W, mode="eb_rho")
    wsc, Xc, Sc = s321
    W6 = S.boot_weights(wsc[wsc.role == "O"].event_id.nunique(), seeds["321"])
    f6 = S.did_fit(wsc, Xc, Sc, W6, mode="eb_rho")
    return {"seeds": seeds, "primary_event_rho_L_per_100k_customers_out": rate_stats(fe, m, method, offset_shift(block, E)),
            "p_value_method": P_METHOD,
            "A1_3_bounds": {"observed_minus_expected_no_placebo_adjustment_L_per_100k": oe_rate(fe, m),
                            "eb_rho_L_per_100k": S.did_report(feb, names)[PRIM_INSTR]["per_100k_customers_out"],
                            "role": "reported beside the primary; robustness report, not a claim (A1.3, A1.5)"},
            "A1_6_two_clock": {"share_353_excess_k_-6_23_event_rho_L": seg_share(fe, m, ("lead", "h0_23")),
                               "share_321_excess_k_24_72_eb_rho_Gm": seg_share(f6, S.MED_INSTR.index("Gm"),
                                                                                ("h24_47", "h48_72")),
                               "definition": TWO_CLOCK_DEF},
            "A1_4_hazard_matched_placebo": hazard_matched(ws, X, Sx, c, seeds["hazard"])}


def a1_block(name):
    """A1 outputs of the current block (strengthen globals) from its saved pooled inputs -> a1-block.json; the primary
    estimate and percentile interval must equal item3_did.json."""
    blk = name.replace("MOCK_", "")
    method = interval_method(blk)
    res = {"label": S.LABEL, "block": name, "interval_method": method, "coverage_below_0.90_disclosed": coverage_disclosure(blk),
           "calibration_A2_3": calibration_disclosure(blk),
           **a1_estimates(load_windows(os.path.join(S.XS, "pool_353_primary")), load_windows(os.path.join(S.XS, "pool_321")),
                          BLOCK_A1_SEEDS, method, load_warnings(), blk)}
    x3 = json.load(open(os.path.join(S.OUT, "item3_did.json")))
    p = rt(res["primary_event_rho_L_per_100k_customers_out"])
    ref = x3[PRIM_MODE]["pooled"][PRIM_INSTR]["per_100k_customers_out"]
    eb = x3["eb_rho"]["pooled"][PRIM_INSTR]["per_100k_customers_out"]
    res["reproduces_item3"] = bool(p["est"] == ref["est"] and p["ci95_percentile"] == ref["ci95"] and
                                   rt(res["A1_3_bounds"]["eb_rho_L_per_100k"]) == eb)
    dump(res, os.path.join(S.OUT, "a1-block.json"))
    if not res["reproduces_item3"]:
        raise AssertionError("A1 primary differs from item3_did.json")
    return res


# ----------------------------------------------------------------------------------------------- A1.7 comparators
COMP_KEYS = ("frozen_rule_E6", "a_customers_out_threshold", "b_baseline_only", "c_stage_always")


def comparator_perf(O, tau_a, tau_b, seed):
    """Captured onsets (county onsets with >= 1 observed 353 in k = 0..5 that are triggered) and triggers per captured
    onset for the frozen rule and the naive comparators; paired event-bootstrap differences of captured onsets."""
    ev_u = np.array(sorted(O.event_id.unique()))
    E = len(ev_u)
    gi = pd.Series(np.arange(E), index=ev_u)[O.event_id].values
    Wb = S.boot_weights(E, seed)
    pos = O.obs6.values >= 1
    trig = {"frozen_rule_E6": O.E6.values >= 1, "a_customers_out_threshold": O.out0.values >= tau_a,
            "b_baseline_only": O.B6.values >= tau_b, "c_stage_always": np.ones(len(O), bool)}
    cp = np.bincount(gi, weights=pos.astype(float), minlength=E)
    per, cap = {}, {}
    for k, t in trig.items():
        ct = np.bincount(gi, weights=t.astype(float), minlength=E)
        cc = np.bincount(gi, weights=(t & pos).astype(float), minlength=E)
        cap[k] = cc
        with np.errstate(divide="ignore", invalid="ignore"):
            per[k] = {"triggers": int(t.sum()), "captured_onsets": int((t & pos).sum()),
                      "captured_share_of_onsets_with_rescue": S.pk(cc.sum() / cp.sum() if cp.sum() else np.nan,
                                                                   (Wb @ cc) / (Wb @ cp)),
                      "triggers_per_captured_onset": S.pk(ct.sum() / cc.sum() if cc.sum() else np.nan, (Wb @ ct) / (Wb @ cc))}
    paired = {k: S.pk(cap["frozen_rule_E6"].sum() - cap[k].sum(), Wb @ (cap["frozen_rule_E6"] - cap[k]))
              for k in COMP_KEYS[1:]}
    lo = paired["a_customers_out_threshold"]["ci95"][0]
    adds = bool(lo is not None and lo > 0)
    return {"n_county_onsets": int(len(O)), "n_events": int(E), "onsets_with_rescue_0_5h": int(pos.sum()), "seed": seed,
            "by_rule": per, "paired_captured_difference_frozen_minus_comparator": paired,
            "frozen_rule_adds_value_beyond_outage_size": adds,
            "operational_rule_reported": "frozen staging rule" if adds else "customers-out threshold (comparator a)"}


def score_comparators(ws, y, frozen, comp):
    O, _ = staging_table(ws, y, frozen)
    t = comp["thresholds"]
    return {"comparators_file": rel(COMPARATORS), "comparators_sha256": sha(COMPARATORS),
            **comparator_perf(O, t["a_customers_out_threshold"]["tau"], t["b_baseline_only"]["tau"], comp["seed"])}


def comparators_compute():
    """Amendment A1.7: thresholds of the naive staging comparators set on development so that each comparator's
    development trigger count equals the frozen rule's (primary E6 >= 1, in sample)."""
    S.set_block(**block_cfg("DEV", os.path.join(XC, "comparators"), DEV_XS))
    y = S.outcome353(S.panel_fips())
    ws = S.select3(pd.read_parquet(os.path.join(DEV_XS, "windows3.parquet")))
    frozen = json.load(open(STAGING))
    O, has = staging_table(ws, y, frozen)
    n = int((O.E6.values >= 1).sum())
    ta = float(np.sort(O.out0.values)[::-1][n - 1])
    tb = float(np.sort(O.B6.values)[::-1][n - 1])
    seed = A1_SEEDS["comparators"]
    res = {"label": "FROZEN before any unseal (Amendment A1.7). Thresholds set on the development block (2022-2024) "
                    "in sample; scored once on B2 (2025) with the frozen staging rule.",
           "definitions": {"population": "county onsets of the frozen rule's scoring (outage windows of the primary "
                                         "selection, confirm.staging_table)",
                           "frozen_rule_E6": "staging-rule-frozen.json primary rule, E6 >= 1",
                           "a_customers_out_threshold": "stage if OUT0 >= tau (EAGLE-I customers out in the onset hour)",
                           "b_baseline_only": "stage if B6_c >= tau_b (frozen baseline rescues in k = 0..5 at the onset "
                                              "hour of week; 0 for counties without a frozen cmean)",
                           "c_stage_always": "stage at every county onset",
                           "metric": "onsets with >= 1 observed rescue in k = 0..5 captured by triggers; triggers per "
                                     "captured onset",
                           "adds_value_rule": "the frozen rule adds value beyond outage size only if captured(frozen) - "
                                              "captured(a) has an event-bootstrap lower 95% bound > 0; otherwise the "
                                              "operational rule reported is the customers-out threshold",
                           "threshold_rule": "tau = the n-th largest development value, n = the frozen rule's development "
                                             "trigger count"},
           "staging_rule_file": rel(STAGING), "staging_rule_sha256": sha(STAGING),
           "development_onsets": int(len(O)), "development_events": int(O.event_id.nunique()),
           "development_trigger_count_frozen_rule": n, "seed": seed,
           "thresholds": {"a_customers_out_threshold": {"tau": ta, "unit": "customers out in the onset hour",
                                                        "development_triggers": int((O.out0.values >= ta).sum())},
                          "b_baseline_only": {"tau": tb, "unit": "expected baseline rescues in k = 0..5",
                                              "development_triggers": int((O.B6.values >= tb).sum())},
                          "c_stage_always": {"tau": None, "development_triggers": int(len(O))}},
           "development_performance_in_sample_EXPLORATORY_dev": comparator_perf(O, ta, tb, seed)}
    return rt(res)


def prep_comparators():
    """A1.7 comparator thresholds frozen write-once (staging-comparators-frozen.json) before any unseal."""
    res = comparators_compute()
    if os.path.exists(COMPARATORS):
        old = json.load(open(COMPARATORS))
        if {k: v for k, v in old.items() if k != "frozen_utc"} != res:
            raise RuntimeError("staging-comparators-frozen.json exists and differs from the recomputation; it is "
                               "write-once")
        log("staging comparators: frozen file kept (recomputation identical)")
        return
    res["frozen_utc"] = now()
    dump(res, COMPARATORS)


# ----------------------------------------------------------------------------------------------- A1.1 completeness
def _excl_job(a):
    fips, year, geom, path, purpose = a
    if os.path.exists(path):
        return fips, "exists"
    r = nfirs.stats(year, EXCL_WHERE, "INC_DATE", geometry=geom, purpose=purpose)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        json.dump(r, f)
    os.replace(path + ".tmp", path)
    return fips, len(r)


def _daily(path):
    rows_ = json.load(open(path))
    if not rows_:
        return pd.Series(dtype=float)
    dd = pd.DataFrame(rows_)
    dd["date"] = pd.to_datetime(dd.INC_DATE, unit="ms", errors="coerce") if pd.api.types.is_numeric_dtype(dd.INC_DATE) \
        else pd.to_datetime(dd.INC_DATE, errors="coerce")
    return dd.groupby(dd.date.dt.normalize()).n.sum().astype(float)


def load_completeness(county_dirs, national_dirs):
    cnt = {}
    for d in county_dirs:
        for fn in sorted(os.listdir(d)) if os.path.exists(d) else []:
            f = int(fn.split("_")[0])
            s = _daily(os.path.join(d, fn))
            cnt[f] = s if f not in cnt else pd.concat([cnt[f], s]).groupby(level=0).sum()
    nat = [_daily(os.path.join(d, fn)) for d in national_dirs if os.path.exists(d) for fn in sorted(os.listdir(d))]
    nat = pd.concat(nat).groupby(level=0).sum() if nat else pd.Series(dtype=float)
    return cnt, nat


def completeness_rule(w, cnt, nat, share=0.7):
    """Amendment A1.1 (B2 only). Window counts exclude INC_TYPE 321 and 353. (a) the county's count over local days
    -35..-8 before its onset date is >= 70% of the same calendar days one year earlier; (b) the layer's national count
    for the onset month is >= 70% of the same 2024 month. Outage-county windows need (a) and (b), placebo windows (a)."""
    d0 = pd.to_datetime(w.onset_local).dt.normalize().values
    a, b = np.zeros(len(w)), np.zeros(len(w))
    for i, (f, d) in enumerate(zip(w.fips.values, d0)):
        days = pd.date_range(pd.Timestamp(d) - pd.Timedelta(days=35), pd.Timestamp(d) - pd.Timedelta(days=8))
        s = cnt.get(int(f), pd.Series(dtype=float))
        a[i] = s.reindex(days, fill_value=0.0).sum()
        b[i] = s.reindex(days - pd.DateOffset(years=1), fill_value=0.0).sum()
    mon = pd.DatetimeIndex(d0).to_period("M")
    natm = nat.groupby(nat.index.to_period("M")).sum() if len(nat) else pd.Series(dtype=float)
    cur = np.array([natm.get(p, 0.0) for p in mon])
    ref = np.array([natm.get(pd.Period(f"2024-{p.month:02d}", "M"), np.nan) for p in mon])
    pa = a >= share * b
    pb = cur >= share * ref
    isO = (w.role == "O").values
    keep = np.where(isO, pa & pb, pa)
    tab = pd.DataFrame({"event_id": w.event_id.values, "fips": w.fips.values, "role": w.role.values,
                        "onset_local": w.onset_local.values, "count_-35_-8": a, "count_prior_year": b, "pass_a": pa,
                        "national_onset_month": cur, "national_same_month_2024": ref, "pass_b": pb, "keep": keep})
    return keep, tab


def completeness_counties():
    w = pd.read_parquet(os.path.join(XPREP, "B2", "windows3.parquet"))
    use = w[(w.role == "O") | w.placebo_ok]
    d0 = pd.to_datetime(use.onset_local).dt.normalize()
    fl = sorted(int(f) for f in use.fips.unique())
    need23 = sorted(int(f) for f in use.fips[(d0 - pd.Timedelta(days=35)) < pd.Timestamp("2025-01-01")].unique())
    return fl, need23


def prep_completeness():
    """Amendment A1.1 reference counts (development years only): daily incident counts excluding INC_TYPE 321 and 353
    for every county of a B2 outage or placebo window, 2024 (and 2023 where days -35..-8 reach into 2024), and the
    national daily counts of 2024. The 2025 counts are read at the B2 unseal."""
    t0 = time.time()
    fl, need23 = completeness_counties()
    gm = sp.geoms()
    cdir, ndir = os.path.join(COMPLETE_X, "county"), os.path.join(COMPLETE_X, "national")
    jobs = [(f, yy, pull_allinc.esri(gm[f]), os.path.join(cdir, f"{f}_{yy}.json"),
             f"CONFIRM prep (A1.1 completeness reference; {yy} is a development year): daily incident counts excluding "
             f"INC_TYPE 321 and 353, county {f}, {yy}")
            for yy, lst in ((2024, fl), (2023, need23)) for f in lst]
    with ThreadPoolExecutor(4) as ex:
        got = list(ex.map(_excl_job, jobs))
    npath = os.path.join(ndir, "national_2024.json")
    if not os.path.exists(npath):
        r = nfirs.stats(2024, EXCL_WHERE, "INC_DATE", purpose="CONFIRM prep (A1.1 completeness reference; development "
                        "year): national daily incident counts excluding INC_TYPE 321 and 353, 2024")
        os.makedirs(ndir, exist_ok=True)
        json.dump(r, open(npath, "w"))
    cnt, nat = load_completeness((cdir,), (ndir,))
    res = {"label": LABELS["PREP"], "step": "prep_completeness", "method": prep_completeness.__doc__.replace("\n", " "),
           "where": EXCL_WHERE, "counties": fl, "counties_needing_2023": need23,
           "queries": {"county_2024": len(fl), "county_2023": len(need23), "national_2024": 1},
           "county_files_empty": sorted(int(f) for f, n in got if n == 0),
           "national_2024_monthly": {str(k): float(v) for k, v in nat.groupby(nat.index.to_period("M")).sum().items()},
           "county_2024_total": float(sum(s[s.index.year == 2024].sum() for s in cnt.values())),
           "dirs": {"county": rel(cdir), "national": rel(ndir)}, "secs": round(time.time() - t0, 1)}
    dump(res, os.path.join(PREP, "completeness-reference.json"))


# ----------------------------------------------------------------------------------------------- A1.2 prediction path
def prep_a12(a="2024-09-01", b="2024-12-28"):
    """Amendment A1.2: the 2024 L (and G, T) predictions rebuilt from raw inputs through the exact B2 code path
    (build_b2_panel: exposure panel, 353 rows -> T, daily all-incident counts -> lagged features, Open-Meteo weather,
    calendar, saved L model and frozen G coefficients) must equal the frozen 2024 predictions (predictions.parquet)
    to <= 1e-6 relative error with an identical finite pattern, for every B2 county in the development panel, local
    hours [a, b): a is 12 weeks after the B2 panel start (T lags warm), b is 72 h before the development panel's
    end-of-data edge (see prep_shadow). The other 2024 hours are reported."""
    t0 = time.time()
    lm, cmean = load_l()
    out = os.path.join(XC, "a1_2")
    fresh(out)
    pb = build_b2_panel(dev_rows_since(B2_P0).iloc[:0], (os.path.join(SCR, "allinc"), ALLINC_X), lm, cmean, out)
    fl = sorted(pd.read_parquet(B2_EXPOSURE, columns=["fips"]).fips.unique().tolist())
    H = b2_hours()
    n = len(H)
    pf = dev_panel_fips()
    common = [f for f in fl if f in set(pf.tolist())]
    ix = np.array([fl.index(f) for f in common])
    pos = np.searchsorted(pf, common)
    mine = pd.read_parquet(os.path.join(out, "predictions.parquet"))
    ref = pq.read_table(PRED_DEV, columns=["muT", "muG", "muL"])

    def cmp(sel, t_from):
        h0, nh = nhours("2019-01-01", t_from), int(sel.sum())
        o = {}
        for c in ("muL", "muG", "muT"):
            u = mine[c].values.reshape(len(fl), n)[ix][:, sel].ravel()
            v = ref.column(c).to_numpy().reshape(-1, DEV_DEFAULTS["NHP"])[pos][:, h0:h0 + nh].ravel()
            fu, fv = np.isfinite(u), np.isfinite(v)
            both = fu & fv
            rd = np.abs(u[both].astype(float) / v[both] - 1) if both.any() else np.array([0.0])
            o[c] = {"rows": int(len(u)), "rows_finite_frozen": int(fv.sum()), "finite_pattern_mismatches": int((fu != fv).sum()),
                    "max_relative_difference": float(np.nanmax(rd)) if len(rd) else 0.0,
                    "share_bitwise_equal": float((u[both] == v[both]).mean()) if both.any() else None}
        return o
    sel = (H >= pd.Timestamp(a)) & (H < pd.Timestamp(b))
    main = cmp(sel, a)
    months = {}
    for mth in pd.period_range("2024-06", "2024-12", freq="M"):
        s = (H >= mth.start_time) & (H <= mth.end_time)
        months[str(mth)] = cmp(s, str(mth.start_time))
    ok = all(v["finite_pattern_mismatches"] == 0 and v["max_relative_difference"] <= 1e-6 for v in main.values())
    res = {"label": LABELS["PREP"], "step": "prep_a12", "method": prep_a12.__doc__.replace("\n", " "),
           "L_model": {"path": rel(L_MODEL), "sha256": sha(L_MODEL)}, "G_coefficients": {"path": rel(G_FROZEN), "sha256": sha(G_FROZEN)},
           "window_local_hours": [a, b], "b2_counties": len(fl), "counties_compared": len(common),
           "counties_with_L_training_mean": int(sum(f in cmean.index for f in common)),
           "panel_build": pb, "check_window": main, "by_month_2024_informative": months,
           "criterion": "muL, muG and muT: identical finite pattern and max relative difference <= 1e-6 in the window",
           "pass": bool(ok), "secs": round(time.time() - t0, 1)}
    dump(res, A12)
    if not ok:
        raise RuntimeError("A1.2 prediction-path check failed")


# ----------------------------------------------------------------------------------------------- item 10, 11: NFIRS log
def prep_layer_2025():
    """Item 10: resolve the 2025 NFIRS layer (existence, URL, field schema) from metadata only: the ArcGIS service
    catalog and the layer definition (?f=json). No query that returns records, counts or statistics. The 2024 layer
    definition (development year) is read the same way for a schema comparison."""
    t0 = time.time()
    tag = "CONFIRM prep (item 10; metadata only: no records, counts or statistics)"
    cat = _get_json(nfirs._ROOT + "?f=json", f"{tag}: ArcGIS service catalog, resolve the 2025 NFIRS layer", None)
    names = [s["name"] for s in cat.get("services", []) if s.get("type") == "FeatureServer"]
    res = {"label": LABELS["PREP"], "step": "prep_layer_2025", "method": prep_layer_2025.__doc__.replace("\n", " "),
           "nfirs_services_in_catalog": sorted(nm for nm in names if "NFIRS" in nm.upper())}
    try:
        url = pick_layer(names, 2025)
    except RuntimeError as e:
        res.update(exists=False, error=str(e), secs=round(time.time() - t0, 1))
        dump(res, LAYER25)
        raise
    lay = _get_json(url.replace("/query", "?f=json"), f"{tag}: 2025 layer definition (field schema)", 2025)
    ref = _get_json(nfirs.URL[2024].replace("/query", "?f=json"), f"{tag}: 2024 layer definition (development year; "
                    "schema comparison)", 2024)
    fl = lambda L: {f["name"]: f.get("type") for f in L.get("fields", [])}  # noqa: E731
    f25, f24 = fl(lay), fl(ref)
    need = sorted(set((pull_nfirs_rows.FIELDS + "," + sp.T353_FIELDS + ",INC_TYPE,OBJECTID,INC_DATE").split(",")))
    res.update(exists=True, url=url, service=url.split("/services/")[1].split("/FeatureServer")[0],
               layer_name=lay.get("name"), geometry_type=lay.get("geometryType"),
               fields=[{k: f.get(k) for k in ("name", "type", "alias", "length")} for f in lay.get("fields", [])],
               required_fields=need, missing_required=sorted(set(need) - set(f25)),
               schema_vs_2024={"only_2025": sorted(set(f25) - set(f24)), "only_2024": sorted(set(f24) - set(f25)),
                               "type_changes": {k: [f24[k], f25[k]] for k in sorted(set(f24) & set(f25)) if f24[k] != f25[k]}},
               properties={k: lay.get(k) for k in ("currentVersion", "type", "maxRecordCount", "supportsStatistics",
                                                  "supportsAdvancedQueries", "standardMaxRecordCount", "capabilities")},
               editing_info=lay.get("editingInfo"),
               requests="3 metadata GETs (catalog, 2025 and 2024 layer ?f=json); logged as kind 'metadata'",
               secs=round(time.time() - t0, 1))
    dump(res, LAYER25)
    if res["missing_required"]:
        raise RuntimeError(f"2025 layer lacks required fields {res['missing_required']}")


def prep_log_corrections():
    """Item 11: correction records for the rehearsal query-builder entries logged with the purpose prefix
    'CONFIRM REHEARSAL (development year) (unsealed)': development-year queries, no block unsealed. Appended; the
    original entries are kept."""
    recs = [json.loads(line) for line in open(nfirs.LOG)]
    pre = "CONFIRM REHEARSAL (development year) (unsealed)"
    done = {(r["corrects"]["t_utc"], r["corrects"]["layer"]) for r in recs if r.get("kind") == "correction"}
    n = 0
    for r in recs:
        if r.get("kind") != "correction" and str(r.get("purpose", "")).startswith(pre) and (r["t_utc"], r["layer"]) not in done:
            nfirs._log({"layer": None, "kind": "correction", "rows": None,
                        "corrects": {k: r.get(k) for k in ("t_utc", "layer", "kind", "where", "groupby", "rows", "purpose")},
                        "corrected_purpose": r["purpose"].replace(pre, "CONFIRM REHEARSAL (development year; no sealed "
                                                                       "block, nothing unsealed)"),
                        "reason": "mislabelled: the rehearsal query-builder checks query development layers (2022, "
                                  "2023) with no block unsealed; the purpose template's '(unsealed)' applies to sealed "
                                  "block runs only (template fixed)",
                        "purpose": "CORRECTION of an earlier log entry (no query)"})
            n += 1
    log("corrections appended", n)


# ----------------------------------------------------------------------------------------------- A1.8 calibration
def _full_ok(mask):
    """ok[c, t]: every hour t - 24 .. t + 72 of county c satisfies mask (a pseudo-window fully inside mask)."""
    n, T = mask.shape
    cs = np.zeros((n, T + 1), np.int32)
    np.cumsum(mask, 1, dtype=np.int32, out=cs[:, 1:])
    ok = np.zeros((n, T), bool)
    t = np.arange(24, T - 72)
    ok[:, t] = (cs[:, t + 73] - cs[:, t - 24]) == 97
    return ok


def _event_shifts(ws, ok, T):
    """Per event, the eligible whole-day shifts and, per shift, the event's windows lying fully in ok hours (only
    those windows are used). Eligible shifts, first non-empty level: (1) every window of the event (outage and placebo
    counties) valid; (2) every outage-county window valid; (3) the largest number of valid outage-county windows."""
    D = np.arange(-T + 24, T, 24)
    out, level = {}, {}
    for e, g in ws.groupby("event_id"):
        V = np.zeros((len(g), len(D)), bool)
        for i, r in enumerate(g.itertuples()):
            idx = r.t0 + D
            v = (idx >= 0) & (idx < T)
            v[v] = ok[r.ci, idx[v]]
            V[i] = v
        isO = (g.role == "O").values
        nO = V[isO].sum(0)
        for lv, sel in ((1, V.all(0)), (2, nO == isO.sum()), (3, (nO == nO.max()) & (nO > 0))):
            if sel.any():
                break
        out[int(e)] = (D[sel], V[:, sel], g.index.values)
        level[int(e)] = lv if sel.any() else 0
    return out, level


def _cal_arm(ws, y, muL, shifts, sizes, reps, nb, rate, prof, seed):
    ev = np.array(sorted(ws[ws.role == "O"].event_id.unique()))
    ev = np.array([e for e in ev if len(shifts[int(e)][0])])
    res = {}
    for n in sizes:
        rng = np.random.default_rng(seed + n)
        rows = {"null": [], "injected": []}
        t1 = time.time()
        for r in range(reps):
            sel = ev if n >= len(ev) else rng.choice(ev, n, replace=False)
            parts = []
            for e in sel:
                D, V, ix = shifts[int(e)]
                j = int(rng.integers(len(D)))
                p = ws.loc[ix[V[:, j]]].copy()
                p["t0"] = p.t0.values + D[j]
                parts.append(p)
            wr = pd.concat(parts, ignore_index=True)
            ci_, t0 = wr.ci.values, wr.t0.values
            Y, M = S.wmat(y, ci_, t0), S.wmat(muL, ci_, t0)
            okr = np.isfinite(Y) & np.isfinite(M)
            isO = (wr.role == "O").values
            lam = rate * 1e-5 * np.nan_to_num(wr.peak_out.values)[:, None] * prof[None, :] * isO[:, None]
            inj = rng.poisson(lam)
            N = np.nan_to_num(wr.peak_out.values[isO]).sum()
            true = 1e5 * float((lam * okr).sum()) / N
            W = S.boot_weights(len(sel), int(rng.integers(2 ** 31)), nb)
            Sx = {"L": np.where(okr, M, np.nan)}
            for arm, X in (("null", np.where(okr, Y - M, np.nan)), ("injected", np.where(okr, Y + inj - M, np.nan))):
                st = rate_stats(S.did_fit(wr, {"L": X}, Sx, W), 0)
                rows[arm].append((st["est"], *st["ci95_percentile"], *st["ci95_bca"],
                                  0.0 if arm == "null" else true))
        out = {"events": int(min(n, len(ev))), "replicates": reps, "bootstrap_resamples": nb,
               "secs": round(time.time() - t1, 1)}
        for arm, rr in rows.items():
            a = np.array(rr, float)
            est, lo, hi, blo, bhi, tr = a.T
            mc = lambda p: float(np.sqrt(p * (1 - p) / len(a)))  # noqa: E731
            o = {"mean_estimate": float(est.mean()), "sd_estimate": float(est.std(ddof=1)),
                 "mean_target": float(tr.mean())}
            for lab, l_, h_ in (("percentile", lo, hi), ("bca", blo, bhi)):
                fin = np.isfinite(l_) & np.isfinite(h_)
                lower_gt0 = float(np.mean(l_[fin] > 0))
                excl = float(np.mean((l_[fin] > 0) | (h_[fin] < 0)))
                cov = float(np.mean((l_[fin] <= tr[fin]) & (tr[fin] <= h_[fin])))
                o[lab] = {"finite_intervals": int(fin.sum()), "share_lower_gt_0": lower_gt0, "mc_se_lower_gt_0": mc(lower_gt0),
                          "share_interval_excludes_0": excl, "mc_se_excludes_0": mc(excl),
                          "share_lower_ge_1.0": float(np.mean(l_[fin] >= MATERIALITY)),
                          "coverage_of_target": cov, "mc_se_coverage": mc(cov),
                          "mean_width": float(np.mean(h_[fin] - l_[fin]))}
            out[arm] = o
        res[str(n)] = out
        log("A1.8", n, "events", out["secs"], "s", "null excl0", out["null"]["percentile"]["share_interval_excludes_0"],
            "inj cover", out["injected"]["percentile"]["coverage_of_target"])
    return res


def a18(reps=2000, reps_sens=1000, nb=2000, sizes=(46, 47, 90, 136, 137, 147)):
    """Amendment A1.8 (development only, before unsealing). Placebo-onset arm: each sampled development event is moved
    by a whole number of days (keeping local hour of day) to a random time at which every window of the event
    (outage and placebo counties, hours -24..+72) lies in non-outage hours of the development block; the primary
    estimate (event_rho, L, per 100k customers out) and its event-bootstrap interval are recomputed; the target is 0.
    Injected arm: the same pseudo-onset data plus Poisson excess at the development magnitude (2.81 per 100k
    customers out) in the outage-county windows, spread over hours by the development L event_rho profile (k = -6..72,
    negative hours set to 0) and across windows in proportion to peak customers out; the target is the injected
    expected rate on the rows used. Events are resampled without replacement at the block sizes of R1-R3 (46/47 B2,
    90 B1, 136/137 pooled) and 147 (all). Sensitivity arm: pseudo-windows restricted to L's validation hours
    (held-out weeks or 2024), i.e. outside L's training rows. Switch rule (prereg A1.8): a block uses BCa if the main
    arm's percentile false-positive rate (interval excludes 0) exceeds 10% at any of its sizes."""
    t0_ = time.time()
    xs = os.path.join(XC, "a18")
    fresh(xs)
    S.set_block(**block_cfg("DEV", xs, DEV_XS))
    fips = S.panel_fips()
    y = S.outcome353(fips)
    muL = S.preds(("muL",))["muL"].astype(np.float64)
    nonout = S.exposure(("nonout",))["nonout"][:, S.H0:S.H0 + S.NH3]
    hw = pq.read_table(PANEL_DEV, columns=["heldout_week"]).column("heldout_week").to_numpy(
        zero_copy_only=False).reshape(-1, S.NHP)[:, S.H0:S.H0 + S.NH3]
    yr24 = (pd.date_range(S.T2022, periods=S.NH3, freq="h").year == 2024)[None, :]
    ws = S.select3(pd.read_parquet(os.path.join(DEV_XS, "windows3.parquet"))).reset_index(drop=True)
    x3 = json.load(open(os.path.join(DEV_OUT, "item3_did.json")))
    rate = x3[PRIM_MODE]["pooled"][PRIM_INSTR]["per_100k_customers_out"]["est"]
    pr = np.array([max(0.0, x3[PRIM_MODE]["profile"][str(k)][PRIM_INSTR]["delta"]) if k >= -6 else 0.0 for k in S.KS])
    prof = pr / pr.sum()
    ok_main = _full_ok(nonout)
    sh_main, lv_main = _event_shifts(ws, ok_main, S.NH3)
    ok_val = _full_ok(nonout & (hw | yr24))
    sh_val, lv_val = _event_shifts(ws, ok_val, S.NH3)
    del ok_main, ok_val, hw
    lvc = lambda lv: {str(k): int(v) for k, v in pd.Series(lv).value_counts().sort_index().items()}  # noqa: E731
    res = {"label": "EXPLORATORY/dev: interval calibration on the development block (2022-2024); decided before "
                    "unsealing (prereg Amendment A1.8)",
           "step": "a18", "method": a18.__doc__.replace("\n", " "), "seed": SEED + 800,
           "development_rate_injected": rate, "injection_profile_k_-6_72": {int(k): float(p) for k, p in zip(S.KS, prof) if k >= -6},
           "events": int(ws[ws.role == "O"].event_id.nunique()),
           "events_by_shift_level": {"levels": "1 all windows valid; 2 all outage-county windows valid (invalid placebo "
                                               "windows dropped); 3 most outage-county windows valid (invalid windows "
                                               "dropped); 0 no valid shift (event not sampled)",
                                     "main": lvc(lv_main), "validation_hours": lvc(lv_val),
                                     "level_3_events_main": sorted(e for e, v in lv_main.items() if v == 3)},
           "median_eligible_shifts_per_event": {"main": float(np.median([len(v[0]) for v in sh_main.values()])),
                                                "validation_hours": float(np.median([len(v[0]) for v in sh_val.values()]))}}
    res["main"] = _cal_arm(ws, y, muL, sh_main, sizes, reps, nb, rate, prof, SEED + 800)
    dump(res, A18 + ".partial")
    res["sensitivity_validation_hours"] = _cal_arm(ws, y, muL, sh_val, sizes, reps_sens, nb, rate, prof, SEED + 850)
    sizes_by_block = {"B2": [46, 47], "B1": [90], "pooled": [136, 137]}
    dec = {}
    for b, ns in sizes_by_block.items():
        fpr = {str(n): res["main"][str(n)]["null"]["percentile"]["share_interval_excludes_0"] for n in ns}
        cov = {str(n): res["main"][str(n)]["injected"]["percentile"]["coverage_of_target"] for n in ns}
        sw = any(v > 0.10 for v in fpr.values())
        dec[b] = {"sizes": ns, "false_positive_rate_percentile": fpr, "switch_to_bca": bool(sw),
                  "interval": "bca" if sw else "percentile",
                  "coverage_percentile": cov, "coverage_below_0.90_disclose": bool(any(v < 0.90 for v in cov.values())),
                  "coverage_used_interval": {str(n): res["main"][str(n)]["injected"]["bca" if sw else "percentile"]["coverage_of_target"]
                                             for n in ns}}
    res["switch_rule"] = {"rule": "a block's decision rule uses the BCa interval if the percentile false-positive rate "
                                  "(share of placebo-onset replicates whose 95% interval excludes 0) exceeds 10% at any "
                                  "of the block's sizes; coverage below 0.90 is disclosed beside the block's result",
                          "decisions": dec}
    res["secs"] = round(time.time() - t0_, 1)
    dump(res, A18)
    if os.path.exists(A18 + ".partial"):
        os.remove(A18 + ".partial")
    dump({**interval_config(), "decided_utc": now()}, INTERVAL_CFG)


# ----------------------------------------------------------------------------------------------- freeze
def freeze():
    dr, rh = json.load(open(DRYRUN)), json.load(open(REHEARSAL))
    cur = script_hashes()
    if dr.get("status") != "PASS" or rh.get("status") != "PASS":
        raise RuntimeError(f"dry run {dr.get('status')}, rehearsal {rh.get('status')}: no freeze")
    if dr["scripts"] != cur or rh["scripts"] != cur:
        raise RuntimeError("scripts changed since the dry run or rehearsal: rerun both before freezing")
    if sha(STAGING) != STAGING_SHA:
        raise RuntimeError("frozen staging rule hash differs from the preregistered sha256")
    for pth in (os.path.join(INSTR, "instrument-L-refit.json"), A12):
        if not json.load(open(pth))["pass"]:
            raise RuntimeError(f"{rel(pth)} did not pass: no freeze")
    if json.load(open(INTERVAL_CFG))["source_sha256"] != sha(A18):
        raise RuntimeError("interval-config.json was not derived from the current a1_8-calibration.json")
    osf = json.load(open(OFFSET_SHIFT))
    if {k: v for k, v in osf.items() if k != "written_utc"} != rt(offset_table()):
        raise RuntimeError("offset-shift.json differs from the table recomputed from a1_8-calibration.json")
    if json.load(open(INTERVAL_CFG))["interval_by_block"] != interval_config()["interval_by_block"]:
        raise RuntimeError("interval-config.json does not follow the A2.1 block-matched switch rule")
    files, dirs = freeze_state()
    missing = [k for k, v in files.items() if v["sha256"] is None] + [k for k, v in dirs.items() if v["files"] == 0]
    if missing:
        raise RuntimeError(f"missing frozen inputs: {missing}")
    fz = {"label": "CODE FREEZE (safeguard 2): the runner refuses to unseal if any hash below changes.",
          "frozen_utc": now(), "prereg_sha256": files["confirmatory_preregistration"]["sha256"],
          "staging_rule_sha256": files["staging_rule_frozen"]["sha256"],
          "dry_run": {"status": dr["status"], "completed_utc": dr["completed_utc"], "sha256": files["dry_run"]["sha256"]},
          "rehearsal": {"status": rh["status"], "completed_utc": rh["completed_utc"], "sha256": files["rehearsal"]["sha256"]},
          "scripts": cur, "files": files, "dirs": dirs,
          "instrument_L_note": "Amendment A1 item 1: L was refit before unsealing on its original training rows "
                               "(instruments.fit_l, frozen hyper-parameters and seed) and reproduces predictions.parquet "
                               "bit for bit on every row; the saved model (instrument_L_model_saved) is what B2 loads. "
                               "B1 and B2 may be unsealed in either order.",
          "interval_by_block": json.load(open(INTERVAL_CFG))["interval_by_block"],
          "calibration_arm_by_block_A2_1": {b: d["arm"] for b, d in json.load(open(INTERVAL_CFG))["decisions"].items()},
          "offset_shift_A2_2": {"applies_to": osf["applies_to"], "null_mean_by_events": osf["null_mean_by_events"]},
          "unseal_commands": ["cd experiments && tmux new-session -d -s c28b1 'zsh code/run_confirm.sh unseal_B1'",
                              "cd experiments && tmux new-session -d -s c28b2 'zsh code/run_confirm.sh unseal_B2'",
                              "cd experiments && tmux new-session -d -s c28pool 'zsh code/run_confirm.sh pooled'"]}
    dump(fz, FREEZE)


def manifest():
    """Freeze manifest for external time-stamping: 'sha256  path' (paths relative to the study folder) of the code
    freeze and the files it protects; every hash must equal the one recorded in code-freeze.json."""
    fz = json.load(open(FREEZE))
    paths = [FREEZE, PREREG, os.path.join(HERE, "confirm.py"), os.path.join(HERE, "run_confirm.sh"),
             L_MODEL, os.path.join(INSTR, "instrument_L_cmean.csv"), G_FROZEN, STAGING, COMPARATORS,
             INTERVAL_CFG, OFFSET_SHIFT, A18]
    recorded = {**{v["path"]: v["sha256"] for v in fz["files"].values()},
                **{rel(os.path.join(HERE, k)): v for k, v in fz["scripts"].items()}}
    lines, bad = [], []
    for p in paths:
        h = sha(p)
        if p != FREEZE and recorded.get(rel(p)) != h:
            bad.append(rel(p))
        lines.append(f"{h}  {rel(p)}")
    if bad:
        raise RuntimeError(f"files differ from code-freeze.json: {bad}")
    with open(MANIFEST, "w") as fh:
        fh.write("\n".join(lines) + "\n")
    log("wrote", rel(MANIFEST), sha(MANIFEST))


STEPS = {"a18": a18, "prep_a2": prep_a2, "manifest": manifest, "prep_refit_l": prep_refit_l, "prep_a12": prep_a12, "prep_completeness": prep_completeness,
         "prep_comparators": prep_comparators, "prep_layer_2025": prep_layer_2025,
         "prep_log_corrections": prep_log_corrections, "prep_elig": prep_elig, "prep_events": prep_events, "prep_weather": prep_weather, "prep_g": prep_g,
         "prep_lcheck": prep_lcheck, "prep_b2": prep_b2, "prep_windows": prep_windows, "prep_shadow": prep_shadow,
         "prep_warnings": prep_warnings, "dryrun": dryrun, "rehearsal": rehearsal, "freeze": freeze, "pooled": pooled}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=list(STEPS) + ["run"])
    ap.add_argument("--unseal", choices=["B1", "B2"])
    ap.add_argument("--repair")
    a = ap.parse_args()
    if a.step == "run":
        if not a.unseal:
            ap.error("run needs --unseal B1|B2")
        {"B1": run_b1, "B2": run_b2}[a.unseal](a.repair)
    else:
        if a.unseal:
            ap.error("--unseal applies to 'run' only")
        STEPS[a.step]()
