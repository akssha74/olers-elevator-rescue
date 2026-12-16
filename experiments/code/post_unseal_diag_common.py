"""EXPLORATORY, post-unseal; cannot change the verdict. Shared loaders and the incremental writer of the post-unseal
diagnostics (experiments/derived/post-unseal/diagnostics.json + diagnostics.md, one section at a time).

Inputs are the saved, frozen-path outputs of the unsealed runs; nothing here queries NFIRS or rewrites a frozen file:
  window-level excess and scale matrices of each block (confirm.save_pooled_inputs: pool_353_primary.{parquet,npz}),
  the blocks' item3_did.json, the exposure panels (EAGLE-I customers out) and the IEM VTEC warnings table.
"""
import fcntl
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import confirm as C  # noqa: E402

S = C.S
SEED = C.SEED
LABEL = "EXPLORATORY, post-unseal; cannot change the verdict"
POST = os.path.join(C.DERIVED, "post-unseal")
SECT = os.path.join(POST, "sections")
DIAG_JSON = os.path.join(POST, "diagnostics.json")
DIAG_MD = os.path.join(POST, "diagnostics.md")
XPOST = os.path.join(C.SCR, "post-unseal")
ORDER = ("D1", "D2", "D3", "D4")
NB = 2000

BLOCKS = {
    "DEV": {"desc": "development 2022-2024 (dry-run inputs; reproduce derived/strengthen)",
            "prefix": os.path.join(C.XC, "dryrun", "pool_353_primary"),
            "item3": os.path.join(C.OUTC, "dryrun", "item3_did.json"),
            "panel": C.PANEL_DEV, "P0": "2019-01-01", "T0": "2022-01-01"},
    "B1": {"desc": "B1 2020-2021 (confirmatory block, unsealed)",
           "prefix": os.path.join(C.XC, "B1", "block", "pool_353_primary"),
           "item3": os.path.join(C.OUTC, "B1", "item3_did.json"),
           "panel": C.PANEL_DEV, "P0": "2019-01-01", "T0": "2020-01-01"},
    "B2_rule": {"desc": "B2 2025 with the A1.1 completeness rule (the R2 result)",
                "prefix": os.path.join(C.XC, "B2", "block_rule", "pool_353_primary"),
                "item3": os.path.join(C.OUTC, "B2", "completeness_rule", "item3_did.json"),
                "panel": os.path.join(C.XC, "B2", "panel.parquet"), "P0": "2024-06-01", "T0": "2025-01-01"},
    "B2_norule": {"desc": "B2 2025 without the A1.1 completeness rule (reported)",
                  "prefix": os.path.join(C.XC, "B2", "block", "pool_353_primary"),
                  "item3": os.path.join(C.OUTC, "B2", "item3_did.json"),
                  "panel": os.path.join(C.XC, "B2", "panel.parquet"), "P0": "2024-06-01", "T0": "2025-01-01"},
}
SEG_H = {s: list(range(a, b + 1)) for s, (a, b) in S.SEGS.items()}


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def rel(p):
    return C.rel(p)


def jsonable(o):
    return json.loads(json.dumps(o, default=S._default))


# ----------------------------------------------------------------------------------------------- block data
def load_block(b):
    """Windows (primary: DQ rule, 250 km placebo, placebo peak fraction < 1%) and L excess / expected matrices."""
    ws, X, Sx = C.load_windows(BLOCKS[b]["prefix"])
    return ws, X["L"], Sx["L"]


def item3(b):
    return json.load(open(BLOCKS[b]["item3"]))


def fit(ws, XL, SL, W, mode="event_rho"):
    return S.did_fit(ws, {"L": XL}, {"L": SL}, W, mode=mode)


def rate_full(f):
    iP = [S.SEGN.index(s) for s in S.POST]
    return 1e5 * float(f["full"][0, iP, 0].sum()) / float(f["N"][:, 0].sum())


def check_reproduces(b, ws, XL, SL):
    """The loaded matrices reproduce the block's frozen primary estimate and percentile interval exactly."""
    x3 = item3(b)
    E = ws[ws.role == "O"].event_id.nunique()
    W = S.boot_weights(E, SEED + 300)
    rep = S.did_report(fit(ws, XL, SL, W), ["L"])["L"]["per_100k_customers_out"]
    ref = x3["event_rho"]["pooled"]["L"]["per_100k_customers_out"]
    return {"est": rep["est"], "ci95": rep["ci95"], "frozen_est": ref["est"], "frozen_ci95": ref["ci95"],
            "exact": bool(rep["est"] == ref["est"] and list(rep["ci95"]) == list(ref["ci95"]))}, W


