"""CONFIRM-v2 C1 prep (exposure/eligibility; no 353/321): shared paths and helpers of the v2_c1_*.py steps.

Block C1 = 2019 NFIRS events (research/confirmatory-preregistration-v2.md; research/next-test-2019-audit.md sections 1
and 2). The prep steps read exposure (EAGLE-I, Open-Meteo weather, NWS warnings), the inputs of the frozen instruments
and outcome-blind eligibility aggregates. No observed type-353 or 321 count of a 2019 outage or placebo window is
tabulated, printed, plotted or written. The frozen modules (confirm.py, strengthen.py, panel.py, instruments.py,
events.py, ...) are imported, never edited; the steps write only under derived/confirm-v2/C1 and scratch/confirm-v2/C1.
"""
import hashlib
import json
import os
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import confirm as C  # noqa: E402

EXP = C.EXP
STUDY = C.STUDY
OUT = os.path.join(C.DERIVED, "confirm-v2", "C1")
XS = os.path.join(C.SCR, "confirm-v2", "C1")
os.makedirs(OUT, exist_ok=True)
os.makedirs(XS, exist_ok=True)
PURPOSE = "CONFIRM-v2 C1 prep (exposure/eligibility; no 353/321):"
LABEL = ("CONFIRM-v2 C1 PREP (exposure/eligibility only): no type-353 or 321 count of a 2019 outage or placebo window "
         "was read, tabulated or written; research/confirmatory-preregistration-v2.md")

C1_P0 = pd.Timestamp("2019-01-01 00:00")       # local hour of C1 prediction row 0 (as the development panel: no 2018)
C1_END = pd.Timestamp("2020-01-08 00:00")      # exclusive; covers k = +72 of any 2019 onset
N19 = C.nhours("2019-01-01", "2020-01-01")

WEATHER19 = os.path.join(XS, "weather_daily_2019.parquet")
EXPOSURE19 = os.path.join(XS, "exposure_2019.parquet")
PREDG19 = os.path.join(XS, "pred_G_2019.parquet")
PANEL19_DIR = os.path.join(XS, "panel_2019")
ELIG19 = os.path.join(OUT, "eligibility-E19.csv")
E19_DIR = os.path.join(XS, "e19", "county")

FROZEN_CODE = ("confirm.py", "strengthen.py", "run_confirm.sh", "panel.py", "instruments.py", "events.py",
               "weather_om.py", "common.py", "nfirs.py", "estimate.py", "ledger.py")


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def log(*a):
    print(now(), *a, flush=True)


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def rel(path):
    return os.path.relpath(path, STUDY)


def _default(o):
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (pd.Timestamp, pd.Timedelta)):
        return str(o)
    if hasattr(o, "item"):
        return o.item()
    return str(o)


def dump(obj, name):
    """Write OUT/name atomically with the C1 prep label."""
    path = os.path.join(OUT, name)
    with open(path + ".tmp", "w") as f:
        json.dump({"label": LABEL, **obj}, f, indent=1, default=_default)
    os.replace(path + ".tmp", path)
    log("wrote", rel(path))
    return path


def frozen_hashes():
    return {n: sha(os.path.join(HERE, n)) for n in FROZEN_CODE}


def c1_hours():
    return pd.date_range(C1_P0, C1_END - pd.Timedelta(hours=1), freq="h")