def hourly_arrays(ws, XL, SL):
    """Per-event hourly (k = -24..72) outage and placebo sums: excess X, expected M, observed O = X + M."""
    ev = np.array(sorted(ws.event_id[ws.role == "O"].unique()))
    st = np.zeros(len(ws), int)
    XOh, MOh, XPh, MPh = S.event_arrays(ws, {"L": XL}, {"L": SL}, st, 1, ev, bins="hour")
    return ev, XOh[:, 0, :, 0], MOh[:, 0, :, 0], XPh[:, :, 0], MPh[:, :, 0]


def kidx(ks):
    return np.array([int(np.where(S.KS == k)[0][0]) for k in ks])


def panel_nhp(panel):
    f = pq.read_table(panel, columns=["fips"]).column("fips").to_numpy()
    _, cnt = np.unique(f, return_counts=True)
    return int(cnt[0])


def exposure_windows(b, ws, ks, cols=("out", "frac")):
    """EAGLE-I exposure (panel columns, local hours) for each window at hours ks relative to its onset."""
    cfg = BLOCKS[b]
    nhp = panel_nhp(cfg["panel"])
    h0 = C.nhours(cfg["P0"], cfg["T0"])
    t = pq.read_table(cfg["panel"], columns=list(cols))
    out = {}
    for c in cols:
        a = t.column(c).to_numpy().reshape(-1, nhp)
        out[c] = S.wmat(a, ws.ci.values, ws.t0.values, ks=np.asarray(ks), offset=h0)
    return out


def county_names():
    cty = C.counties().set_index("fips")
    return {int(f): f"{r['name']}, {r['state_abbr']}" for f, r in cty[["name", "state_abbr"]].iterrows()}


def warnings_table():
    c = C.load_warnings()
    return c[~c.never_active]


def active_warnings(wt, fips, a, b):
    """VTEC W warnings (phenomena codes) in county fips overlapping [a, b] (UTC)."""
    g = wt[wt.fips == fips]
    m = (g.utc_issue <= b) & (g.utc_expire >= a)
    return sorted(set(g.loc[m, "phenomena"]))


# ----------------------------------------------------------------------------------------------- writer
def _atomic(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w") as f:
        f.write(text)
    os.replace(path + ".tmp", path)


HEADER = f"""# Post-unseal diagnostics — {LABEL}

**{LABEL}.** The preregistered verdict (`reviews/confirmation-verdict.json`) is **NOT CONFIRMED** and final. Every
number below is exploratory, computed after both sealed blocks were read, and cannot change R1–R4, the verdict or
any preregistered estimate. Sections are written one at a time as each diagnostic finishes; the JSON twin is
`diagnostics.json` (same section keys). Scripts: `experiments/code/post_unseal_diag_*.py`. No NFIRS query was made
unless a section says so (every such query would be in `experiments/logs/outcome-access.jsonl` with purpose
"post-unseal diagnostic").

Primary endpoint used throughout: event_rho, learned counterfactual L, excess NFIRS 353 per 100,000 customers out,
k = −6..+72 (segments: pre −24..−7, lead −6..−1, h0_23, h24_47, h48_72).
"""


def write_section(key, obj, md):
    """Write one section of diagnostics.json and its markdown fragment, then reassemble diagnostics.md."""
    os.makedirs(SECT, exist_ok=True)
    with open(os.path.join(POST, ".write.lock"), "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        d = json.load(open(DIAG_JSON)) if os.path.exists(DIAG_JSON) else {
            "label": LABEL, "verdict_source": "reviews/confirmation-verdict.json", "verdict": "NOT CONFIRMED (final)",
            "sections": {}}
        d["sections"][key] = jsonable({"label": LABEL, "written_utc": now(), **obj})
        d["updated_utc"] = now()
        _atomic(DIAG_JSON, json.dumps(d, indent=1))
        _atomic(os.path.join(SECT, f"{key}.md"), md.rstrip() + "\n")
        parts = [HEADER]
        for k in ORDER:
            p = os.path.join(SECT, f"{k}.md")
            if os.path.exists(p):
                parts.append(open(p).read())
        _atomic(DIAG_MD, "\n".join(parts))
        fcntl.flock(lk, fcntl.LOCK_UN)
    print(time.strftime("%H:%M:%S"), "wrote section", key, "->", rel(DIAG_JSON), rel(DIAG_MD), flush=True)


def f2(v, d=2):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "—"
    return f"{v:.{d}f}"


def fci(c, d=2):
    return f"[{f2(c[0], d)}, {f2(c[1], d)}]" if c is not None and c[0] is not None else "—"
