"""EXPLORATORY strengthening items 3-8 of research/strengthening-plan-v2.md (incl. 'v2.1 refinements').

Development data only; never confirmation. Specification: derived/strengthen/notes-items3-8.json ('spec', written
before any outcome-bearing step). Items 1-2 (warnings, instrument variance) belong to warnings_full.py and
instruments_var.py and are not touched here.

Outcome access: NFIRS outcomes (353 here; 311/321 via strengthen_pull.py) are loaded only for local wall-clock hours
2022-01-01 00:00 .. 2024-12-31 23:00 (pyarrow row filter), i.e. the 2022-2024 pilot events' windows, their
placebo counties and pre-window baselines. Nothing from 2019-2021 or 2025 outcome data is loaded, so no outcome inside
a 2020-2021 outage window is read. 2020-2021 and 2025 enter item 8 through EAGLE-I exposure (and instrument
predictions, which are not outcomes) only.

Run directly, every step uses the development block. confirm.py reuses the steps for the confirmatory blocks through
set_block() (years, panel, events, eligibility, output folders); the estimators are unchanged.

usage: strengthen.py {windows|did|dense|ruh|med|robust|power|summary}
  windows  exposure-only: item-3 outage/placebo windows, DQ rule, item-6 pull intervals
  did      item 3 event-study DiD (T, G, L)
  dense    item 4 dense-metro estimand with the relaxed outage definition, share20 tiers
  ruh      item 5 rescue-unit-hours and the frozen staging rule (needs strengthen_pull.py t353)
  med      item 6 medical co-outcome 321/311 (needs strengthen_pull.py med + drift)
  robust   item 7 robustness
  power    item 8 power projections (exposure only for the blocks)
  summary  derived/strengthen/strengthen-summary.md
"""
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from common import DERIVED, RAW, SCR, SEED, counties, haversine, load_hourly, mcc  # noqa: E402
import estimate as est  # noqa: E402

OUT = os.path.join(DERIVED, "strengthen")
XS = os.path.join(SCR, "strengthen")
os.makedirs(OUT, exist_ok=True)
os.makedirs(XS, exist_ok=True)
NOTES = os.path.join(OUT, "notes-items3-8.json")
LABEL = ("EXPLORATORY (development). 2022-2024 pilot events only for outcomes; 2020-2021 outage windows and all 2025 "
         "NFIRS data sealed (exposure only in item 8). Informs the confirmatory preregistration; not confirmatory evidence.")
PANEL = os.path.join(SCR, "panel", "panel.parquet")
PRED = os.path.join(SCR, "panel", "predictions.parquet")
NB = 2000
INSTR = ["T", "G", "L"]
PRIM = "G"
NHP = 52608                    # panel hours per county, 2019-01-01 .. 2024-12-31 (local)
H0 = 26304                     # panel hour index of 2022-01-01 00:00 local
NH3 = NHP - H0                 # 2022-2024 local hours
T2022 = pd.Timestamp("2022-01-01 00:00")
# Block configuration. The defaults are the development block; confirm.py calls set_block() to run the same steps on
# another block of years. T2022 and NH3 are then the block's first local hour and length, H0 its offset in the panel.
YEARS = (2022, 2023, 2024)
T_END = pd.Timestamp("2025-01-01 00:00")      # exclusive end of the block's local hours
P0 = pd.Timestamp("2019-01-01 00:00")         # local hour of panel row 0
ACS_DIR = os.path.join(SCR, "strengthen")
MED = os.path.join(XS, "med")
DRIFT = os.path.join(XS, "drift")
DRIFT_DIRS = None                             # None: (DRIFT,)
DRIFT_YEARS = (2019, 2022, 2023, 2024)
DRIFT_PAIRS = ((2019, 2022), (2022, 2023), (2023, 2024))
DRIFT_COUNTIES = None                         # None: every county file found
DRIFT_NOTE = "2020 and 2021 not queried (seal-conservative)"
WEATHER = (os.path.join(SCR, "weather_daily.parquet"),)
ROWS353 = (os.path.join(SCR, "nfirs", "rows_353.parquet"),)
T353 = os.path.join(RAW, "nfirs", "nfirs_353t_{}.jsonl.gz")
CUT = None                                    # frozen share20 cutpoints; None: computed from the development pool
STAGING_FREEZE = True                         # item 5 freezes the staging rule (development block only)
EVENTS = None                                 # callable -> (episodes, events with the block's 'pilot' flag)
ELIGIBILITY = None                            # callable -> ({(fips, year): (eligible, eligible_v2)}, table)
BLOCK_KEYS = ("OUT", "XS", "LABEL", "PANEL", "PRED", "NHP", "H0", "NH3", "T2022", "YEARS", "T_END", "P0", "MED",
              "DRIFT", "DRIFT_DIRS", "DRIFT_YEARS", "DRIFT_PAIRS", "DRIFT_COUNTIES", "DRIFT_NOTE", "WEATHER", "ROWS353",
              "T353", "CUT", "STAGING_FREEZE", "EVENTS", "ELIGIBILITY")
KS = np.arange(-24, 73)
SEGS = {"pre": (-24, -7), "lead": (-6, -1), "h0_23": (0, 23), "h24_47": (24, 47), "h48_72": (48, 72)}
SEGN = list(SEGS)
POST = ["lead", "h0_23", "h24_47", "h48_72"]
K2S = np.array([next(i for i, (a, b) in enumerate(SEGS.values()) if a <= k <= b) for k in KS])
BANDS = ["00-06", "06-12", "12-18", "18-24"]
TIERS = ["T1_low", "T2_mid", "T3_high", "D10_dense"]
RADIUS = 250.0


def _default(o):
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, (pd.Timestamp,)):
        return str(o)
    if hasattr(o, "item"):
        return o.item()
    return str(o)


def save(obj, name):
    obj = {"label": LABEL, **obj}
    path = os.path.join(OUT, name)
    with open(path + ".tmp", "w") as f:
        json.dump(obj, f, indent=1, default=_default)
    os.replace(path + ".tmp", path)
    print(f"wrote {path}", flush=True)


def note(kind, text):
    """Append a deviation or operational note to notes-items3-8.json."""
    n = json.load(open(NOTES))
    rec = {"t_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "text": text}
    if not any(r.get("text") == text for r in n[kind]):
        n[kind].append(rec)
        with open(NOTES + ".tmp", "w") as f:
            json.dump(n, f, indent=1)
        os.replace(NOTES + ".tmp", NOTES)


def set_block(**kw):
    unknown = set(kw) - set(BLOCK_KEYS)
    if unknown:
        raise KeyError(f"not block settings: {sorted(unknown)}")
    globals().update(kw)
    os.makedirs(OUT, exist_ok=True)
    os.makedirs(XS, exist_ok=True)


def load_events():
    return EVENTS() if EVENTS is not None else est.load_events()


def eligibility():
    return ELIGIBILITY() if ELIGIBILITY is not None else est.eligibility()


def ci(a):
    a = np.asarray(a, float)
    a = a[np.isfinite(a)]
    if len(a) == 0:
        return [None, None]
    return [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]


def boot_weights(G, seed, nb=NB):
    rng = np.random.default_rng(seed)
    return np.stack([np.bincount(rng.integers(G, size=G), minlength=G).astype(float) for _ in range(nb)])


# ----------------------------------------------------------------------------------------------- data access
def panel_fips():
    f = pq.read_table(PANEL, columns=["fips"]).column("fips").to_numpy()
    uf, first, cnt = np.unique(f, return_index=True, return_counts=True)
    assert np.all(cnt == NHP) and np.all(first == np.arange(len(uf)) * NHP), "panel not county-contiguous"
    return uf.astype(int)


def exposure(cols=("out", "frac", "nonout")):
    """Full-range (2019-2024) exposure arrays, shape (n_counties, NHP). Exposure only; no outcome."""
    t = pq.read_table(PANEL, columns=list(cols))
    return {c: t.column(c).to_numpy().reshape(-1, NHP) for c in cols}


def preds(cols=("muT", "muG", "muL"), full=False):
    t = pq.read_table(PRED, columns=list(cols))
    out = {}
    for c in cols:
        a = t.column(c).to_numpy().reshape(-1, NHP)
        out[c] = a if full else np.ascontiguousarray(a[:, H0:H0 + NH3])
    return out


def outcome353(fips):
    """NFIRS 353 counts for the block's local hours only (row filter; development 2022-01-01 .. 2024-12-31),
    shape (n_counties, NH3)."""
    t = pq.read_table(PANEL, columns=["fips", "hour", "y"], filters=[("hour", ">=", T2022), ("hour", "<", T_END)])
    hr = t.column("hour").to_numpy()
    assert len(hr) == len(fips) * NH3 and pd.Timestamp(hr.min()) == T2022, "outcome row filter failed"
    f = t.column("fips").to_numpy().reshape(-1, NH3)
    assert np.all(f[:, 0] == fips)
    return t.column("y").to_numpy().reshape(-1, NH3).astype(np.float64)


def acs_occupied():
    def sf(year):
        d = pd.read_csv(os.path.join(ACS_DIR, f"acsdt5y{year}-b25002.dat"), sep="|", dtype=str)
        d = d[d.GEO_ID.str.startswith("0500000US")].copy()
        d["fips"] = d.GEO_ID.str[-5:].astype(int)
        return d
    a, b = sf(2023), sf(2021)
    occ = pd.concat([a[a.fips // 1000 != 9], b[b.fips // 1000 == 9]]).set_index("fips").B25002_E002.astype(float)
    return occ


def dq_table(fips_list):
    occ = acs_occupied()
    m = pd.Series(mcc())
    d = pd.DataFrame({"fips": fips_list})
    d["mcc"] = d.fips.map(m)
    d["occ"] = d.fips.map(occ)
    d["ratio"] = d.mcc / d.occ
    d["dq_pass"] = d.ratio >= 0.5
    return d.set_index("fips")


def share20_tiers(cty, pool):
    s = cty.share20.reindex(sorted(pool)).dropna()
    q1, q2, q9 = s.quantile([1 / 3, 2 / 3, 0.9]).values
    return {"q33": float(q1), "q67": float(q2), "q90": float(q9), "n_counties": int(len(s))}


def tier_of(share, cut):
    t = np.where(share <= cut["q33"], 0, np.where(share <= cut["q67"], 1, 2))
    return t, share >= cut["q90"]


def local_index(ts_utc, tz):
    """UTC timestamp -> index into the block's local-hour arrays (may be negative or >= NH3)."""
    return int((est.to_local(ts_utc, tz).floor("h") - P0) / pd.Timedelta(hours=1)) - H0


# ----------------------------------------------------------------------------------------------- windows
def wmat(arr, ci_, t0, ks=KS, offset=0):
    """Window matrix arr[ci, offset + t0 + k] (NaN outside the array)."""
    idx = offset + t0[:, None] + ks[None, :]
    ok = (idx >= 0) & (idx < arr.shape[1])
    v = arr[ci_[:, None], np.clip(idx, 0, arr.shape[1] - 1)].astype(np.float64)
    v[~ok] = np.nan
    return v


def rowmax(a):
    ok = np.isfinite(a)
    with np.errstate(all="ignore"):
        m = np.max(np.where(ok, a, -np.inf), axis=1)
    return np.where(ok.any(1), m, np.nan)


def window_exposure(w, ex=None, cols=(("", "t0"), ("_alt", "t0_alt"))):
    """Exposure summaries per window (in place): peak fraction out over k = -24..72, peak customers out over
    k = 0..72, newly-out customers over k = -6..72, customers out at k = 0."""
    ex = ex or exposure(("out", "frac"))
    for tag, col in cols:
        if col not in w:
            continue
        w["peakfrac" + tag] = rowmax(wmat(ex["frac"], w.ci.values, w[col].values, offset=H0))
        o = wmat(ex["out"], w.ci.values, w[col].values, ks=np.arange(-25, 73), offset=H0)
        w["peak_out" + tag] = rowmax(o[:, 25:])
        d1 = np.clip(np.diff(o, axis=1), 0, None)             # k = -24..72
        w["newly_out" + tag] = np.nansum(d1[:, 18:], axis=1)   # k = -6..72
        w["out0" + tag] = o[:, 25]
    return w


def placebo_candidates(ev_row, epc_first, elig_f, cix, cty, radius=RADIUS):
    """Hazard-only placebo candidates of an event: eligible, in panel, not an episode county, <= radius km."""
    cands = [f for f in elig_f.get(ev_row.year, ()) if f in cix and f not in epc_first.index]
    if not cands:
        return []
    lat, lon = cty.lat.reindex(cands).values, cty.lon.reindex(cands).values
    d = haversine(ev_row.lat, ev_row.lon, lat, lon)
    elat, elon = cty.lat.reindex(epc_first.index).values, cty.lon.reindex(epc_first.index).values
    out = []
    for f, dd, la, lo in zip(cands, d, lat, lon):
        if dd <= radius:
            j = int(np.nanargmin(haversine(la, lo, elat, elon)))
            out.append((f, float(dd), epc_first.index[j], epc_first.iloc[j]))
    return out


def build_windows3():
    """Item-3 windows (exposure only): outage and placebo county windows of the 2022-2024 pilot events."""
    t0_ = time.time()
    fips = panel_fips()
    cix = {int(f): i for i, f in enumerate(fips)}
    cty = counties().set_index("fips")
    elig, el = eligibility()
    elig_f = {}
    for (f, yy), (ok, _) in elig.items():
        if ok:
            elig_f.setdefault(yy, set()).add(int(f))
    dq = dq_table(fips)
    pool = {f for yy in (2022, 2023, 2024) for f in elig_f.get(yy, ()) if f in cix and dq.dq_pass.get(f, False)}
    cut = dict(CUT) if CUT is not None else share20_tiers(cty, pool)
    ep, ev = load_events()
    pv = ev[ev.pilot]
    recs = []
    for e in pv.itertuples():
        first = ep[ep.event_id == e.event_id].groupby("fips").onset.min()
        for f, on in first.items():
            f = int(f)
            if not elig.get((f, e.year), (False, False))[0] or f not in cix:
                continue
            recs.append({"event_id": int(e.event_id), "year": int(e.year), "fips": f, "role": "O", "onset_utc": on,
                         "alt_onset_utc": on, "dist_km": np.nan, "nearest_fips": f})
        for f, dd, nf, non in placebo_candidates(e, first, elig_f, cix, cty):
            recs.append({"event_id": int(e.event_id), "year": int(e.year), "fips": int(f), "role": "P", "onset_utc": non,
                         "alt_onset_utc": e.start, "dist_km": dd, "nearest_fips": int(nf)})
    w = pd.DataFrame(recs)
    w["ci"] = w.fips.map(cix).astype(int)
    tz = cty.tzid
    w["t0"] = [local_index(o, tz[f]) for o, f in zip(w.onset_utc, w.fips)]
    w["t0_alt"] = [local_index(o, tz[f]) for o, f in zip(w.alt_onset_utc, w.fips)]
    w["onset_local"] = [str(est.to_local(o, tz[f]).floor("h")) for o, f in zip(w.onset_utc, w.fips)]
    w["hod"] = [est.to_local(o, tz[f]).hour for o, f in zip(w.onset_utc, w.fips)]
    w["band"] = w.hod // 6
    w["dq_pass"] = w.fips.map(dq.dq_pass).fillna(False).astype(bool)
    w["share20"] = w.fips.map(cty.share20).astype(float)
    t, d10 = tier_of(w.share20.values, cut)
    w["tier"] = t
    w["d10"] = d10
    window_exposure(w)
    w["placebo_ok"] = (w.role == "P") & (w.peakfrac < 0.01)
    w["placebo_ok_alt"] = (w.role == "P") & (w.peakfrac_alt < 0.01)
    w.to_parquet(os.path.join(XS, "windows3.parquet"), index=False)
    # item-6 pull intervals: union over outage and primary placebo windows of [t0 - 24 - 57 d, t0 + 72], merged when
    # the gap is <= 7 days, clipped to 2022-2024, split by calendar year (layer)
    evo = set(w[(w.role == "O") & w.dq_pass].event_id)
    use = w[w.dq_pass & ((w.role == "O") | w.placebo_ok) & w.event_id.isin(evo)]
    iv = []
    for f, g in use.groupby("fips"):
        segs = sorted((max(0, int(t) - 24 - 57 * 24), min(NH3 - 1, int(t) + 72)) for t in g.t0)
        segs = [s for s in segs if s[1] >= s[0]]
        merged = []
        for a, b in segs:
            if merged and a <= merged[-1][1] + 168:
                merged[-1][1] = max(merged[-1][1], b)
            else:
                merged.append([a, b])
        for a, b in merged:
            ta, tb = T2022 + pd.Timedelta(hours=a), T2022 + pd.Timedelta(hours=b + 1)
            for yy in range(ta.year, (tb - pd.Timedelta(seconds=1)).year + 1):
                pa, pb = max(ta, pd.Timestamp(f"{yy}-01-01")), min(tb, pd.Timestamp(f"{yy + 1}-01-01"))
                if pb > pa:
                    iv.append({"fips": int(f), "year": yy, "a": pa, "b": pb})
    iv = pd.DataFrame(iv)
    iv.to_parquet(os.path.join(XS, "med_intervals.parquet"), index=False)
    cand = w[(w.role == "O") | w.placebo_ok]
    cy = cand.drop_duplicates(["fips", "year"])
    res = {"step": "windows3", "share20_cutpoints": cut,
           "dq_rule": {"counties_in_panel": int(len(fips)),
                       "panel_counties_failing": int((~dq.dq_pass).sum()),
                       "failing_counties": [{"fips": int(f), "county": f"{cty.name.get(f)}, {cty.state_abbr.get(f)}",
                                             "mcc": None if pd.isna(r.mcc) else float(r.mcc), "occupied_units": float(r.occ),
                                             "ratio": None if pd.isna(r.ratio) else float(r.ratio)}
                                            for f, r in dq[~dq.dq_pass].iterrows()],
                       "outage_windows_excluded": int(((w.role == "O") & ~w.dq_pass).sum()),
                       "outage_windows_total": int((w.role == "O").sum()),
                       "outage_events_losing_all_counties": int(len(set(w[w.role == "O"].event_id) -
                                                                    set(w[(w.role == "O") & w.dq_pass].event_id))),
                       "placebo_windows_excluded": int((w.placebo_ok & ~w.dq_pass).sum()),
                       "placebo_windows_total": int(w.placebo_ok.sum()),
                       "candidate_county_years_excluded": int((~cy.dq_pass).sum()),
                       "candidate_county_years_total": int(len(cy)),
                       "candidate_counties_excluded": int((~cand.drop_duplicates("fips").dq_pass).sum())},
           "n_outage_windows_dq": int(((w.role == "O") & w.dq_pass).sum()),
           "n_events_with_outage_dq": int(w[(w.role == "O") & w.dq_pass].event_id.nunique()),
           "n_placebo_windows_dq": int((w.placebo_ok & w.dq_pass).sum()),
           "n_events_with_placebo_dq": int(w[w.placebo_ok & w.dq_pass].event_id.nunique()),
           "placebo_rejected_peakfrac_ge_1pct": int(((w.role == "P") & ~w.placebo_ok).sum()),
           "item6_intervals": {"n": int(len(iv)), "counties": int(iv.fips.nunique()),
                               "hours": float(((iv.b - iv.a) / pd.Timedelta(hours=1)).sum()),
                               "by_year": iv.groupby("year").size().to_dict()},
           "secs": round(time.time() - t0_, 1)}
    save(res, "windows3.json")
    return w


# ----------------------------------------------------------------------------------------------- DiD engine
def did_engine(XO, MO, XP, MP, bin2seg, W, kappa=None):
    """Event-study DiD with an event-level hazard-only relative excess rho_es.

    XO, MO: (E, Q, NB, m) outage excess and scale (expected count) by event, stratum, bin, instrument.
    XP, MP: (E, S, m) placebo excess and scale by event and segment. bin2seg: (NB,) segment of each bin.
    W: (B, E) bootstrap (or deletion) weights. kappa: (S, m) credibility weight in expected-count units,
    rho_es = (XP_es + kappa_s rho_s) / (MP_es + kappa_s) with rho_s the pooled placebo relative excess recomputed
    under each weight vector: kappa = 0 is the prespecified event-specific rho (pooled rho where MP_es = 0),
    kappa = inf is the fully pooled rho, the empirical-Bayes kappa is from eb_kappa. Returns full-sample totals
    (Q, NB, m), weighted totals (B, Q, NB, m), event-level totals (E, Q, NB, m) and the mask MP_es = 0 (E, S, m).
    """
    S_, m_ = XP.shape[1], XP.shape[2]
    kap = np.zeros((S_, m_)) if kappa is None else np.broadcast_to(np.asarray(kappa, float), (S_, m_))
    inf = np.isinf(kap)[None]
    den = MP + np.where(np.isinf(kap), 0.0, kap)[None]
    with np.errstate(divide="ignore", invalid="ignore"):
        c = np.where(inf | (den <= 0), 0.0, XP / np.where(den > 0, den, 1.0))
        d = np.where(inf | (den <= 0), 1.0, np.where(np.isinf(kap), 0.0, kap)[None] / np.where(den > 0, den, 1.0))
    cb, db = c[:, bin2seg, :], d[:, bin2seg, :]
    fixed = XO - MO * cb[:, None]
    fbM = MO * db[:, None]
    pool = XP.sum(0) / np.where(MP.sum(0) > 0, MP.sum(0), np.nan)
    pool = np.nan_to_num(pool)
    full = fixed.sum(0) - fbM.sum(0) * pool[bin2seg][None]
    ev_tot = fixed - fbM * pool[bin2seg][None, None]
    wx, wm = np.einsum("be,esm->bsm", W, XP), np.einsum("be,esm->bsm", W, MP)
    with np.errstate(divide="ignore", invalid="ignore"):
        pb = np.nan_to_num(wx / wm)
    boot = np.einsum("be,eqnm->bqnm", W, fixed) - np.einsum("be,eqnm->bqnm", W, fbM) * pb[:, bin2seg][:, None]
    return full, boot, ev_tot, ~(MP > 0)


def eb_kappa(XP, MP):
    """Method-of-moments credibility weight per segment and instrument for the events' placebo relative rates.

    r_e = (XP_e + MP_e) / MP_e (observed / expected); rbar = pooled; Q = sum MP_e (r_e - rbar)^2;
    between-event variance v = max(0, (Q - (n - 1) rbar) / (sum MP - sum MP^2 / sum MP)) (Poisson within-event
    variance rbar / MP_e); kappa = rbar / v (gamma-Poisson prior weight in expected counts; inf if v = 0)."""
    S_, m_ = XP.shape[1], XP.shape[2]
    kap = np.full((S_, m_), np.inf)
    info = {}
    for s in range(S_):
        for j in range(m_):
            M = MP[:, s, j]
            ok = M > 0
            if ok.sum() < 3:
                continue
            Yo, Mo = XP[ok, s, j] + M[ok], M[ok]
            rbar = Yo.sum() / Mo.sum()
            Q = float((Mo * (Yo / Mo - rbar) ** 2).sum())
            den = Mo.sum() - (Mo ** 2).sum() / Mo.sum()
            v = max(0.0, (Q - (ok.sum() - 1) * rbar) / den)
            kap[s, j] = rbar / v if v > 0 else np.inf
            info[f"{SEGN[s] if S_ == len(SEGN) else s}_{j}"] = {"rbar": float(rbar), "v_between": float(v),
                                                                "kappa": float(kap[s, j]), "n_events": int(ok.sum())}
    return kap, info


ESTIMATORS = ("event_rho", "eb_rho", "pooled_rho")


def kappa_for(mode, XP, MP):
    if mode == "event_rho":
        return np.zeros((XP.shape[1], XP.shape[2]))
    if mode == "pooled_rho":
        return np.full((XP.shape[1], XP.shape[2]), np.inf)
    return eb_kappa(XP, MP)[0]


def event_arrays(w, vals_x, vals_m, strata, nq, ev_ids, bins="seg"):
    """Aggregate window x hour matrices to event arrays.

    w: window table (role O/P), vals_x / vals_m: dict instrument -> (n_windows, len(KS)) with NaN = unusable.
    strata: (n_windows,) stratum index for O windows. bins: 'seg' (5 segments) or 'hour' (97 hours).
    """
    E = len(ev_ids)
    eix = {e: i for i, e in enumerate(ev_ids)}
    ei = w.event_id.map(eix).values
    isO = (w.role == "O").values
    nb = len(SEGS) if bins == "seg" else len(KS)
    kb = K2S if bins == "seg" else np.arange(len(KS))
    m = len(vals_x)
    XO = np.zeros((E, nq, nb, m))
    MO = np.zeros((E, nq, nb, m))
    XP = np.zeros((E, nb, m))
    MP = np.zeros((E, nb, m))
    for j, k in enumerate(vals_x):
        x, mu = np.nan_to_num(vals_x[k]), np.nan_to_num(vals_m[k])
        xb = np.stack([x[:, kb == b].sum(1) for b in range(nb)], 1)
        mb = np.stack([mu[:, kb == b].sum(1) for b in range(nb)], 1)
        np.add.at(XO[:, :, :, j], (ei[isO], strata[isO]), xb[isO])
        np.add.at(MO[:, :, :, j], (ei[isO], strata[isO]), mb[isO])
        np.add.at(XP[:, :, j], ei[~isO], xb[~isO])
        np.add.at(MP[:, :, j], ei[~isO], mb[~isO])
    return XO, MO, XP, MP


def seg_sum(a, names, axis=-2):
    idx = [SEGN.index(s) for s in names]
    return np.take(a, idx, axis=axis).sum(axis)


def wmedian(vals, W):
    """Weighted medians of vals (E,) under each weight row of W (B, E)."""
    o = np.argsort(vals)
    v, cw = vals[o], np.cumsum(W[:, o], axis=1)
    j = (cw >= cw[:, -1:] / 2).argmax(1)
    return v[j]


# ----------------------------------------------------------------------------------------------- item 3
HURRICANES = {"Fiona": ("2022-09-18", "PR"), "Ian": ("2022-09-28", "FL,SC,NC,VA"), "Nicole": ("2022-11-10", "FL,GA"),
              "Idalia": ("2023-08-30", "FL,GA,SC,NC"), "Beryl": ("2024-07-08", "TX,LA"),
              "Debby": ("2024-08-05", "FL,GA,SC,NC"), "Ernesto": ("2024-08-14", "PR"), "Francine": ("2024-09-11", "LA,MS"),
              "Helene": ("2024-09-26", "FL,GA,SC,NC,TN,VA"), "Milton": ("2024-10-09", "FL")}
OTHER_TC = {"Alex": ("2022-06-04", "FL"), "Colin": ("2022-07-02", "SC,NC"), "Kay": ("2022-09-09", "CA"),
            "Hilary": ("2023-08-20", "CA,NV"), "Harold": ("2023-08-22", "TX"), "Lee": ("2023-09-16", "ME,MA,NH"),
            "Ophelia": ("2023-09-23", "NC,VA,MD"), "Alberto": ("2024-06-19", "TX"), "PTC8": ("2024-09-16", "NC,SC")}
TOP_LEVERAGE_EVENT = 1154


def storm_events(ev, table, pre=2, post=4):
    out = {}
    for nm, (d, st) in table.items():
        d = pd.Timestamp(d)
        m = ev[(ev.start >= d - pd.Timedelta(days=pre)) & (ev.start < d + pd.Timedelta(days=post + 1))]
        hit = [bool(set(s.split(",")) & set(st.split(","))) for s in m.states]
        out[nm] = m.event_id[np.array(hit, bool)].astype(int).tolist() if len(m) else []
    return out


def select3(w, use_dq=True, radius=RADIUS, alt=False, drop_overlap=False):
    O = w[w.role == "O"]
    if use_dq:
        O = O[O.dq_pass]
    if drop_overlap:
        O = O.sort_values(["fips", "t0"])
        keep, last = [], {}
        for r in O.itertuples():
            keep.append(not (r.fips in last and r.t0 - last[r.fips] <= 96))
            if keep[-1]:
                last[r.fips] = r.t0
        O = O[np.array(keep)]
    pk = "placebo_ok_alt" if alt else "placebo_ok"
    P = w[w[pk] & (w.dist_km <= radius)]
    if use_dq:
        P = P[P.dq_pass]
    P = P[P.event_id.isin(O.event_id)]
    if alt:
        P = P.assign(t0=P.t0_alt)
    return pd.concat([O, P], ignore_index=True)


def window_values(ws, y, mu, scale="mu", pop=None, mult=None):
    """Excess and scale matrices (n_windows x len(KS)) per instrument on common rows (all predictions finite).
    mult: optional per-county multiplier of the expected count (e.g. mean unit-hours per rescue)."""
    ci_, t0 = ws.ci.values, ws.t0.values
    Y = wmat(y, ci_, t0)
    M = {k: wmat(mu["mu" + k], ci_, t0) for k in mu_keys(mu)}
    if mult is not None:
        f = ws.fips.map(mult).values.astype(float)[:, None]
        M = {k: v * f for k, v in M.items()}
    ok = np.isfinite(Y) & np.all([np.isfinite(v) for v in M.values()], 0)
    X = {k: np.where(ok, Y - M[k], np.nan) for k in M}
    if scale == "mu":
        S = {k: np.where(ok, M[k], np.nan) for k in M}
    else:
        p = ws.fips.map(pop).values.astype(float)[:, None] / 1e5
        S = {k: np.where(ok, p, np.nan) for k in M}
    return X, S, ok, Y


def mu_keys(mu):
    return [k[2:] for k in mu]


def subset_weights(keep, seed):
    W = np.zeros((NB, len(keep)))
    W[:, keep] = boot_weights(int(keep.sum()), seed)
    return W


def did_fit(ws, X, S, W, strata=None, nq=1, hourly_rho=False, mode="event_rho"):
    """Segment-level DiD for the windows ws. Returns dict of arrays (E events of the O windows, sorted)."""
    O = ws.role.values == "O"
    ev_ids = np.array(sorted(ws.event_id[O].unique()))
    st = np.zeros(len(ws), int) if strata is None else np.asarray(strata)
    XO, MO, XP, MP = event_arrays(ws, X, S, st, nq, ev_ids, bins="seg")
    if hourly_rho:
        XOh, MOh, XPh, MPh = event_arrays(ws, X, S, st, nq, ev_ids, bins="hour")
        kap = kappa_for(mode, XPh, MPh)
        fh, bh, eh, fb = did_engine(XOh, MOh, XPh, MPh, np.arange(len(KS)), W, kap)
        full = np.stack([fh[:, K2S == s].sum(1) for s in range(len(SEGS))], 1)
        boot = np.stack([bh[:, :, K2S == s].sum(2) for s in range(len(SEGS))], 2)
        evt = np.stack([eh[:, :, K2S == s].sum(2) for s in range(len(SEGS))], 2)
        fb = np.stack([fb[:, K2S == s].all(1) for s in range(len(SEGS))], 1)
    else:
        kap = kappa_for(mode, XP, MP)
        full, boot, evt, fb = did_engine(XO, MO, XP, MP, np.arange(len(SEGS)), W, kap)
    N, NN, has = exposure_sums(ws, ev_ids, st, nq)
    return {"ev_ids": ev_ids, "full": full, "boot": boot, "evt": evt, "fallback": fb, "N": N, "NN": NN,
            "has": has, "XO": XO, "MO": MO, "XP": XP, "MP": MP, "W": W, "kappa": kap, "mode": mode}


def pk(v, b):
    return {"est": float(v), "ci95": ci(b)}


def did_report(f, names, q=0):
    """Headline quantities for stratum q under each instrument (names = instrument order of the arrays)."""
    W = f["W"]
    out = {}
    iP, iPre = [SEGN.index(s) for s in POST], SEGN.index("pre")
    Nq, NNq, hq = f["N"][:, q], f["NN"][:, q], f["has"][:, q]
    WN, WNN, Wh = W @ Nq, W @ NNq, W @ hq
    for m, k in enumerate(names):
        tot, tb = f["full"][q, iP, m].sum(), f["boot"][:, q, iP, m].sum(1)
        exp_ = f["MO"][:, q, iP, m].sum()
        o = {"total_excess": pk(tot, tb),
             "mean_per_event": pk(tot / hq.sum(), tb / Wh),
             "per_100k_customers_out": pk(1e5 * tot / Nq.sum(), 1e5 * tb / WN),
             "per_100k_newly_out": pk(1e5 * tot / NNq.sum(), 1e5 * tb / WNN),
             "pre_period_-24_-7": pk(f["full"][q, iPre, m], f["boot"][:, q, iPre, m]),
             "segments": {s: pk(f["full"][q, SEGN.index(s), m], f["boot"][:, q, SEGN.index(s), m]) for s in POST},
             "level_shift_adjusted_per_100k_customers_out": pk(
                 1e5 * (tot - f["full"][q, iPre, m] * 79 / 18) / Nq.sum(),
                 1e5 * (tb - f["boot"][:, q, iPre, m] * 79 / 18) / WN),
             "expected_count_outage_windows_-6_72": float(exp_),
             "excess_over_expected": float(tot / exp_) if exp_ else None,
             "lead_share_of_total": float(f["full"][q, SEGN.index("lead"), m] / tot) if tot else None}
        out[k] = o
    out["n_events"] = int(hq.sum())
    out["customers_out_peak_sum"] = float(Nq.sum())
    out["newly_out_sum"] = float(NNq.sum())
    return out


def profile_fit(ws, X, S, W, mode="event_rho"):
    O = ws.role.values == "O"
    ev_ids = np.array(sorted(ws.event_id[O].unique()))
    st = np.zeros(len(ws), int)
    XOh, MOh, _, _ = event_arrays(ws, X, S, st, 1, ev_ids, bins="hour")
    _, _, XP, MP = event_arrays(ws, X, S, st, 1, ev_ids, bins="seg")
    full, boot, _, _ = did_engine(XOh, MOh, XP, MP, K2S, W, kappa_for(mode, XP, MP))
    return full[0], boot[:, 0], XOh[:, 0], MOh[:, 0]


def pretrend(full, boot, m):
    pre = (KS >= -24) & (KS <= -7)
    d, B = full[pre, m], boot[:, pre, m]
    C = np.cov(B, rowvar=False)
    from scipy.stats import chi2
    try:
        stat = float(d @ np.linalg.solve(C, d))
    except np.linalg.LinAlgError:
        stat = float(d @ np.linalg.pinv(C) @ d)
    k = KS[pre].astype(float)
    kc = k - k.mean()
    slope, sb = float(kc @ d / (kc @ kc)), (B @ kc) / (kc @ kc)
    s, sbs = float(d.sum()), B.sum(1)
    c = ci(sbs)
    return {"sum_-24_-7": {"est": s, "ci95": c}, "mean_per_hour": s / pre.sum(),
            "joint_wald_chi2_18": stat, "joint_wald_p": float(1 - chi2.cdf(stat, pre.sum())),
            "slope_per_hour": {"est": slope, "ci95": ci(sb)},
            "pass": bool(c[0] <= 0 <= c[1] and (1 - chi2.cdf(stat, pre.sum())) >= 0.05)}


def rate_under(f, Wx, m, q=0):
    iP = [SEGN.index(s) for s in POST]
    fx = did_engine(f["XO"], f["MO"], f["XP"], f["MP"], np.arange(len(SEGS)), Wx, f["kappa"])[1]
    tb = fx[:, q, iP, m].sum(1)
    return 1e5 * tb / (Wx @ f["N"][:, q]), tb / (Wx @ f["has"][:, q]), tb


def leverage_block(f, names, meta, seed):
    """Leverage-robust variants of the pooled per-100k rate (stratum 0)."""
    ev = f["ev_ids"]
    E = len(ev)
    iP = [SEGN.index(s) for s in POST]
    Wl = 1.0 - np.eye(E)
    res = {}
    Nsh = f["N"][:, 0] / f["N"][:, 0].sum()
    topN = int(ev[np.argmax(Nsh)])
    for m, k in enumerate(names):
        r_l, pe_l, _ = rate_under(f, Wl, m)
        full_rate = 1e5 * f["full"][0, iP, m].sum() / f["N"][:, 0].sum()
        infl = full_rate - r_l
        o = {"loeo_per_100k": {"min": float(r_l.min()), "max": float(r_l.max()),
                               "min_dropped_event": int(ev[np.argmin(r_l)]), "max_dropped_event": int(ev[np.argmax(r_l)])},
             "loeo_mean_per_event": {"min": float(pe_l.min()), "max": float(pe_l.max())},
             "most_influential_events": [{"event_id": int(ev[i]), "rate_without": float(r_l[i]),
                                          "customers_out_share": float(Nsh[i]), **meta.get(int(ev[i]), {})}
                                         for i in np.argsort(-np.abs(infl))[:5]]}
        drops = [("without_top_customers_out_event", topN)]
        if TOP_LEVERAGE_EVENT in ev and meta:
            drops.insert(0, ("without_top_leverage_event_1154", TOP_LEVERAGE_EVENT))
        for tag, drop in drops:
            keep = ev != drop
            Wd = np.ones((1, E)) * keep
            r0, pe0, _ = rate_under(f, Wd, m)
            rb, peb, _ = rate_under(f, subset_weights(keep, seed + 11), m)
            o[tag] = {"event_id": int(drop), "per_100k_customers_out": pk(r0[0], rb), "mean_per_event": pk(pe0[0], peb),
                      "customers_out_share_of_dropped": float(Nsh[~keep].sum()) if (~keep).any() else 0.0}
        tau_e = f["evt"][:, 0, iP, m].sum(1)
        rate_e = np.where(f["N"][:, 0] > 0, 1e5 * tau_e / np.where(f["N"][:, 0] > 0, f["N"][:, 0], 1), np.nan)
        okr = np.isfinite(rate_e)
        Wb = f["W"][:, okr]
        o["median_event_rate_per_100k"] = pk(np.median(rate_e[okr]), wmedian(rate_e[okr], Wb))
        big = okr & (f["N"][:, 0] >= 1e4)
        o["median_event_rate_per_100k_N_ge_10k"] = {**pk(np.median(rate_e[big]), wmedian(rate_e[big], f["W"][:, big])),
                                                   "n_events": int(big.sum())}
        o["event_rate_quantiles_N_ge_10k"] = {str(p): float(np.percentile(rate_e[big], p)) for p in (10, 25, 50, 75, 90)}
        res[k] = o
    return res


def event_meta(ids):
    ep, ev = load_events()
    e = ev.set_index("event_id")
    return {int(i): {"start_utc": str(e.start.get(i)), "states": e.states.get(i), "max_peak": float(e.max_peak.get(i))}
            for i in ids}


def strata_block(ws, X, S, W, names, mode):
    O = ws.role.values == "O"
    out = {}
    iP = [SEGN.index(s) for s in POST]
    for tag, col, labels in (("onset_band", "band", BANDS), ("share20_tertile", "tier", TIERS[:3]),
                             ("share20_top_decile", "d10", ["rest", "D10_dense"])):
        st = ws[col].astype(int).values
        fq = did_fit(ws, X, S, W, strata=st, nq=len(labels), mode=mode)
        out[tag] = {lab: did_report(fq, names, q) for q, lab in enumerate(labels)}
        for q, lab in enumerate(labels):
            out[tag][lab]["n_outage_windows"] = int(((st == q) & O).sum())
        pairs = {"onset_band": (3, 0, "diff_18_24_minus_00_06"), "share20_tertile": (2, 0, "diff_T3_minus_T1"),
                 "share20_top_decile": (1, 0, "diff_D10_minus_rest")}[tag]
        for nm, v in diff_rate(fq, names, pairs[0], pairs[1]).items():
            out[tag][f"{pairs[2]}_{nm}"] = v
    return out


def item3_block(ws, X, S, W, names, meta, mode, full_detail=True):
    f = did_fit(ws, X, S, W, mode=mode)
    blk = {"estimator": mode, "kappa": {SEGN[s]: {nm: float(f["kappa"][s, m]) for m, nm in enumerate(names)}
                                        for s in range(len(SEGN))},
           "pooled": did_report(f, names)}
    full, boot, XOh, MOh = profile_fit(ws, X, S, W, mode)
    blk["pretrend"] = {nm: pretrend(full, boot, m) for m, nm in enumerate(names)}
    if not full_detail:
        return blk, f, (full, boot, XOh)
    blk["profile"] = {int(k): {nm: {"delta": float(full[i, m]), "ci95": ci(boot[:, i, m])} for m, nm in enumerate(names)}
                      for i, k in enumerate(KS)}
    blk["leverage_robust"] = leverage_block(f, names, meta, SEED + 301)
    g = blk["pooled"]
    blk["instrument_invariance_per_100k_pct_vs_G"] = {
        nm: 100 * (g[nm]["per_100k_customers_out"]["est"] / g[PRIM]["per_100k_customers_out"]["est"] - 1) for nm in names}
    blk["strata"] = strata_block(ws, X, S, W, names, mode)
    return blk, f, (full, boot, XOh)


def item3():
    t0_ = time.time()
    fips = panel_fips()
    y = outcome353(fips)
    mu = preds()
    w = pd.read_parquet(os.path.join(XS, "windows3.parquet"))
    cty = counties().set_index("fips")
    ep, ev = load_events()
    ws = select3(w)
    X, S, ok, Y = window_values(ws, y, mu)
    E = ws[ws.role == "O"].event_id.nunique()
    W = boot_weights(E, SEED + 300)
    names = list(X)
    f0 = did_fit(ws, X, S, W)
    meta = event_meta(f0["ev_ids"])
    storms = storm_events(ev[ev.pilot], HURRICANES)
    res = {"step": "item3_event_study_did", "instruments": names, "spec": "notes-items3-8.json spec.item3_event_study_did",
           "estimators": {"event_rho": "prespecified: event-specific placebo relative excess per segment (pooled where "
                                       "the event's placebo expected count is 0)",
                          "eb_rho": "deviation (post hoc, see notes): event rho shrunk toward the pooled rho, "
                                    "rho_es = (XP_es + kappa_s rho_s) / (MP_es + kappa_s), method-of-moments kappa",
                          "pooled_rho": "one hazard-only relative excess per segment pooled over all events' placebo "
                                        "counties (not event-matched)"},
           "n_outage_windows": int((ws.role == "O").sum()), "n_placebo_windows": int((ws.role == "P").sum()),
           "n_events": int(E), "n_rows_outage_common": int(ok[ws.role.values == "O"].sum()),
           "n_rows_placebo_common": int(ok[ws.role.values == "P"].sum()),
           "rows_dropped_not_common_or_out_of_range": int((~ok).sum()),
           "events_without_placebo_windows": int(E - ws[ws.role == "P"].event_id.nunique()),
           "events_using_pooled_rho_in_0_23h": {nm: int(f0["fallback"][:, SEGN.index("h0_23"), m].sum())
                                                for m, nm in enumerate(names)},
           "fallback_note": "under event_rho the pooled rho is used when an event's placebo expected count in a segment "
                            "is 0: no placebo window, no common rows, or (T only) unfloored T predictions of 0",
           "placebo_relative_excess_pooled_by_segment": {
               s: {nm: float(f0["XP"][:, j, m].sum() / f0["MP"][:, j, m].sum()) for m, nm in enumerate(names)}
               for j, s in enumerate(SEGN)},
           "eb_kappa_detail": eb_kappa(f0["XP"], f0["MP"])[1],
           "hurricane_events": storms}
    fits = {}
    for mode in ESTIMATORS:
        blk, f, prof = item3_block(ws, X, S, W, names, meta, mode)
        res[mode] = blk
        fits[mode] = f
        if mode == "event_rho":
            res["profile_observed_minus_expected_no_placebo_adjustment"] = {
                int(k): {nm: float(prof[2][:, i, m].sum()) for m, nm in enumerate(names)} for i, k in enumerate(KS)}
        save(res, "item3_did.json")
    iP = [SEGN.index(s) for s in POST]
    wo = ws[ws.role == "O"]
    npl = ws[ws.role == "P"].groupby("event_id").size()
    hurr = {e for v in storms.values() for e in v}
    rows_ = []
    for i, e in enumerate(f0["ev_ids"]):
        r = {"event_id": int(e), **meta[int(e)], "n_outage_counties": int((wo.event_id == e).sum()),
             "n_placebo_counties": int(npl.get(e, 0)), "customers_out_peak_sum": float(f0["N"][i, 0]),
             "newly_out_sum": float(f0["NN"][i, 0]), "hurricane": bool(int(e) in hurr),
             "placebo_expected_G_-6_72": float(f0["MP"][i, iP, names.index(PRIM)].sum()),
             "placebo_fallback_G": bool(f0["fallback"][i, SEGN.index("h0_23"), names.index(PRIM)])}
        for m, nm in enumerate(names):
            r[f"expected_{nm}"] = float(f0["MO"][i, 0, iP, m].sum())
            r[f"observed_minus_expected_{nm}"] = float(f0["XO"][i, 0, iP, m].sum())
            for mode in ("event_rho", "eb_rho"):
                te = float(fits[mode]["evt"][i, 0, iP, m].sum())
                r[f"tau_{mode}_{nm}"] = te
                r[f"rate_per_100k_{mode}_{nm}"] = 1e5 * te / f0["N"][i, 0] if f0["N"][i, 0] > 0 else None
            r[f"pre_event_rho_{nm}"] = float(fits["event_rho"]["evt"][i, 0, SEGN.index("pre"), m])
        rows_.append(r)
    res["per_event"] = rows_
    save(res, "item3_did.json")
    np.savez_compressed(os.path.join(XS, "item3_arrays.npz"), ev_ids=f0["ev_ids"], XO=f0["XO"], MO=f0["MO"],
                        XP=f0["XP"], MP=f0["MP"], N=f0["N"], NN=f0["NN"], has=f0["has"], names=np.array(names))
    sens = {}
    pop = cty["pop"]
    for tag, kw, extra in (("no_dq_rule", {"use_dq": False}, {}), ("placebo_radius_150km", {"radius": 150.0}, {}),
                           ("pseudo_onset_event_start", {"alt": True}, {}),
                           ("drop_overlapping_outage_windows", {"drop_overlap": True}, {}),
                           ("hourly_rho", {}, {"hourly_rho": True}), ("residents_scaling", {}, {"scale": "pop"}),
                           ("drop_events_without_placebo", {}, {"drop_nop": True})):
        wv = select3(w, **kw)
        if extra.get("drop_nop"):
            wv = wv[wv.event_id.isin(wv[wv.role == "P"].event_id)]
        Xv, Sv, _, _ = window_values(wv, y, mu, scale=extra.get("scale", "mu"), pop=pop)
        Ev = wv[wv.role == "O"].event_id.nunique()
        Wv = boot_weights(Ev, SEED + 302)
        sens[tag] = {"n_events": int(Ev), "n_outage_windows": int((wv.role == "O").sum()),
                     "n_placebo_windows": int((wv.role == "P").sum())}
        for mode in ("event_rho", "eb_rho"):
            fv = did_fit(wv, Xv, Sv, Wv, hourly_rho=extra.get("hourly_rho", False), mode=mode)
            rep = did_report(fv, names)
            sens[tag][mode] = {nm: {kk: rep[nm][kk] for kk in ("total_excess", "mean_per_event", "per_100k_customers_out",
                                                               "pre_period_-24_-7")} for nm in names}
        res["sensitivities"] = sens
        save(res, "item3_did.json")
    res["secs"] = round(time.time() - t0_, 1)
    save(res, "item3_did.json")


# ----------------------------------------------------------------------------------------------- shared array-level fit
def fit_arrays(ev_ids, XO, MO, XP, MP, N, NN, has, W, mode="event_rho"):
    kap = kappa_for(mode, XP, MP)
    full, boot, evt, fb = did_engine(XO, MO, XP, MP, np.arange(len(SEGS)), W, kap)
    return {"ev_ids": ev_ids, "full": full, "boot": boot, "evt": evt, "fallback": fb, "N": N, "NN": NN,
            "has": has, "XO": XO, "MO": MO, "XP": XP, "MP": MP, "W": W, "kappa": kap, "mode": mode}


def chunked_arrays(w, value_fn, strata, nq, ev_ids, chunk=40000):
    """Event arrays accumulated over window chunks; value_fn(wc) -> (X, S, ok) dicts per instrument."""
    acc, nrows = None, {"O": 0, "P": 0}
    for i in range(0, len(w), chunk):
        wc = w.iloc[i:i + chunk]
        X, S, ok = value_fn(wc)
        a = event_arrays(wc, X, S, strata[i:i + chunk], nq, ev_ids)
        acc = [np.array(x) for x in a] if acc is None else [p + x for p, x in zip(acc, a)]
        isO = wc.role.values == "O"
        nrows["O"] += int(ok[isO].sum())
        nrows["P"] += int(ok[~isO].sum())
    return acc, nrows


def exposure_sums(w, ev_ids, strata, nq):
    eix = {e: i for i, e in enumerate(ev_ids)}
    wo = w[w.role == "O"]
    ei, sq = wo.event_id.map(eix).values, np.asarray(strata)[(w.role == "O").values]
    N, NN, has = np.zeros((len(ev_ids), nq)), np.zeros((len(ev_ids), nq)), np.zeros((len(ev_ids), nq))
    np.add.at(N, (ei, sq), np.nan_to_num(wo.peak_out.values))
    np.add.at(NN, (ei, sq), np.nan_to_num(wo.newly_out.values))
    np.add.at(has, (ei, sq), 1.0)
    return N, NN, (has > 0).astype(float)


def collapse(a, groups, axis=1):
    """Sum the fine-stratum axis into the listed groups of fine cells."""
    return np.stack([np.take(a, g, axis=axis).sum(axis) for g in groups], axis)


def first_day(f, names, q=0):
    """Total over k = -6..23 (lead + first day) for stratum q."""
    W = f["W"]
    iF = [SEGN.index("lead"), SEGN.index("h0_23")]
    Nq, hq = f["N"][:, q], f["has"][:, q]
    return {nm: {"total_excess": pk(f["full"][q, iF, m].sum(), f["boot"][:, q, iF, m].sum(1)),
                 "per_100k_customers_out": pk(1e5 * f["full"][q, iF, m].sum() / Nq.sum(),
                                              1e5 * f["boot"][:, q, iF, m].sum(1) / (W @ Nq)),
                 "mean_per_event": pk(f["full"][q, iF, m].sum() / hq.sum(), f["boot"][:, q, iF, m].sum(1) / (W @ hq))}
            for m, nm in enumerate(names)}


def diff_rate(f, names, qa, qb):
    W = f["W"]
    iP = [SEGN.index(s) for s in POST]
    out = {}
    for m, nm in enumerate(names):
        b = 1e5 * f["boot"][:, :, iP, m].sum(2) / (W @ f["N"])
        e = 1e5 * f["full"][:, iP, m].sum(1) / f["N"].sum(0)
        out[nm] = pk(e[qa] - e[qb], b[:, qa] - b[:, qb])
    return out


# ----------------------------------------------------------------------------------------------- item 4
def relaxed_episodes(h, cust, abs_thr=2000.0, frac_thr=0.01, min_h=2):
    """events.episodes with the relaxed thresholds: >= max(2,000; 1% of customers) for >= 2 consecutive hours."""
    h = h.copy()
    h["cust"] = h.fips.map(cust)
    h = h[h.cust > 0]
    thr = np.maximum(abs_thr, frac_thr * h.cust)
    on = h[h.out >= thr].sort_values(["fips", "hour"])
    new = (on.fips != on.fips.shift()) | (on.hour.diff() != pd.Timedelta(hours=1))
    on = on.assign(seg=new.cumsum())
    ep = on.groupby("seg").agg(fips=("fips", "first"), onset=("hour", "min"), end=("hour", "max"),
                               hours=("hour", "count"), peak=("out", "max"), cust=("cust", "first")).reset_index(drop=True)
    ep = ep[ep.hours >= min_h].reset_index(drop=True)
    ep["peakfrac"] = ep.peak / ep.cust
    return ep


def item4():
    t0_ = time.time()
    import events as evmod
    fips = panel_fips()
    cix = {int(f): i for i, f in enumerate(fips)}
    cty0 = counties()
    cty = cty0.set_index("fips")
    elig, _ = est.eligibility()
    elig_f = {}
    for (f, yy), (ok, _) in elig.items():
        if ok:
            elig_f.setdefault(yy, set()).add(int(f))
    dq = dq_table(fips)
    cut = json.load(open(os.path.join(OUT, "windows3.json")))["share20_cutpoints"]
    h, _ = load_hourly([2022, 2023, 2024])
    ep = relaxed_episodes(h, mcc())
    del h
    ep = ep[(ep.onset >= pd.Timestamp("2022-01-02")) & (ep.onset < pd.Timestamp("2024-12-29"))].reset_index(drop=True)
    ep, ev = evmod.link(ep, cty0)
    ev["year"] = ev.start.dt.year
    ev["pilot_size"] = ev.max_peak >= 20000
    res = {"step": "item4_dense_metro", "share20_cutpoints": cut, "n_relaxed_episodes_all_counties": int(len(ep)),
           "n_relaxed_events": int(len(ev)), "n_relaxed_events_pilot_size": int(ev.pilot_size.sum())}
    tz = cty.tzid
    byev = {k: g.groupby("fips").onset.min() for k, g in ep.groupby("event_id")}
    orecs = []
    for e in ev.itertuples():
        for f, on in byev[e.event_id].items():
            f = int(f)
            if f in cix and elig.get((f, e.year), (False, False))[0] and dq.dq_pass.get(f, False):
                orecs.append({"event_id": int(e.event_id), "year": int(e.year), "fips": f, "role": "O",
                              "t0": local_index(on, tz[f]), "hod": est.to_local(on, tz[f]).hour, "dist_km": np.nan})
    O = pd.DataFrame(orecs).sort_values(["fips", "t0"])
    keep, last = [], {}
    for r in O.itertuples():
        keep.append(not (r.fips in last and r.t0 - last[r.fips] <= 96))
        if keep[-1]:
            last[r.fips] = r.t0
    res["outage_windows_before_overlap_rule"] = int(len(O))
    O = O[np.array(keep)]
    res["outage_windows_dropped_96h_rule"] = int((~np.array(keep)).sum())
    evk = set(O.event_id)
    evm = ev.set_index("event_id")
    precs = []
    for eid in sorted(evk):
        e = evm.loc[eid]
        er = type("E", (), {"lat": e.lat, "lon": e.lon, "year": int(e.year)})
        for f, dd, nf, non in placebo_candidates(er, byev[eid], elig_f, cix, cty):
            if dq.dq_pass.get(f, False):
                precs.append({"event_id": int(eid), "year": int(e.year), "fips": int(f), "role": "P",
                              "t0": local_index(non, tz[f]), "hod": est.to_local(non, tz[f]).hour, "dist_km": dd})
    w = pd.concat([O, pd.DataFrame(precs)], ignore_index=True)
    w["ci"] = w.fips.map(cix).astype(int)
    w["share20"] = w.fips.map(cty.share20).astype(float)
    t, d10 = tier_of(w.share20.values, cut)
    w["tier"], w["d10"] = t, d10
    w["small"] = ~w.event_id.map(evm.pilot_size).astype(bool).values
    ex = exposure(("out", "frac"))
    parts = []
    for i in range(0, len(w), 50000):
        parts.append(window_exposure(w.iloc[i:i + 50000].copy(), ex, cols=(("", "t0"),)))
    w = pd.concat(parts)
    del ex
    w = w[(w.role == "O") | (w.peakfrac < 0.01)].reset_index(drop=True)
    w.to_parquet(os.path.join(XS, "windows4.parquet"), index=False)
    Ow = w[w.role == "O"]
    res["windows"] = {"outage": int(len(Ow)), "placebo": int((w.role == "P").sum()),
                      "outage_by_tier": {TIERS[i]: int((Ow.tier == i).sum()) for i in range(3)},
                      "outage_dense_decile": int(Ow.d10.sum()),
                      "outage_dense_decile_small_events": int((Ow.d10 & Ow.small).sum()),
                      "events_with_outage_window": int(Ow.event_id.nunique()),
                      "events_with_placebo": int(w[w.role == "P"].event_id.nunique()),
                      "dense_decile_counties": sorted(int(f) for f in Ow[Ow.d10].fips.unique())}
    save(res, "item4_dense_metro.json")
    # fine O strata: tier (0-2) + 3 d10 + 6 small
    fine = (w.tier.values + 3 * w.d10.values + 6 * w.small.values).astype(int)
    ev_ids = np.array(sorted(Ow.event_id.unique()))
    y = outcome353(fips)
    mu = preds()

    def vf(wc):
        X, S, ok, _ = window_values(wc, y, mu)
        return X, S, ok
    (XO, MO, XP, MP), nrows = chunked_arrays(w, vf, fine, 12, ev_ids)
    N, NN, has = exposure_sums(w, ev_ids, fine, 12)
    del y, mu
    names = INSTR
    cells = np.arange(12)
    tier_c, d10_c, small_c = cells % 3, (cells // 3) % 2, cells // 6
    groups = {"T1_low": cells[tier_c == 0], "T2_mid": cells[tier_c == 1], "T3_high": cells[tier_c == 2],
              "D10_dense": cells[d10_c == 1], "rest_not_D10": cells[d10_c == 0],
              "D10_dense_small_events": cells[(d10_c == 1) & (small_c == 1)],
              "D10_dense_pilot_size_events": cells[(d10_c == 1) & (small_c == 0)],
              "all": cells}
    gl = list(groups)
    G_ = [groups[g] for g in gl]
    Hs = collapse(has, G_)
    W4 = boot_weights(len(ev_ids), SEED + 400)
    res["n_rows_common"] = nrows
    res["eb_kappa_detail"] = eb_kappa(XP, MP)[1]
    for mode in ESTIMATORS:
        f = fit_arrays(ev_ids, collapse(XO, G_), collapse(MO, G_), XP, MP, collapse(N, G_), collapse(NN, G_),
                       (Hs > 0).astype(float), W4, mode=mode)
        blk = {"events_using_pooled_rho_in_0_23h_G": int(f["fallback"][:, SEGN.index("h0_23"), 1].sum()), "strata": {}}
        for q, g in enumerate(gl):
            rep = did_report(f, names, q)
            rep["first_day_-6_23"] = first_day(f, names, q)
            rep["n_outage_windows"] = int(np.isin(fine[(w.role == "O").values], groups[g]).sum())
            blk["strata"][g] = rep
        blk["diff_T3_minus_T1_per_100k"] = diff_rate(f, names, gl.index("T3_high"), gl.index("T1_low"))
        blk["diff_D10_minus_rest_per_100k"] = diff_rate(f, names, gl.index("D10_dense"), gl.index("rest_not_D10"))
        blk["leverage_D10_dense"] = leverage_block({**f, "N": f["N"][:, [gl.index("D10_dense")]],
                                                    "has": f["has"][:, [gl.index("D10_dense")]],
                                                    "full": f["full"][[gl.index("D10_dense")]],
                                                    "evt": f["evt"][:, [gl.index("D10_dense")]],
                                                    "XO": f["XO"][:, [gl.index("D10_dense")]],
                                                    "MO": f["MO"][:, [gl.index("D10_dense")]]},
                                                   names, {}, SEED + 401)
        res[mode] = blk
        save(res, "item4_dense_metro.json")
    # per-county dense-decile descriptive table (G)
    iP = [SEGN.index(s) for s in POST]
    eix = {e: i for i, e in enumerate(ev_ids)}
    d = w[(w.role == "O") & w.d10]
    kap = eb_kappa(XP, MP)[0][:, 1]
    pool = XP[:, :, 1].sum(0) / MP[:, :, 1].sum(0)
    rho_ev = np.where(MP[:, :, 1] > 0, XP[:, :, 1] / np.where(MP[:, :, 1] > 0, MP[:, :, 1], 1), pool)
    rho_eb = (XP[:, :, 1] + np.where(np.isinf(kap), 0, kap) * pool) / (MP[:, :, 1] + np.where(np.isinf(kap), 0, kap))
    rho_eb = np.where(np.isinf(kap)[None], pool, rho_eb)
    y = outcome353(fips)
    mu = preds(("muG",))
    X, S, ok, Y = window_values(d, y, mu)
    del y, mu
    rows_ = []
    for j, r in enumerate(d.itertuples()):
        xs = np.array([np.nansum(X["G"][j, K2S == s]) for s in range(len(SEGS))])
        ms = np.array([np.nansum(S["G"][j, K2S == s]) for s in range(len(SEGS))])
        rows_.append({"fips": int(r.fips), "event_id": int(r.event_id), "tau_G": float((xs - ms * rho_ev[eix[r.event_id]])[iP].sum()),
                      "tau_G_eb": float((xs - ms * rho_eb[eix[r.event_id]])[iP].sum()),
                      "observed_-6_72": float(np.nansum(Y[j, KS >= -6])), "expected_G_-6_72": float(ms[iP].sum()),
                      "peak_out": float(r.peak_out), "small_event": bool(r.small)})
    dd = pd.DataFrame(rows_)
    byc = dd.groupby("fips").agg(windows=("event_id", "size"), tau_G=("tau_G", "sum"), tau_G_eb=("tau_G_eb", "sum"),
                                 observed=("observed_-6_72", "sum"),
                                 expected=("expected_G_-6_72", "sum"), peak_out=("peak_out", "sum"))
    byc["county"] = [f"{cty.name.get(f)}, {cty.state_abbr.get(f)}" for f in byc.index]
    byc["share20"] = cty.share20.reindex(byc.index).values
    res["dense_decile_by_county_G"] = byc.reset_index().sort_values("tau_G", ascending=False).to_dict("records")
    res["secs"] = round(time.time() - t0_, 1)
    save(res, "item4_dense_metro.json")


# ----------------------------------------------------------------------------------------------- item 5
def load_353_times(fips):
    """The block's 353 rows (pilot AID filter, county, local hour) joined to the item-5 time/apparatus pull."""
    r = pd.concat([pd.read_parquet(p, filters=[("layer", "in", list(YEARS))]) for p in ROWS353],
                  ignore_index=True).dropna(subset=["fips", "hour"])
    r = r[(r.hour >= T2022) & (r.hour < T_END)].copy()
    parts = []
    for yy in YEARS:
        import gzip
        with gzip.open(T353.format(yy), "rt") as fh:
            d = pd.DataFrame([json.loads(line) for line in fh])
        d["layer"] = yy
        parts.append(d)
    t = pd.concat(parts, ignore_index=True)
    m = r.merge(t, on=["layer", "OBJECTID"], how="left", validate="one_to_one")
    m["fips"] = m.fips.astype(int)
    m = m[m.fips.isin(set(fips.tolist()))].copy()
    for c in ("ALARM", "ARRIVAL", "LU_CLEAR"):
        m[c + "_ts"] = pd.to_datetime(pd.to_numeric(m[c], errors="coerce"), unit="ms")
    return m


def item5():
    t0_ = time.time()
    fips = panel_fips()
    cix = {int(f): i for i, f in enumerate(fips)}
    cty = counties().set_index("fips")
    w = pd.read_parquet(os.path.join(XS, "windows3.parquet"))
    cut = json.load(open(os.path.join(OUT, "windows3.json")))["share20_cutpoints"]
    m = load_353_times(fips)
    res = {"step": "item5_rescue_unit_hours", "n_353_rows_2022_2024_panel_counties": int(len(m))}
    fa = {c: float(m[c].notna().mean()) for c in ("ALARM", "ARRIVAL", "LU_CLEAR", "SUP_APP", "EMS_APP", "OTH_APP",
                                                  "SUP_PER", "EMS_PER", "OTH_PER")}
    res["field_availability_share_non_null"] = fa
    res["alarm_matches_pilot_alarm_share"] = float((m.ALARM_ts == m.alarm_local).mean())
    D = (m.LU_CLEAR_ts - m.ALARM_ts) / pd.Timedelta(hours=1)
    RT = (m.ARRIVAL_ts - m.ALARM_ts) / pd.Timedelta(minutes=1)
    valid = (D > 0) & (D <= 12)
    res["duration_checks"] = {"valid_share": float(valid.mean()), "le_0_share": float((D <= 0).mean()),
                              "gt_12h_share": float((D > 12).mean()), "missing_share": float(D.isna().mean()),
                              "valid_quantiles_min": {str(p): float(np.percentile(60 * D[valid], p)) for p in (10, 25, 50, 75, 90, 99)},
                              "units_note": "ALARM/ARRIVAL/LU_CLEAR are epoch milliseconds holding local wall-clock time; "
                                            "durations in hours"}
    med_c = D[valid].groupby(m.fips[valid]).median()
    Dimp = D.where(valid, m.fips.map(med_c)).fillna(float(D[valid].median()))
    A = m[["SUP_APP", "EMS_APP", "OTH_APP"]].apply(pd.to_numeric, errors="coerce").fillna(0).sum(1)
    res["apparatus_checks"] = {"zero_or_missing_share": float((A <= 0).mean()), "mean": float(A[A > 0].mean()),
                               "quantiles": {str(p): float(np.percentile(A[A > 0], p)) for p in (50, 90, 99)},
                               "gt_10_share": float((A > 10).mean())}
    A = A.clip(lower=1)
    m["U"], m["D"], m["RT"] = A * Dimp, Dimp, RT.where((RT >= 0) & (RT <= 60))
    ci_ = m.fips.map(cix).values
    tt = ((m.hour - T2022) / pd.Timedelta(hours=1)).astype(int).values
    U = np.zeros((len(fips), NH3))
    IH = np.zeros((len(fips), NH3))
    C = np.zeros((len(fips), NH3))
    np.add.at(U, (ci_, tt), m.U.values)
    np.add.at(IH, (ci_, tt), m.D.values)
    np.add.at(C, (ci_, tt), 1.0)
    y = outcome353(fips)
    res["count_consistency_with_panel_y"] = {"cells_mismatch": int((C != y).sum()), "total_rows": float(C.sum()),
                                             "panel_y_total": float(y.sum())}
    # baseline mean unit-hours per rescue: non-outage hours outside every item-3 outage window
    nonout = exposure(("nonout",))["nonout"][:, H0:H0 + NH3]
    inwin = np.zeros_like(nonout)
    for r in w[w.role == "O"].itertuples():
        inwin[r.ci, max(0, r.t0 - 24):max(0, min(NH3, r.t0 + 73))] = True
    base = nonout & ~inwin
    m["base"] = base[ci_, tt]
    b = m[m.base]
    tier_c = pd.Series(tier_of(cty.share20.reindex(fips).values, cut)[0], index=fips)
    g = b.groupby("fips")
    n_c, u_c, ih_c = g.size(), g.U.mean(), g.D.mean()
    tier_u = b.groupby(b.fips.map(tier_c)).U.mean()
    tier_ih = b.groupby(b.fips.map(tier_c)).D.mean()
    nn = n_c.reindex(fips).fillna(0)
    tu = pd.Series(tier_c.values, index=fips).map(tier_u)
    ti = pd.Series(tier_c.values, index=fips).map(tier_ih)
    ubar = (nn * u_c.reindex(fips).fillna(0) + 20 * tu) / (nn + 20)
    ibar = (nn * ih_c.reindex(fips).fillna(0) + 20 * ti) / (nn + 20)
    res["baseline"] = {"rescues": int(len(b)), "mean_unit_hours_per_rescue": float(b.U.mean()),
                       "mean_incident_hours_per_rescue": float(b.D.mean()),
                       "median_response_min": float(b.RT.median()),
                       "tier_mean_unit_hours": {TIERS[int(k)]: float(v) for k, v in tier_u.items()},
                       "shrinkage": "u_c = (n_c mean_c + 20 tier mean) / (n_c + 20)"}
    O = w[(w.role == "O") & w.dq_pass]
    inO = np.zeros_like(nonout)
    for r in O.itertuples():
        inO[r.ci, max(0, r.t0 - 6):max(0, min(NH3, r.t0 + 73))] = True
    wr = m[inO[ci_, tt]]
    res["outage_window_rescues_-6_72"] = {"rescues": int(len(wr)), "mean_unit_hours_per_rescue": float(wr.U.mean()),
                                          "mean_incident_hours_per_rescue": float(wr.D.mean()),
                                          "median_response_min": float(wr.RT.median()),
                                          "mean_apparatus": float((wr.U / wr.D).mean())}
    del nonout, inwin, base, inO
    mu = preds()
    ws = select3(w)
    W = boot_weights(ws[ws.role == "O"].event_id.nunique(), SEED + 500)
    out = {}
    for tag, arr, mult in (("rescue_unit_hours", U, ubar), ("incident_hours", IH, ibar)):
        X, S, ok, _ = window_values(ws, arr, mu, mult=mult)
        f = did_fit(ws, X, S, W)
        names = list(X)
        o = {"pooled": did_report(f, names)}
        for stag, col, labels in (("share20_tertile", "tier", TIERS[:3]), ("share20_top_decile", "d10", ["rest", "D10_dense"]),
                                  ("onset_band", "band", BANDS)):
            fq = did_fit(ws, X, S, W, strata=ws[col].astype(int).values, nq=len(labels))
            o[stag] = {lab: did_report(fq, names, q) for q, lab in enumerate(labels)}
        out[tag] = o
        res[tag] = o
        save(res, "item5_rescue_unit_hours.json")
    # staging rule, frozen on development data
    if STAGING_FREEZE:
        res["staging_rule"] = staging_rule(ws, y, mu, fips, cut)
    res["secs"] = round(time.time() - t0_, 1)
    save(res, "item5_rescue_unit_hours.json")


def staging_perf(O, pred, gi, n_ev, Wb, thr=1.0):
    """Staging-rule performance of predictions pred at the county onsets O (columns event_id, obs6, B6); gi maps each
    onset to its event 0..n_ev-1 and Wb holds event-bootstrap weights."""
    trig = pred >= thr
    o = {"n_county_onsets": int(len(O)), "n_triggered": int(trig.sum()),
         "n_events_with_trigger": int(O.event_id[trig].nunique())}
    for lab, msk in (("triggered", trig), ("not_triggered", ~trig)):
        ob = np.bincount(gi, weights=O.obs6.values * msk, minlength=n_ev)
        pr = np.bincount(gi, weights=pred * msk, minlength=n_ev)
        hit = np.bincount(gi, weights=(O.obs6.values >= 1) * msk, minlength=n_ev)
        n = np.bincount(gi, weights=msk.astype(float), minlength=n_ev)
        with np.errstate(divide="ignore", invalid="ignore"):
            o[lab] = {"n": int(msk.sum()), "observed_0_5h": float(ob.sum()), "predicted_0_5h": float(pr.sum()),
                      "O_over_E": pk(ob.sum() / pr.sum() if pr.sum() else np.nan, (Wb @ ob) / (Wb @ pr)),
                      "share_with_ge1_rescue": pk(hit.sum() / n.sum() if n.sum() else np.nan, (Wb @ hit) / (Wb @ n))}
    ht = np.bincount(gi, weights=(O.obs6.values >= 1) * trig, minlength=n_ev)
    nt = np.bincount(gi, weights=trig.astype(float), minlength=n_ev)
    hn = np.bincount(gi, weights=(O.obs6.values >= 1) * ~trig, minlength=n_ev)
    nn = np.bincount(gi, weights=(~trig).astype(float), minlength=n_ev)
    with np.errstate(divide="ignore", invalid="ignore"):
        o["share_difference_triggered_minus_not"] = pk(ht.sum() / max(nt.sum(), 1) - hn.sum() / max(nn.sum(), 1),
                                                       (Wb @ ht) / (Wb @ nt) - (Wb @ hn) / (Wb @ nn))
    ob_all = O.obs6.values
    o["sensitivity_share_of_observed_0_5h_rescues_in_triggered"] = float(ob_all[trig].sum() / ob_all.sum())
    o["triggered_by_baseline_alone"] = int((O.B6.values >= thr).sum())
    return o


def staging_rule(ws, y, mu, fips, cut):
    """Freeze E6 = B6_c + OUT0/1e5 x r_cell (trigger E6 >= 1) on development data; report development performance."""
    import hashlib
    w3 = pd.read_parquet(os.path.join(XS, "windows3.parquet"))
    nonout = exposure(("nonout",))["nonout"][:, H0:H0 + NH3]
    inwin = np.zeros_like(nonout)
    for r in w3[w3.role == "O"].itertuples():
        inwin[r.ci, max(0, r.t0 - 24):max(0, min(NH3, r.t0 + 73))] = True
    base = nonout & ~inwin
    del nonout, inwin
    HOW = ((pd.date_range(T2022, periods=NH3, freq="h").dayofweek * 24) + pd.date_range(T2022, periods=NH3, freq="h").hour).values
    yb = np.where(base, y, 0.0)
    nb_ = base.sum(1)
    cmean = yb.sum(1) / np.maximum(nb_, 1)
    prof_num = np.bincount(np.tile(HOW, len(fips))[base.ravel()], weights=y.ravel()[base.ravel()], minlength=168)
    prof_den = np.bincount(np.tile(HOW, len(fips))[base.ravel()], minlength=168)
    prof = (prof_num / prof_den) / (prof_num.sum() / prof_den.sum())
    del yb, base
    # development excess in k = 0..5 per window (G), event-specific 0-23 h placebo rho
    arr = np.load(os.path.join(XS, "item3_arrays.npz"))
    ev_ids, XP, MP = arr["ev_ids"], arr["XP"], arr["MP"]
    j = list(arr["names"]).index(PRIM)
    s0 = SEGN.index("h0_23")
    pool = XP[:, s0, j].sum() / MP[:, s0, j].sum()
    rho = dict(zip(ev_ids, np.where(MP[:, s0, j] > 0, XP[:, s0, j] / np.where(MP[:, s0, j] > 0, MP[:, s0, j], 1), pool)))
    O = ws[ws.role == "O"].reset_index(drop=True)
    X, S, ok, Y = window_values(O, y, {"muG": mu["muG"]})
    k6 = (KS >= 0) & (KS <= 5)
    x6, m6, y6 = np.nansum(X["G"][:, k6], 1), np.nansum(S["G"][:, k6], 1), np.nansum(Y[:, k6], 1)
    O["tau6"] = x6 - m6 * O.event_id.map(rho).values
    O["obs6"] = y6
    O["night"] = (O.band == 0).astype(int)
    O["cell"] = O.tier.astype(int).astype(str) + "_" + O.night.astype(str)
    O["how0"] = [(pd.Timestamp(t).dayofweek * 24 + pd.Timestamp(t).hour) for t in O.onset_local]
    ci_ = O.ci.values
    O["B6"] = cmean[ci_] * np.array([prof[[(h + q) % 168 for q in range(6)]].sum() for h in O.how0])
    O["out0"] = O.out0.fillna(0.0)

    def rates(d):
        tot, cells = {}, {}
        allr = 1e5 * d.tau6.sum() / d.out0.sum()
        for t in range(3):
            dt = d[d.tier == t]
            tr = 1e5 * dt.tau6.sum() / dt.out0.sum() if dt.event_id.nunique() >= 10 else allr
            tot[t] = tr
            for n in (0, 1):
                dc = dt[dt.night == n]
                cells[f"{t}_{n}"] = 1e5 * dc.tau6.sum() / dc.out0.sum() if dc.event_id.nunique() >= 10 else tr
        return cells, tot, allr
    cells, tiers_r, allr = rates(O)
    O["r"] = O.cell.map(cells)
    O["E6"] = O.B6 + O.out0 / 1e5 * O.r
    O["E6x"] = O.out0 / 1e5 * O.r
    loo = np.zeros(len(O))
    for e in O.event_id.unique():
        c_e, _, _ = rates(O[O.event_id != e])
        i = (O.event_id == e).values
        loo[i] = O.B6.values[i] + O.out0.values[i] / 1e5 * O.cell[i].map(c_e).values
    O["E6_loeo"] = loo
    O["E6x_loeo"] = loo - O.B6.values
    ev_u = np.array(sorted(O.event_id.unique()))
    gi = pd.Series(np.arange(len(ev_u)), index=ev_u)[O.event_id].values
    Wb = boot_weights(len(ev_u), SEED + 501)

    def perf(pred, thr=1.0):
        return staging_perf(O, pred, gi, len(ev_u), Wb, thr)
    frozen = {"rule": "At a county's recorded EAGLE-I outage onset (first hour at or above the pilot episode threshold, "
                      "local clock), predict E6 = B6_c + OUT0 / 100,000 x r_cell; stage an additional rescue-capable unit "
                      "if E6 >= 1. Secondary (excess-only) rule: OUT0 / 100,000 x r_cell >= 1.",
              "B6_c": "cmean_c x sum_{j=0..5} profile[(how0 + j) mod 168], how0 = local day-of-week x 24 + hour of onset",
              "OUT0": "EAGLE-I customers out in the onset hour (county local hourly mean)",
              "cells": "share20 tertile (cutpoints below) x night (onset band 00-06) / day; cells with < 10 development "
                       "events take the tier rate; tiers with < 10 events take the overall rate",
              "share20_cutpoints": {"q33": cut["q33"], "q67": cut["q67"]},
              "r_per_100k_out0": {k: float(v) for k, v in cells.items()},
              "r_tier": {TIERS[t]: float(v) for t, v in tiers_r.items()}, "r_overall": float(allr),
              "profile_how": [float(v) for v in prof],
              "cmean_by_county": {str(int(f)): float(v) for f, v in zip(fips, cmean)},
              "instrument_for_r": "G (development DiD, event-specific 0-23 h placebo rho)",
              "population_for_scoring_2025": "2025 pilot-definition events (a county >= 20,000 customers out); county "
                                             "onsets of episode counties reporting-adequate for 2025 (2024 aggregates, "
                                             "pilot rule) that pass the DQ rule; counties without a frozen cmean are "
                                             "reported and scored with the excess-only rule",
              "scoring_2025": {"observed": "NFIRS 2025 353 (AID received/none), county by point-in-polygon with ZIP "
                                           "fallback, local hours k = 0..5 after the recorded onset",
                               "metrics": ["O/E among triggered county onsets, event-bootstrap 95% CI",
                                           "share of triggered vs non-triggered onsets with >= 1 observed rescue, "
                                           "difference with event-bootstrap 95% CI",
                                           "share of observed k = 0..5 rescues that fall in triggered onsets"],
                               "success": "O/E 95% CI contains 1 AND the triggered-minus-non-triggered share difference "
                                          "has a 95% CI above 0",
                               "one_time": "scored once after the 2025 unseal; no retuning of cells, thresholds or "
                                           "tables"},
              "frozen_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    fp = os.path.join(OUT, "staging-rule-frozen.json")
    status = "written"
    if os.path.exists(fp):
        old = json.load(open(fp))
        same = {k: v for k, v in old.items() if k != "frozen_utc"} == json.loads(json.dumps(
            {k: v for k, v in frozen.items() if k != "frozen_utc"}))
        status = "existing frozen file kept (recomputation identical)" if same else "MISMATCH: existing frozen file kept; recomputation differs"
        blob = open(fp).read()
        if not same:
            with open(os.path.join(OUT, "staging-rule-recomputed-mismatch.json"), "w") as fh:
                fh.write(json.dumps(frozen, sort_keys=True, indent=1))
    else:
        blob = json.dumps(frozen, sort_keys=True, indent=1)
        with open(fp, "w") as fh:
            fh.write(blob)
    sha = hashlib.sha256(blob.encode()).hexdigest()
    cell_n = {c: {"events": int(O[O.cell == c].event_id.nunique()), "onsets": int((O.cell == c).sum()),
                  "out0_sum": float(O[O.cell == c].out0.sum()), "tau6_sum_G": float(O[O.cell == c].tau6.sum())}
              for c in sorted(O.cell.unique())}
    return {"frozen_file": "derived/strengthen/staging-rule-frozen.json", "sha256": sha, "freeze_status": status,
            "r_per_100k_out0": frozen["r_per_100k_out0"], "r_tier": frozen["r_tier"], "r_overall": frozen["r_overall"],
            "cell_support": cell_n,
            "development_performance_in_sample": {"primary_E6": perf(O.E6.values), "excess_only": perf(O.E6x.values)},
            "development_performance_leave_one_event_out": {"primary_E6": perf(O.E6_loeo.values),
                                                            "excess_only": perf(O.E6x_loeo.values)},
            "B6_distribution": {str(p): float(np.percentile(O.B6, p)) for p in (10, 50, 90, 99)},
            "note": "development performance is optimistic in sample; the leave-one-event-out version re-estimates r "
                    "without each event. Not scored on 2025."}


# ----------------------------------------------------------------------------------------------- item 6
MED_CODES = {"321": ["321"], "311": ["311"], "321_311": ["321", "311"]}
MED_INSTR = ["Gm", "Tm"]


def load_med(fips):
    """311/321 county x local-hour counts over the pulled item-6 intervals; NaN outside the intervals."""
    import strengthen_pull as sp_
    cix = {int(f): i for i, f in enumerate(fips)}
    iv = pd.read_parquet(os.path.join(XS, "med_intervals.parquet"))
    cover = np.zeros((len(fips), NH3), bool)
    expected_files, missing = 0, []
    for r in iv.itertuples():
        a = int((r.a - T2022) / pd.Timedelta(hours=1))
        b = int((r.b - T2022) / pd.Timedelta(hours=1))
        cover[cix[int(r.fips)], a:b] = True
        t = r.a
        while t < r.b:
            u = min(r.b, t + pd.Timedelta(days=sp_.CHUNK_DAYS))
            expected_files += 1
            fn = os.path.join(MED, f"{int(r.fips)}_{pd.Timestamp(t):%Y%m%d%H}_{pd.Timestamp(u):%Y%m%d%H}.json")
            if not os.path.exists(fn):
                missing.append(os.path.basename(fn))
            t = u
    A = {c: np.where(cover, 0.0, np.nan) for c in ("321", "311")}
    outside, n_at_limit = 0, 0
    for fn in os.listdir(MED):
        if not fn.endswith(".json"):
            continue
        f = int(fn.split("_")[0])
        rows = json.load(open(os.path.join(MED, fn)))
        if len(rows) >= 2000:
            n_at_limit += 1
        if not rows:
            continue
        d = pd.DataFrame(rows)
        ts = pd.to_datetime(dict(year=d.EXPR_1, month=d.EXPR_2, day=d.EXPR_3, hour=d.EXPR_4))
        t = ((ts - T2022) / pd.Timedelta(hours=1)).astype(int).values
        for c in ("321", "311"):
            k = (d.INC_TYPE == c).values
            tt = t[k]
            okc = (tt >= 0) & (tt < NH3)
            okc[okc] = cover[cix[f], tt[okc]]
            outside += int((~okc).sum())
            np.add.at(A[c][cix[f]], tt[okc], d.n.values[k][okc].astype(float))
    return A, cover, {"expected_files": expected_files, "missing_files": len(missing), "missing_examples": missing[:5],
                      "counts_outside_intervals": outside, "files_at_2000_row_limit": n_at_limit}


def pois_fit(X, y, ridge=1.0, maxit=60):
    pen = np.ones(X.shape[1])
    pen[0] = 0.0
    b = np.zeros(X.shape[1])
    b[0] = np.log(max(y.mean(), 1e-3))
    for _ in range(maxit):
        mu = np.exp(np.clip(X @ b, -20, 20))
        g = X.T @ (y - mu) - ridge * pen * b
        H = (X.T * mu) @ X + ridge * np.diag(pen)
        step = np.linalg.solve(H, g)
        b += step
        if np.abs(step).max() < 1e-8:
            break
    return b


def med_design(t, fips_i, wx, hol, dense):
    hod = t % 24
    dow = (T2022.dayofweek + t // 24) % 7
    day = t // 24
    cols = [np.ones(len(t))]
    if dense:
        cols += [(hod == h).astype(float) for h in range(1, 24)] + [(dow == d).astype(float) for d in range(1, 7)]
    else:
        cols += [((hod // 6) == b).astype(float) for b in range(1, 4)] + [(dow >= 5).astype(float)]
    cols.append(hol[day].astype(float))
    wv = wx[fips_i][day]  # (n, 4)
    return np.column_stack(cols), wv, day / 365.25


def counterfactuals_med(ws, A, nonout, wx, hol):
    """Gm (per-window Poisson GLM on the 56 d before the window) and Tm (4-week same hour-of-week mean, fallback 8
    weeks) at window rows; plus flags."""
    n = len(ws)
    Gm = np.full((n, len(KS)), np.nan)
    info = {"windows": n, "gm_no_training": 0, "gm_nonreporting_lt10": 0, "gm_sparse_design": 0}
    Am = np.where(nonout, A, np.nan)
    ci_, t0 = ws.ci.values, ws.t0.values
    lags = np.stack([wmat(Am, ci_, t0 - 168 * k) for k in range(1, 9)])
    with np.errstate(invalid="ignore", divide="ignore"):
        t4 = np.nanmean(lags[:4], 0)
        t8 = np.nanmean(lags, 0)
    Tm = np.where(np.isfinite(t4), t4, t8)
    for j in range(n):
        c, s = int(ci_[j]), int(t0[j]) - 24
        tr = np.arange(max(0, s - 56 * 24), max(0, s))
        tr = tr[np.isfinite(Am[c, tr])] if len(tr) else tr
        if len(tr) < 336:
            info["gm_no_training"] += 1
            continue
        ytr = Am[c, tr]
        if ytr.sum() < 10:
            info["gm_nonreporting_lt10"] += 1
            continue
        dense = ytr.sum() >= 200
        info["gm_sparse_design"] += int(not dense)
        Xd, wv, tr_t = med_design(tr, c, wx, hol, dense)
        okw = np.all(np.isfinite(wv), 1)
        if okw.sum() < 336:
            info["gm_no_training"] += 1
            continue
        mw, sw = wv[okw].mean(0), wv[okw].std(0)
        sw[sw == 0] = 1.0
        X = np.column_stack([Xd, (wv - mw) / sw, tr_t])[okw]
        b = pois_fit(X, ytr[okw])
        tw = s + 24 + KS
        inr = (tw >= 0) & (tw < NH3)
        Xw, wvw, tw_t = med_design(np.clip(tw, 0, NH3 - 1), c, wx, hol, dense)
        zlo, zhi = ((wv[okw] - mw) / sw).min(0), ((wv[okw] - mw) / sw).max(0)
        Xw = np.column_stack([Xw, np.clip((wvw - mw) / sw, zlo, zhi), np.minimum(tw_t, tr_t[okw].max())])
        p = np.exp(np.clip(Xw @ b, -20, 20))
        p[~inr | ~np.all(np.isfinite(wvw), 1)] = np.nan
        Gm[j] = p
    return {"Gm": Gm, "Tm": Tm}, info


def weather_arrays(fips):
    w = pd.concat([pd.read_parquet(p) for p in WEATHER], ignore_index=True)
    w = w[(w.date >= T2022) & (w.date < T_END)]
    cix = {int(f): i for i, f in enumerate(fips)}
    arr = np.full((len(fips), NH3 // 24, 4), np.nan)
    w = w[w.fips.isin(cix)]
    d = ((w.date - T2022) / pd.Timedelta(days=1)).astype(int).values
    ci_ = w.fips.map(cix).values
    for k, v in enumerate(("tmin", "tmax", "precip", "wind")):
        arr[ci_, d, k] = w[v].values
    sys.path.insert(0, os.path.join(SCR, "pylib"))
    import holidays
    hol = set()
    for yy in YEARS:
        hol |= set(pd.Timestamp(x) for x in holidays.US(years=yy).keys())
    days = pd.date_range(T2022, periods=NH3 // 24, freq="D")
    return arr, np.array([dd in hol for dd in days])


def drift_tables():
    dirs = DRIFT_DIRS or (DRIFT,)

    def find(name):
        return next((os.path.join(d, name) for d in dirs if os.path.exists(os.path.join(d, name))), None)
    out = {}
    nat = {}
    for yy in DRIFT_YEARS:
        pm, pa = find(f"state_med_{yy}.json"), find(f"state_all_{yy}.json")
        if not (pm and pa):
            continue
        m = pd.DataFrame(json.load(open(pm)))
        a = pd.DataFrame(json.load(open(pa)))
        piv = m.pivot_table(index="STATE", columns="INC_TYPE", values="n", aggfunc="sum").fillna(0)
        piv["all"] = a.set_index("STATE").n.reindex(piv.index).fillna(0)
        nat[yy] = {"n_321": float(piv["321"].sum()), "n_311": float(piv["311"].sum()), "n_all": float(a.n.sum()),
                   "share_321_of_all": float(piv["321"].sum() / a.n.sum()), "share_311_of_all": float(piv["311"].sum() / a.n.sum()),
                   "ratio_311_to_321": float(piv["311"].sum() / piv["321"].sum()), "states_reporting_321": int((piv["321"] > 0).sum())}
        out[yy] = piv
    res = {"national_by_year": nat, "years": sorted(out), "note": DRIFT_NOTE}
    if YEARS[0] in out and YEARS[-1] in out:
        s = pd.concat({yy: out[yy]["321"] / out[yy]["all"] for yy in out}, axis=1)
        res["state_share_321_by_year"] = {st: {int(k): float(v) for k, v in r.items() if np.isfinite(v)} for st, r in s.iterrows()}
    cy, seen = [], set()
    for dd in dirs:
        for fn in os.listdir(dd):
            if fn.startswith("county_"):
                _, f, yy = fn[:-5].split("_")
                if (f, yy) in seen or (DRIFT_COUNTIES is not None and int(f) not in DRIFT_COUNTIES):
                    continue
                seen.add((f, yy))
                rows = json.load(open(os.path.join(dd, fn)))
                d = {r["INC_TYPE"]: r["n"] for r in rows}
                cy.append({"fips": int(f), "year": int(yy), "n_321": d.get("321", 0), "n_311": d.get("311", 0)})
    if cy:
        cy = pd.DataFrame(cy)
        p = cy.pivot_table(index="fips", columns="year", values="n_321").fillna(0)
        q = cy.pivot_table(index="fips", columns="year", values="n_311").fillna(0)
        cmp_ = {}
        for a_, b_ in DRIFT_PAIRS:
            if a_ in p and b_ in p:
                both = (p[a_] > 0) & (p[b_] > 0)
                lc = np.log(p.loc[both, b_] / p.loc[both, a_])
                cmp_[f"{a_}_{b_}"] = {"counties_both_reporting": int(both.sum()),
                                      "started_reporting": int(((p[a_] == 0) & (p[b_] > 0)).sum()),
                                      "stopped_reporting": int(((p[a_] > 0) & (p[b_] == 0)).sum()),
                                      "median_log_change": float(lc.median()),
                                      "share_abs_change_gt_50pct": float((np.abs(np.exp(lc) - 1) > 0.5).mean()),
                                      "q10_q90_log_change": [float(lc.quantile(.1)), float(lc.quantile(.9))],
                                      "total_ratio": float(p[b_].sum() / p[a_].sum()),
                                      "total_ratio_311": float(q[b_].sum() / q[a_].sum()) if q[a_].sum() else None}
        res["county_321_year_over_year"] = cmp_
        res["county_totals_by_year"] = {int(yy): {"n_321": float(p[yy].sum()), "n_311": float(q[yy].sum()),
                                                  "counties_reporting_321": int((p[yy] > 0).sum()), "counties": int(len(p))}
                                        for yy in p.columns}
    return res


def med_windows(ws, Y, nonout, wx, hol):
    """Item-6 windows with >= 1 common row in k >= -6 (events keeping an outage window) and their excess and scale
    matrices under Gm and Tm for the county x local-hour counts Y. Returns (windows, X, S, diagnostics)."""
    cf, info = counterfactuals_med(ws, Y, nonout, wx, hol)
    Yw0 = wmat(Y, ws.ci.values, ws.t0.values)
    ok0 = np.isfinite(Yw0) & np.all([np.isfinite(v) for v in cf.values()], 0)
    keep = ok0[:, KS >= -6].sum(1) > 0
    wsc = ws[keep].reset_index(drop=True)
    wsc = wsc[wsc.event_id.isin(wsc[wsc.role == "O"].event_id)].reset_index(drop=True)
    sel = np.where(keep)[0][ws[keep].event_id.isin(wsc.event_id).values]
    Yw, ok = Yw0[sel], ok0[sel]
    X = {k: np.where(ok, Yw - cf[k][sel], np.nan) for k in MED_INSTR}
    S = {k: np.where(ok, cf[k][sel], np.nan) for k in MED_INSTR}
    isO = wsc.role.values == "O"
    blk = {"counterfactual_info": info, "windows_kept_with_rows": {"outage": int(isO.sum()), "placebo": int((~isO).sum())},
           "windows_dropped_no_rows": {"outage": int(((ws.role == "O").values & ~keep).sum()),
                                       "placebo": int(((ws.role == "P").values & ~keep).sum())},
           "n_events": int(wsc[isO].event_id.nunique()),
           "n_rows_common_outage": int(ok[isO].sum()), "n_rows_common_placebo": int(ok[~isO].sum()),
           "observed_outage_-6_72": float(np.nansum(np.where(ok, Yw, 0)[isO][:, KS >= -6])),
           "counterfactual_mean_ratio_Tm_over_Gm_outage": float(np.nansum(S["Tm"][isO]) / np.nansum(S["Gm"][isO]))}
    return wsc, X, S, blk


def item6():
    t0_ = time.time()
    fips = panel_fips()
    cty = counties().set_index("fips")
    A, cover, lm = load_med(fips)
    res = {"step": "item6_medical_co_outcome", "instruments": MED_INSTR, "pull_check": lm}
    save(res, "item6_medical.json")
    nonout = exposure(("nonout",))["nonout"][:, H0:H0 + NH3] & cover
    wx, hol = weather_arrays(fips)
    w = pd.read_parquet(os.path.join(XS, "windows3.parquet"))
    ws = select3(w)
    E = ws[ws.role == "O"].event_id.nunique()
    W = boot_weights(E, SEED + 600)
    ev_ids_all = np.array(sorted(ws[ws.role == "O"].event_id.unique()))
    arrays = {}
    for code, parts in MED_CODES.items():
        Y = sum(A[c] for c in parts)
        wsc, X, S, blk = med_windows(ws, Y, nonout, wx, hol)
        ws_all, ws = ws, wsc
        W = boot_weights(ws[ws.role == "O"].event_id.nunique(), SEED + 600)
        for mode in ESTIMATORS:
            f = did_fit(ws, X, S, W, mode=mode)
            b = {"pooled": did_report(f, MED_INSTR)}
            full, boot, XOh, _ = profile_fit(ws, X, S, W, mode)
            b["pretrend"] = {nm: pretrend(full, boot, m) for m, nm in enumerate(MED_INSTR)}
            b["profile_G"] = {int(k): {"delta": float(full[i, 0]), "ci95": ci(boot[:, i, 0])} for i, k in enumerate(KS)
                              if k <= 24 or k % 6 == 0}
            if mode in ("event_rho", "eb_rho"):
                b["kappa"] = {SEGN[s]: {nm: float(f["kappa"][s, m]) for m, nm in enumerate(MED_INSTR)} for s in range(len(SEGN))}
                for stag, col, labels in (("share20_tertile", "tier", TIERS[:3]), ("onset_band", "band", BANDS),
                                          ("event_year", "year", [str(yy) for yy in YEARS])):
                    st = ws[col].astype(int).values - (YEARS[0] if col == "year" else 0)
                    fq = did_fit(ws, X, S, W, strata=st, nq=len(labels), mode=mode)
                    b[stag] = {lab: did_report(fq, MED_INSTR, q) for q, lab in enumerate(labels)}
            blk[mode] = b
            if mode == "eb_rho":
                arrays[code] = f
        res[code] = blk
        ws = ws_all
        save(res, "item6_medical.json")
    for code, f in arrays.items():
        np.savez_compressed(os.path.join(XS, f"item6_arrays_{code}.npz"), ev_ids=f["ev_ids"], XO=f["XO"], MO=f["MO"],
                            XP=f["XP"], MP=f["MP"], N=f["N"], NN=f["NN"], has=f["has"], names=np.array(MED_INSTR))
    # baseline 321 rate per county (non-outage covered hours) for item-8 projections
    base = {}
    for c in ("321", "311"):
        a = np.where(nonout, A[c], np.nan)
        with np.errstate(invalid="ignore"):
            base[c] = np.nanmean(a, 1)
    pd.DataFrame({"fips": fips, "rate321": base["321"], "rate311": base["311"],
                  "pop": cty["pop"].reindex(fips).values}).to_parquet(os.path.join(XS, "med_baseline_rates.parquet"), index=False)
    res["drift"] = drift_tables()
    res["baseline_mean_hourly_by_year_outage_and_placebo_counties"] = {
        c: {str(yy): float(np.nanmean(np.where(nonout, A[c], np.nan)[:, (pd.date_range(T2022, periods=NH3, freq="h").year == yy)]))
            for yy in YEARS} for c in ("321", "311")}
    res["secs"] = round(time.time() - t0_, 1)
    save(res, "item6_medical.json")


# ----------------------------------------------------------------------------------------------- item 7
def load_arrays(path):
    a = np.load(path)
    return {k: a[k] for k in a.files}


def event_var(f, m):
    """Poisson-approximate variance of each event's post-period DiD total (for the random-effects summary)."""
    iP = [SEGN.index(s) for s in POST]
    XO, MO, XP, MP = f["XO"][:, 0, :, m], f["MO"][:, 0, :, m], f["XP"][:, :, m], f["MP"][:, :, m]
    kap = np.where(np.isinf(f["kappa"][:, m]), np.nan, f["kappa"][:, m])
    YO, YP = np.maximum(XO + MO, MO), np.maximum(XP + MP, MP)
    den = MP + np.nan_to_num(kap)[None]
    with np.errstate(divide="ignore", invalid="ignore"):
        pv = np.where((den > 0) & np.isfinite(kap)[None], MO ** 2 * YP / den ** 2, 0.0)
    return (YO + pv)[:, iP].sum(1)


def dl_random_effects(f, m, min_N=1e4):
    from scipy.stats import t as tdist
    iP = [SEGN.index(s) for s in POST]
    tau = f["evt"][:, 0, iP, m].sum(1)
    N = f["N"][:, 0]
    ok = (N >= min_N) & (f["MO"][:, 0, iP, m].sum(1) > 0)
    r = 1e5 * tau[ok] / N[ok]
    v = (1e5 / N[ok]) ** 2 * np.maximum(event_var(f, m)[ok], 1.0)
    w = 1 / v
    mfe = (w * r).sum() / w.sum()
    Q = (w * (r - mfe) ** 2).sum()
    k = len(r)
    C = w.sum() - (w ** 2).sum() / w.sum()
    t2 = max(0.0, (Q - (k - 1)) / C)
    ws_ = 1 / (v + t2)
    mu_ = (ws_ * r).sum() / ws_.sum()
    se = np.sqrt(1 / ws_.sum())
    q = tdist.ppf(0.975, k - 2)
    return {"n_events": int(k), "min_customers_out": min_N, "variance_floor_counts": 1.0,
            "excluded_zero_expected": int(((N >= min_N) & ~ok).sum()), "mean_re": float(mu_), "ci95": [float(mu_ - 1.96 * se), float(mu_ + 1.96 * se)],
            "tau2_between": float(t2), "I2": float(max(0.0, (Q - (k - 1)) / Q)) if Q > 0 else 0.0,
            "prediction_interval_95": [float(mu_ - q * np.sqrt(t2 + se ** 2)), float(mu_ + q * np.sqrt(t2 + se ** 2))]}


def robustness_table(arr, names, meta, storms, other_tc, seed, instr=None):
    ev = arr["ev_ids"]
    E = len(ev)
    iP = [SEGN.index(s) for s in POST]
    out = {}
    hurr = np.isin(ev, [e for v in storms.values() for e in v])
    alltc = hurr | np.isin(ev, [e for v in other_tc.values() for e in v])
    for mode in ("event_rho", "eb_rho"):
        W = boot_weights(E, seed)
        f = fit_arrays(ev, arr["XO"], arr["MO"], arr["XP"], arr["MP"], arr["N"], arr["NN"], arr["has"], W, mode=mode)
        lev = leverage_block(f, names, meta, seed + 1)
        o = {}
        for m, nm in enumerate(names):
            if instr and nm not in instr:
                continue
            rep = did_report(f, names)[nm]
            row = {"full": {"per_100k": rep["per_100k_customers_out"], "mean_per_event": rep["mean_per_event"],
                            "n_events": int(E)},
                   "loeo_range_per_100k": [lev[nm]["loeo_per_100k"]["min"], lev[nm]["loeo_per_100k"]["max"]],
                   "loeo_range_mean_per_event": [lev[nm]["loeo_mean_per_event"]["min"], lev[nm]["loeo_mean_per_event"]["max"]],
                   "most_influential_event": lev[nm]["most_influential_events"][0]}
            for tag, drop in (("hurricanes_excluded", hurr), ("all_tropical_cyclones_excluded", alltc)):
                keep = ~drop
                r0, pe0, _ = rate_under(f, np.ones((1, E)) * keep, m)
                rb, peb, _ = rate_under(f, subset_weights(keep, seed + 2), m)
                row[tag] = {"per_100k": pk(r0[0], rb), "mean_per_event": pk(pe0[0], peb), "n_events": int(keep.sum()),
                            "events_dropped": [int(e) for e in ev[drop]]}
            for tag in ("without_top_leverage_event_1154", "without_top_customers_out_event"):
                if tag in lev[nm]:
                    row[tag] = lev[nm][tag]
            row["median_event_rate_per_100k_N_ge_10k"] = lev[nm]["median_event_rate_per_100k_N_ge_10k"]
            row["median_event_rate_per_100k_all"] = lev[nm]["median_event_rate_per_100k"]
            row["random_effects_N_ge_10k"] = dl_random_effects(f, m)
            o[nm] = row
        out[mode] = o
    return out


def item7():
    t0_ = time.time()
    ep, ev = est.load_events()
    pv = ev[ev.pilot]
    storms, other = storm_events(pv, HURRICANES), storm_events(pv, OTHER_TC)
    a3 = load_arrays(os.path.join(XS, "item3_arrays.npz"))
    names3 = [str(x) for x in a3["names"]]
    meta = event_meta(a3["ev_ids"])
    res = {"step": "item7_robustness", "hurricane_events": storms, "other_tropical_cyclone_events": other,
           "outcome_353": robustness_table(a3, names3, meta, storms, other, SEED + 700)}
    save(res, "item7_robustness.json")
    for code in ("321", "321_311", "311"):
        p = os.path.join(XS, f"item6_arrays_{code}.npz")
        if os.path.exists(p):
            a6 = load_arrays(p)
            res[f"outcome_{code}"] = robustness_table(a6, [str(x) for x in a6["names"]], event_meta(a6["ev_ids"]),
                                                      storms, other, SEED + 710)
            save(res, "item7_robustness.json")
    res["secs"] = round(time.time() - t0_, 1)
    save(res, "item7_robustness.json")


# ----------------------------------------------------------------------------------------------- item 8
def block_windows(evs, first_by_event, is_elig, dq_ok, elig_f_year, cix_all, cty):
    """Outage and placebo windows (UTC onsets) for block events; exposure/eligibility only."""
    recs = []
    for e in evs.itertuples():
        first = first_by_event[e.event_id]
        for f, on in first.items():
            f = int(f)
            if is_elig(f, e.year) and dq_ok(f) and f in cty.index:
                recs.append({"event_id": int(e.event_id), "year": int(e.year), "fips": f, "role": "O", "onset_utc": on})
        er = type("E", (), {"lat": e.lat, "lon": e.lon, "year": int(e.year)})
        for f, dd, nf, non in placebo_candidates(er, first, elig_f_year, cix_all, cty):
            if dq_ok(f):
                recs.append({"event_id": int(e.event_id), "year": int(e.year), "fips": int(f), "role": "P", "onset_utc": non})
    return pd.DataFrame(recs)


def seg_sums(M):
    """(n, len(KS)) -> (n, S) segment sums (NaN -> 0)."""
    M = np.nan_to_num(M)
    return np.stack([M[:, K2S == s].sum(1) for s in range(len(SEGS))], 1)


def block_design(w):
    """Per-event N and segment expected counts (O, P) for a block window table with columns N, MO_s*, role."""
    ids = np.array(sorted(w[w.role == "O"].event_id.unique()))
    eix = {e: i for i, e in enumerate(ids)}
    MO, MP, N = np.zeros((len(ids), len(SEGS))), np.zeros((len(ids), len(SEGS))), np.zeros(len(ids))
    wo, wp = w[w.role == "O"], w[(w.role == "P") & w.event_id.isin(ids)]
    np.add.at(MO, wo.event_id.map(eix).values, np.stack(wo.M.values))
    np.add.at(MP, wp.event_id.map(eix).values, np.stack(wp.M.values))
    np.add.at(N, wo.event_id.map(eix).values, np.nan_to_num(wo.peak_out.values))
    return {"ev_ids": ids, "MO": MO, "MP": MP, "N": N}


def dev_design(f, m):
    iP = [SEGN.index(s) for s in POST]
    tau = f["evt"][:, 0, iP, m].sum(1)
    return {"tau": tau, "N": f["N"][:, 0], "MO": f["MO"][:, 0, :, m], "MP": f["MP"][:, :, m], "kappa": f["kappa"][:, m]}


def vterm(MO, MP, kap):
    iP = [SEGN.index(s) for s in POST]
    k = np.where(np.isinf(kap), np.nan, kap)
    den = MP + np.nan_to_num(k)[None]
    with np.errstate(divide="ignore", invalid="ignore"):
        pt = np.where((den > 0) & np.isfinite(k)[None], MO ** 2 / den, 0.0)
    return (MO + pt)[:, iP].sum(1)


def project_block(dev, blk, effects, seed, nrep=NB):
    """Projected 95% interval width and power of the pooled per-100k rate in a block.
    (a) stratified resampling of development events by quartile of N; (b) design-based variance model."""
    rng = np.random.default_rng(seed)
    R0 = 1e5 * dev["tau"].sum() / dev["N"].sum()
    cuts = np.quantile(dev["N"], [0.25, 0.5, 0.75])
    sd, sb = np.searchsorted(cuts, dev["N"], side="right"), np.searchsorted(cuts, blk["N"], side="right")
    reps = np.zeros(nrep)
    for b in range(nrep):
        idx = np.concatenate([np.where(sd == s)[0][rng.integers((sd == s).sum(), size=int((sb == s).sum()))]
                              for s in range(4) if (sb == s).sum() > 0])
        reps[b] = 1e5 * dev["tau"][idx].sum() / dev["N"][idx].sum()
    q = np.percentile(reps, [2.5, 50, 97.5])

    def pw_shift(v):
        est_v = reps - R0 + v
        return float(np.mean(est_v - (q[1] - q[0]) > 0) + np.mean(est_v + (q[2] - q[1]) < 0))
    Vd = vterm(dev["MO"], dev["MP"], dev["kappa"])
    e2 = (dev["tau"] - R0 / 1e5 * dev["N"]) ** 2
    s2 = max(0.0, (e2.sum() - Vd.sum()) / (dev["N"] ** 2).sum())
    Vb = vterm(blk["MO"], blk["MP"], dev["kappa"])
    se_b = 1e5 * np.sqrt((Vb + s2 * blk["N"] ** 2).sum()) / blk["N"].sum()
    se_d = 1e5 * np.sqrt((Vd + s2 * dev["N"] ** 2).sum()) / dev["N"].sum()
    cal = (dev["boot_width"] / 3.92) / se_d if dev.get("boot_width") else 1.0
    from scipy.stats import norm

    def pw_norm(se):
        return {k: float(norm.cdf(abs(v) / se - 1.96) + norm.cdf(-abs(v) / se - 1.96)) for k, v in effects.items()}
    return {"n_events": int(len(blk["N"])), "customers_out_sum": float(blk["N"].sum()),
            "expected_count_outage_-6_72": float(blk["MO"][:, [SEGN.index(s) for s in POST]].sum()),
            "events_per_dev_N_quartile": [int((sb == s).sum()) for s in range(4)],
            "stratified_resampling": {"median": float(q[1]), "q025": float(q[0]), "q975": float(q[2]),
                                      "projected_width": float(q[2] - q[0]),
                                      "power": {k: pw_shift(v) for k, v in effects.items()}},
            "design_based": {"variance_model": "Var(tau_e - R N_e) = V_e + sigma2 N_e^2, V_e Poisson (phi = 1), "
                                               "sigma2 by moments on development residuals",
                             "sigma2_rate_heterogeneity": float(s2), "se": float(se_b),
                             "projected_width": float(3.92 * se_b), "dev_self_se": float(se_d),
                             "power": pw_norm(se_b),
                             "calibration_factor_to_dev_bootstrap": float(cal),
                             "calibrated_projected_width": float(3.92 * se_b * cal),
                             "calibrated_power": pw_norm(se_b * cal)}}


def item8():
    t0_ = time.time()
    import events as evmod
    import exploratory as xp
    fips = panel_fips()
    cix = {int(f): i for i, f in enumerate(fips)}
    cty0 = counties()
    cty = cty0.set_index("fips")
    tz = cty.tzid
    dq_all = dq_table(cty.index.values)
    dq_ok = lambda f: bool(dq_all.dq_pass.get(f, False))  # noqa: E731
    elig, el = est.eligibility()
    res = {"step": "item8_power", "outcome_access": "block enumeration uses EAGLE-I exposure, eligibility aggregates "
           "(prior-year rule; 2025 from 2024 aggregates) and instrument predictions (G, 2020-2021) or frozen "
           "2022-2024 baseline rates (2025, and 321 in both blocks); no NFIRS outcome of 2020-2021 windows or of 2025"}
    # ---- block 2020-2021
    ep, ev = est.load_events()
    b21 = ev[ev.year.isin([2020, 2021]) & (ev.max_peak >= 20000)]
    fb = {k: g.groupby("fips").onset.min() for k, g in ep[ep.event_id.isin(b21.event_id)].groupby("event_id")}
    elig_f = {}
    for (f, yy), (ok, _) in elig.items():
        if ok:
            elig_f.setdefault(yy, set()).add(int(f))
    w21 = block_windows(b21, fb, lambda f, y: elig.get((f, y), (False, False))[0] and f in cix, dq_ok, elig_f, cix, cty)
    w21["ci"] = w21.fips.map(cix).astype(int)
    w21["t0"] = [local_index(o, tz[f]) for o, f in zip(w21.onset_utc, w21.fips)]
    ex = exposure(("out", "frac"))
    window_exposure(w21, ex, cols=(("", "t0"),))
    del ex
    w21 = w21[(w21.role == "O") | (w21.peakfrac < 0.01)].reset_index(drop=True)
    muG = preds(("muG",), full=True)["muG"]
    MG = wmat(muG, w21.ci.values, w21.t0.values, offset=H0)
    del muG
    w21["M"] = list(seg_sums(MG))
    w21["M_missing_share"] = np.isnan(MG).mean(1)
    rates = pd.read_parquet(os.path.join(XS, "med_baseline_rates.parquet")) if os.path.exists(
        os.path.join(XS, "med_baseline_rates.parquet")) else None
    # ---- block 2025 (exposure only; EAGLE-I 2025 build from X7)
    h, _ = xp.load_hourly_2024_2025()
    epi = evmod.episodes(h, mcc())
    epi, evi = evmod.link(epi, cty0)
    evi["year"] = evi.start.dt.year
    b25 = evi[(evi.year == 2025) & (evi.max_peak >= 20000)]
    e25, noncand = xp.eligibility_from(2024)
    el25 = set(e25.loc[e25.eligible, "fips"].astype(int))
    fb25 = {k: g.groupby("fips").onset.min() for k, g in epi[epi.event_id.isin(b25.event_id)].groupby("event_id")}
    all_idx = {int(f): i for i, f in enumerate(cty.index)}
    w25 = block_windows(b25, fb25, lambda f, y: f in el25, dq_ok, {2025: el25}, all_idx, cty)
    H25 = pd.date_range("2024-12-01 00:00", "2025-12-31 23:00", freq="h")
    need = sorted(w25.fips.unique())
    hh = h[h.fips.isin(need)]
    utc = pd.date_range(H25[0] - pd.Timedelta(hours=14), pd.Timestamp("2025-12-31 23:00"), freq="h")
    cust = mcc()
    OUT25, FR25 = np.full((len(need), len(H25)), np.nan), np.full((len(need), len(H25)), np.nan)
    hg = {f: g.set_index("hour").out.astype(float) for f, g in hh.groupby("fips")}
    for i, f in enumerate(need):
        s = hg.get(f, pd.Series(dtype=float)).reindex(utc).fillna(0.0)
        loc = s.index.tz_localize("UTC").tz_convert(tz[f]).tz_localize(None)
        o = pd.Series(s.values, index=loc).groupby(level=0).mean().reindex(H25).ffill().values
        OUT25[i], FR25[i] = o, o / cust.get(f, np.nan)
    del h, hh, hg
    nix = {f: i for i, f in enumerate(need)}
    w25["ni"] = w25.fips.map(nix).astype(int)
    w25["t0"] = [int((est.to_local(o, tz[f]).floor("h") - H25[0]) / pd.Timedelta(hours=1)) for o, f in zip(w25.onset_utc, w25.fips)]
    w25["peakfrac"] = rowmax(wmat(FR25, w25.ni.values, w25.t0.values))
    o_ = wmat(OUT25, w25.ni.values, w25.t0.values, ks=np.arange(-25, 73))
    w25["peak_out"] = rowmax(o_[:, 25:])
    w25 = w25[(w25.role == "O") | (w25.peakfrac < 0.01)].reset_index(drop=True)
    fr = json.load(open(os.path.join(OUT, "staging-rule-frozen.json")))
    cm = {int(k): v for k, v in fr["cmean_by_county"].items()}
    prof = np.array(fr["profile_how"])
    hours25 = H25
    how25 = (hours25.dayofweek * 24 + hours25.hour).values
    PR = prof[how25][None, :]
    cmv = w25.fips.map(cm).values.astype(float)
    idx = w25.t0.values[:, None] + KS[None, :]
    inr = (idx >= 0) & (idx < len(H25))
    M25 = np.where(inr, cmv[:, None] * PR[0, np.clip(idx, 0, len(H25) - 1)], np.nan)
    w25["M"] = list(seg_sums(M25))
    w25["no_frozen_rate"] = ~np.isfinite(cmv)
    res["block_2020_2021"] = {"events_pilot_definition": int(len(b21)),
                              "events_with_outage_window": int(w21[w21.role == "O"].event_id.nunique()),
                              "outage_windows": int((w21.role == "O").sum()), "placebo_windows": int((w21.role == "P").sum()),
                              "G_prediction_missing_share": float(w21.M_missing_share.mean()),
                              "customers_out_peak_sum": float(w21[w21.role == "O"].peak_out.sum())}
    res["block_2025"] = {"events_pilot_definition": int(len(b25)),
                         "events_with_outage_window": int(w25[w25.role == "O"].event_id.nunique()),
                         "outage_windows": int((w25.role == "O").sum()), "placebo_windows": int((w25.role == "P").sum()),
                         "windows_without_frozen_rate": int(w25.no_frozen_rate.sum()),
                         "eligible_counties_2025": int(len(el25)),
                         "counties_ge12_353_in_2024_without_allinc_pull": int(len(noncand)),
                         "customers_out_peak_sum": float(w25[w25.role == "O"].peak_out.sum()),
                         "expected_counts_note": "2025 expected 353 = frozen 2022-2024 county mean x hour-of-week profile "
                                                 "(no 2025 instrument predictions exist)"}
    save(res, "item8_power.json")
    blocks = {"block_2020_2021": block_design(w21), "block_2025": block_design(w25)}
    blocks["combined_2020_2021_2025"] = {k: np.concatenate([blocks["block_2020_2021"][k], blocks["block_2025"][k]])
                                         for k in ("ev_ids", "MO", "MP", "N")}
    a3 = load_arrays(os.path.join(XS, "item3_arrays.npz"))
    names3 = [str(x) for x in a3["names"]]
    proj = {}
    for mode in ("event_rho", "eb_rho"):
        W = boot_weights(len(a3["ev_ids"]), SEED + 800)
        f = fit_arrays(a3["ev_ids"], a3["XO"], a3["MO"], a3["XP"], a3["MP"], a3["N"], a3["NN"], a3["has"], W, mode=mode)
        m = names3.index(PRIM)
        rep = did_report(f, names3)[PRIM]["per_100k_customers_out"]
        eff = {"dev_estimate": rep["est"], "half_dev": rep["est"] / 2, "dev_ci_lower": rep["ci95"][0]}
        dev = dev_design(f, m)
        dev["boot_width"] = rep["ci95"][1] - rep["ci95"][0]
        o = {"effects": eff, "dev_self_check": project_block(dev, {"MO": dev["MO"], "MP": dev["MP"], "N": dev["N"]}, eff, SEED + 801),
             "dev_bootstrap_width": rep["ci95"][1] - rep["ci95"][0]}
        for bn, bl in blocks.items():
            o[bn] = project_block(dev, bl, eff, SEED + 802)
        proj[f"353_{mode}_G"] = o
        res["projections"] = proj
        save(res, "item8_power.json")
    # medical co-outcome: expected 321 in block windows from 2022-2024 county baseline rates
    if rates is not None:
        r = rates.set_index("fips")
        okr = r.rate321 > 0
        lr = np.polyfit(np.log(r.loc[okr, "pop"]), np.log(r.loc[okr, "rate321"]), 1)
        cover_note = {"counties_with_dev_rate": int(okr.sum())}
        for bn, wb in (("block_2020_2021", w21), ("block_2025", w25)):
            rate = wb.fips.map(r.rate321).astype(float)
            miss = ~(rate > 0)
            rate[miss] = np.exp(np.polyval(lr, np.log(wb.fips[miss].map(cty["pop"]).astype(float))))
            hrs = np.array([(K2S == s).sum() for s in range(len(SEGS))], float)[None, :]
            wb = wb.assign(M=list(hrs * rate.values[:, None]))
            cover_note[bn] = {"windows_rate_imputed_from_population": int(miss.sum())}
            blocks[bn + "_321"] = block_design(wb)
        blocks["combined_2020_2021_2025_321"] = {k: np.concatenate([blocks["block_2020_2021_321"][k], blocks["block_2025_321"][k]])
                                                 for k in ("ev_ids", "MO", "MP", "N")}
        res["medical_expected_count_note"] = {**cover_note, "method": "window hours x county mean hourly 321 over "
                                              "non-outage covered 2022-2024 hours; counties without a development rate "
                                              "from a log-log regression on population; assumes 2020-2021 and 2025 321 "
                                              "reporting like 2022-2024 (not checked for 2020-2021: sealed)"}
        for code in ("321", "321_311"):
            p = os.path.join(XS, f"item6_arrays_{code}.npz")
            if not os.path.exists(p):
                continue
            a6 = load_arrays(p)
            n6 = [str(x) for x in a6["names"]]
            for mode in ("event_rho", "eb_rho"):
                W = boot_weights(len(a6["ev_ids"]), SEED + 810)
                f = fit_arrays(a6["ev_ids"], a6["XO"], a6["MO"], a6["XP"], a6["MP"], a6["N"], a6["NN"], a6["has"], W, mode=mode)
                rep = did_report(f, n6)["Gm"]["per_100k_customers_out"]
                eff = {"dev_estimate": rep["est"], "half_dev": rep["est"] / 2, "dev_ci_lower": rep["ci95"][0]}
                dev = dev_design(f, 0)
                dev["boot_width"] = rep["ci95"][1] - rep["ci95"][0]
                o = {"effects": eff, "dev_bootstrap_width": rep["ci95"][1] - rep["ci95"][0],
                     "dev_self_check": project_block(dev, {"MO": dev["MO"], "MP": dev["MP"], "N": dev["N"]}, eff, SEED + 811)}
                for bn in ("block_2020_2021", "block_2025", "combined_2020_2021_2025"):
                    o[bn] = project_block(dev, blocks[bn + "_321"], eff, SEED + 812)
                proj[f"{code}_{mode}_Gm"] = o
                res["projections"] = proj
                save(res, "item8_power.json")
    res["power_note"] = ("power = probability that the block's 95% interval excludes 0 when the true pooled rate equals "
                         "the development estimate, half of it, or the development lower bound. Stratified resampling "
                         "replaces each block event by a development event of the same customers-out quartile (keeps the "
                         "development heterogeneity; ignores block-specific expected counts; primary). The design-based "
                         "model uses Var(tau_e - R N_e) = V_e + sigma2 N_e^2 (V_e = Poisson outage expected count + "
                         "placebo-ratio term, sigma2 by moments on development residuals) with the block's expected counts "
                         "and customers out, calibrated so the development self-check reproduces the development bootstrap "
                         "width; a calibration factor far from 1 (event_rho: 0.70) marks it as unreliable.")
    res["secs"] = round(time.time() - t0_, 1)
    save(res, "item8_power.json")


# ----------------------------------------------------------------------------------------------- summary
def _f(q, d=2):
    if q is None or q.get("est") is None:
        return "NA"
    c = q.get("ci95") or [None, None]
    if c[0] is None:
        return f"{q['est']:.{d}f}"
    return f"{q['est']:.{d}f} [{c[0]:.{d}f}, {c[1]:.{d}f}]"


def summary():
    J = {}
    for n in ("windows3", "item3_did", "item4_dense_metro", "item5_rescue_unit_hours", "item6_medical",
              "item7_robustness", "item8_power"):
        p = os.path.join(OUT, n + ".json")
        J[n] = json.load(open(p)) if os.path.exists(p) else None
    notes = json.load(open(NOTES))
    L = ["# EXPLORATORY strengthening items 3-8 (development data only)", "", f"**{LABEL}**", "",
         "Plan: `research/strengthening-plan-v2.md` items 3-8 and 'v2.1 refinements'. Specification written before any "
         "outcome-bearing step: `derived/strengthen/notes-items3-8.json` (spec, deviations, operational notes). Code: "
         "`experiments/code/strengthen.py`, `strengthen_pull.py`. Intervals: 2,000 event-bootstrap resamples, percentile. "
         "Instruments T, G, L (353); Gm, Tm (311/321). Estimators of the hazard-only placebo adjustment: event_rho "
         "(prespecified), eb_rho (empirical-Bayes shrinkage; post hoc deviation), pooled_rho (not event-matched).",
         f"Generated {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}.", ""]
    iv2 = os.path.join(OUT, "instrument-validity-v2.json")
    if os.path.exists(iv2):
        v2 = json.load(open(iv2))
        L += [f"Primary instrument: item 2 (instruments_var.py, other agent) reports primary_instrument_v2 = "
              f"**{v2.get('primary_instrument_v2')}** (L passes all v2 tests: {v2.get('L_passes_all_v2')}); tables below list "
              "G first (pilot rule at the time items 3-8 were specified) and always include T and L. Mean predictions are "
              "unchanged by the variance fix, so the L rows are the primary-instrument results.", ""]
    w = J["windows3"]
    if w:
        d = w["dq_rule"]
        L += ["## Data-quality rule (EAGLE-I customers < 50% of ACS occupied units)", "",
              f"{d['panel_counties_failing']} of {d['counties_in_panel']} panel counties fail (18 in North Carolina; "
              f"list in windows3.json). Excluded: {d['outage_windows_excluded']} of {d['outage_windows_total']} pilot "
              f"outage county windows ({d['outage_events_losing_all_counties']} events lose all outage counties), "
              f"{d['placebo_windows_excluded']} of {d['placebo_windows_total']} placebo windows; "
              f"{d['candidate_county_years_excluded']} of {d['candidate_county_years_total']} candidate county-years "
              f"({d['candidate_counties_excluded']} counties).", ""]
    x = J["item3_did"]
    if x:
        L += ["## Item 3. Event-study DiD, total outage-attributable excess 353 (k = -6..+72 h)", "",
              f"{x['n_events']} events, {x['n_outage_windows']} outage and {x['n_placebo_windows']} placebo county windows; "
              f"events without any placebo window {x['events_without_placebo_windows']}; events using the pooled rho in "
              f"0-23 h (event_rho) {x['events_using_pooled_rho_in_0_23h']}.", "",
              "| estimator | instrument | total excess | per event | per 100k customers out (peak) | per 100k newly out | "
              "pre-trend sum -24..-7 | joint p | pre-trend pass | level-shift adj. per 100k |", "|---|---|---|---|---|---|---|---|---|---|"]
        for mode in ESTIMATORS:
            for k in ("G", "T", "L"):
                q, pt = x[mode]["pooled"][k], x[mode]["pretrend"][k]
                L.append(f"| {mode} | {k} | {_f(q['total_excess'], 0)} | {_f(q['mean_per_event'])} | "
                         f"{_f(q['per_100k_customers_out'])} | {_f(q['per_100k_newly_out'])} | {_f(pt['sum_-24_-7'], 0)} | "
                         f"{pt['joint_wald_p']:.3f} | {pt['pass']} | {_f(q['level_shift_adjusted_per_100k_customers_out'])} |")
        L += ["", "Segments (G): " + "; ".join(
            f"{mode}: " + ", ".join(f"{s} {_f(v, 0)}" for s, v in x[mode]["pooled"]["G"]["segments"].items()) +
            f" (lead share {x[mode]['pooled']['G']['lead_share_of_total']:.2f})" for mode in ("event_rho", "eb_rho")) + "."]
        pr = x["event_rho"]["profile"]
        L += ["Hourly DiD profile (event_rho, G), k = -6..+6: " + ", ".join(
            f"{k}: {pr[str(k)]['G']['delta']:.0f}" for k in range(-6, 7)) + ".", ""]
        L += ["Leverage-robust variants (per 100k customers out):", "",
              "| estimator | instrument | pooled | LOEO range | without 1154 (Beryl) | without top customers-out event | "
              "median event rate (all) | median event rate (N >= 10k) |", "|---|---|---|---|---|---|---|---|"]
        for mode in ("event_rho", "eb_rho"):
            for k in ("G", "T", "L"):
                lv = x[mode]["leverage_robust"][k]
                tn = lv["without_top_customers_out_event"]
                L.append(f"| {mode} | {k} | {_f(x[mode]['pooled'][k]['per_100k_customers_out'])} | "
                         f"{lv['loeo_per_100k']['min']:.2f}-{lv['loeo_per_100k']['max']:.2f} | "
                         f"{_f(lv['without_top_leverage_event_1154']['per_100k_customers_out'])} | "
                         f"{tn['event_id']}: {_f(tn['per_100k_customers_out'])} | {_f(lv['median_event_rate_per_100k'])} | "
                         f"{_f(lv['median_event_rate_per_100k_N_ge_10k'])} |")
        L += ["", "Strata (G, per 100k customers out; n events):", ""]
        for mode in ("event_rho", "eb_rho"):
            for tag, v in x[mode]["strata"].items():
                L.append(f"- {mode} {tag}: " + "; ".join(
                    (f"{lab} {_f(q['G']['per_100k_customers_out'])} (n {q['n_events']})" if not lab.startswith("diff")
                     else f"{lab} {_f(q)}") for lab, q in v.items() if not lab.startswith("diff") or lab.endswith("_G")))
        L += ["", "Sensitivities (G per 100k customers out; event_rho / eb_rho):", ""]
        for tag, v in x.get("sensitivities", {}).items():
            L.append(f"- {tag} ({v['n_events']} events): {_f(v['event_rho']['G']['per_100k_customers_out'])} / "
                     f"{_f(v['eb_rho']['G']['per_100k_customers_out'])}")
        L.append("")
    x = J["item4_dense_metro"]
    if x:
        wd = x["windows"]
        L += ["## Item 4. Dense-metro estimand (relaxed outage definition; share20 tiers). Descriptive secondary.", "",
              f"Relaxed episodes (>= max(2,000; 1%) for >= 2 h), 2022-2024: {x['n_relaxed_episodes_all_counties']:,} (all "
              f"counties) in {x['n_relaxed_events']:,} relaxed events ({x['n_relaxed_events_pilot_size']} pilot-size). "
              f"Outage windows {wd['outage']:,} ({x['outage_windows_dropped_96h_rule']} dropped by the 96 h rule) in "
              f"{wd['events_with_outage_window']:,} events; placebo windows {wd['placebo']:,}. Dense decile (share20 >= "
              f"{x['share20_cutpoints']['q90']:.3f}): {wd['outage_dense_decile']} windows in "
              f"{len(wd['dense_decile_counties'])} counties.", "",
              "| estimator | stratum | events | per 100k customers out G | T | L | per event G | first day (-6..23) per 100k G | pre-trend sum G | level-shift adj. G |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for mode in ("eb_rho", "event_rho"):
            for g, q in x[mode]["strata"].items():
                L.append(f"| {mode} | {g} | {q['n_events']} | {_f(q['G']['per_100k_customers_out'])} | "
                         f"{q['T']['per_100k_customers_out']['est']:.2f} | {q['L']['per_100k_customers_out']['est']:.2f} | "
                         f"{_f(q['G']['mean_per_event'])} | {_f(q['first_day_-6_23']['G']['per_100k_customers_out'])} | "
                         f"{_f(q['G']['pre_period_-24_-7'], 0)} | {_f(q['G']['level_shift_adjusted_per_100k_customers_out'])} |")
            L.append(f"| {mode} | T3 - T1 | | {_f(x[mode]['diff_T3_minus_T1_per_100k']['G'])} | | | | | | |")
            L.append(f"| {mode} | D10 - rest | | {_f(x[mode]['diff_D10_minus_rest_per_100k']['G'])} | | | | | | |")
        L.append("")
    x = J["item5_rescue_unit_hours"]
    if x:
        b, o = x["baseline"], x["outage_window_rescues_-6_72"]
        fa = x["field_availability_share_non_null"]
        L += ["## Item 5. Rescue-unit-hours and the frozen staging rule", "",
              f"Fields: ALARM/ARRIVAL/LU_CLEAR non-null {fa['ALARM']:.3f}/{fa['ARRIVAL']:.3f}/{fa['LU_CLEAR']:.3f}; "
              f"apparatus counts {fa['SUP_APP']:.3f}. Units: epoch ms holding local wall-clock time. Valid durations "
              f"(0-12 h) {x['duration_checks']['valid_share']:.4f}; median {x['duration_checks']['valid_quantiles_min']['50']:.0f} "
              f"min. Unit-hours per rescue: baseline {b['mean_unit_hours_per_rescue']:.3f} vs outage windows "
              f"{o['mean_unit_hours_per_rescue']:.3f} (incident-hours {b['mean_incident_hours_per_rescue']:.3f} vs "
              f"{o['mean_incident_hours_per_rescue']:.3f}; median response {b['median_response_min']:.0f} vs "
              f"{o['median_response_min']:.0f} min). Count check vs panel: {x['count_consistency_with_panel_y']}.", ""]
        for tag in ("rescue_unit_hours", "incident_hours"):
            q = x[tag]
            L.append(f"- Excess {tag.replace('_', ' ')} (event_rho): " + "; ".join(
                f"{k} total {_f(q['pooled'][k]['total_excess'], 0)}, per 100k customers out {_f(q['pooled'][k]['per_100k_customers_out'])}"
                for k in ("G", "T", "L")) + ". G by share20 tertile: " + "; ".join(
                f"{lab} {_f(v['G']['per_100k_customers_out'])}" for lab, v in q["share20_tertile"].items()) +
                f"; D10 {_f(q['share20_top_decile']['D10_dense']['G']['per_100k_customers_out'])}. G by onset band: " + "; ".join(
                f"{lab} {_f(v['G']['per_100k_customers_out'])}" for lab, v in q["onset_band"].items()) + ".")
        s = x["staging_rule"]
        L += ["", f"Staging rule frozen in `{s['frozen_file']}` (sha256 {s['sha256'][:16]}...): stage if E6 = B6_c + OUT0/1e5 x r_cell >= 1; "
              f"r per 100k customers out at onset: {', '.join(f'{k} {v:.2f}' for k, v in s['r_per_100k_out0'].items())} "
              "(cell = share20 tertile _ night). Development performance (not 2025):", ""]
        for lab, key in (("in sample", "development_performance_in_sample"), ("leave-one-event-out", "development_performance_leave_one_event_out")):
            for rule, v in s[key].items():
                t, n = v["triggered"], v["not_triggered"]
                L.append(f"- {lab}, {rule}: triggered {v['n_triggered']} of {v['n_county_onsets']} county onsets "
                         f"({v['n_events_with_trigger']} events); O/E triggered {_f(t['O_over_E'])}; share with >= 1 rescue "
                         f"triggered {_f(t['share_with_ge1_rescue'])} vs not {_f(n['share_with_ge1_rescue'])}; difference "
                         f"{_f(v['share_difference_triggered_minus_not'])}; sensitivity {v['sensitivity_share_of_observed_0_5h_rescues_in_triggered']:.2f}.")
        L.append("")
    x = J["item6_medical"]
    if x:
        L += ["## Item 6. Medical co-outcome (NFIRS 321, 311), same DiD", "",
              f"Pull check: {x['pull_check']}.", "",
              "| outcome | estimator | instrument | events | total excess | per 100k customers out | excess / expected | pre-trend sum | joint p | pass | level-shift adj. |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for code in ("321", "311", "321_311"):
            if code not in x:
                continue
            for mode in ESTIMATORS:
                for k in MED_INSTR:
                    q, pt = x[code][mode]["pooled"][k], x[code][mode]["pretrend"][k]
                    L.append(f"| {code} | {mode} | {k} | {x[code]['n_events']} | {_f(q['total_excess'], 0)} | "
                             f"{_f(q['per_100k_customers_out'])} | {q['excess_over_expected']:.3f} | {_f(pt['sum_-24_-7'], 0)} | "
                             f"{pt['joint_wald_p']:.3f} | {pt['pass']} | {_f(q['level_shift_adjusted_per_100k_customers_out'])} |")
        for code in ("321", "311"):
            if code in x:
                q = x[code]["eb_rho"]
                L.append(f"- {code} eb_rho Gm segments: " + ", ".join(f"{s} {_f(v, 0)}" for s, v in q["pooled"]["Gm"]["segments"].items()) +
                         "; by event year: " + ", ".join(f"{lab} {_f(v['Gm']['per_100k_customers_out'])}" for lab, v in q["event_year"].items()) +
                         "; by share20 tertile: " + ", ".join(f"{lab} {_f(v['Gm']['per_100k_customers_out'])}" for lab, v in q["share20_tertile"].items()) + ".")
        dr = x.get("drift", {})
        if dr.get("national_by_year"):
            L += ["", "Reporting drift (NFIRS PDR Lite, AID received/none for 311/321; all-incident totals unfiltered): " + "; ".join(
                f"{yy}: 321 {v['n_321'] / 1e6:.2f} M ({100 * v['share_321_of_all']:.1f}% of all), 311 {v['n_311'] / 1e6:.2f} M, "
                f"311/321 {v['ratio_311_to_321']:.3f}" for yy, v in dr["national_by_year"].items()) + ". 2020-2021 not queried (seal)."]
        if dr.get("county_321_year_over_year"):
            L.append("County-level 321 year over year (item-6 counties): " + "; ".join(
                f"{k}: {v['counties_both_reporting']} both reporting, median log change {v['median_log_change']:+.3f}, "
                f"{100 * v['share_abs_change_gt_50pct']:.0f}% change > 50%, started {v['started_reporting']}, stopped "
                f"{v['stopped_reporting']}, total ratio {v['total_ratio']:.3f}" for k, v in dr["county_321_year_over_year"].items()) + ".")
        L.append("")
    x = J["item7_robustness"]
    if x:
        L += ["## Item 7. Robustness (per 100k customers out)", "",
              f"Hurricane events (prespecified NHC list): {x['hurricane_events']}.", "",
              "| outcome | estimator | instrument | full | LOEO range | hurricanes excluded | all TCs excluded | without 1154 | median event (N >= 10k) | RE mean | RE 95% PI |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
        for oc in ("outcome_353", "outcome_321", "outcome_321_311"):
            if oc not in x:
                continue
            for mode in ("event_rho", "eb_rho"):
                for k, r in x[oc][mode].items():
                    re_ = r["random_effects_N_ge_10k"]
                    w1154 = _f(r["without_top_leverage_event_1154"]["per_100k_customers_out"]) if "without_top_leverage_event_1154" in r else "NA"
                    L.append(f"| {oc[8:]} | {mode} | {k} | {_f(r['full']['per_100k'])} | {r['loeo_range_per_100k'][0]:.2f}-"
                             f"{r['loeo_range_per_100k'][1]:.2f} | {_f(r['hurricanes_excluded']['per_100k'])} (n {r['hurricanes_excluded']['n_events']}) | "
                             f"{_f(r['all_tropical_cyclones_excluded']['per_100k'])} | {w1154} | "
                             f"{_f(r['median_event_rate_per_100k_N_ge_10k'])} | {re_['mean_re']:.2f} [{re_['ci95'][0]:.2f}, {re_['ci95'][1]:.2f}] | "
                             f"[{re_['prediction_interval_95'][0]:.2f}, {re_['prediction_interval_95'][1]:.2f}] |")
        L.append("")
    x = J["item8_power"]
    if x:
        b1, b2 = x.get("block_2020_2021", {}), x.get("block_2025", {})
        L += ["## Item 8. Power projections (exposure only for the blocks)", "",
              f"2020-2021: {b1.get('events_pilot_definition')} pilot-definition events, {b1.get('events_with_outage_window')} with an "
              f"eligible DQ-pass outage county, {b1.get('outage_windows')} outage / {b1.get('placebo_windows')} placebo windows, "
              f"customers out {b1.get('customers_out_peak_sum', 0):,.0f}. 2025: {b2.get('events_pilot_definition')} events, "
              f"{b2.get('events_with_outage_window')} with an outage window, {b2.get('outage_windows')} / {b2.get('placebo_windows')} "
              f"windows, customers out {b2.get('customers_out_peak_sum', 0):,.0f}; {b2.get('counties_ge12_353_in_2024_without_allinc_pull')} "
              "counties with >= 12 type-353 in 2024 lack a 2024 all-incident pull (eligibility lower bound).", "",
              "Effects: development estimate / half / development lower bound.", "",
              "| estimand | block | events | resampling width | power (resampling) | design-based width (calibrated) | power (design, calibrated) |",
              "|---|---|---|---|---|---|---|"]
        for key, o in x.get("projections", {}).items():
            sc = o["dev_self_check"]
            L.append(f"| {key} | development (bootstrap width {o['dev_bootstrap_width']:.2f}) | | "
                     f"{sc['stratified_resampling']['projected_width']:.2f} (self-check) | | "
                     f"{sc['design_based']['projected_width']:.2f} uncalibrated (self-check; factor "
                     f"{sc['design_based']['calibration_factor_to_dev_bootstrap']:.2f}) | |")
            for bn in ("block_2020_2021", "block_2025", "combined_2020_2021_2025"):
                if bn not in o:
                    continue
                p = o[bn]
                sr, db = p["stratified_resampling"], p["design_based"]
                f3 = lambda d: " / ".join(f"{d[k]:.2f}" for k in ("dev_estimate", "half_dev", "dev_ci_lower"))  # noqa: E731
                L.append(f"| {key} | {bn} | {p['n_events']} | {sr['projected_width']:.2f} | {f3(sr['power'])} | "
                         f"{db['calibrated_projected_width']:.2f} | {f3(db['calibrated_power'])} |")
        L += ["", x.get("power_note", ""), ""]
    L += ["## Deviations and operational notes", ""] + [f"- {r['text']}" for r in notes["deviations"]] + \
         [f"- Note: {r['text']}" for r in notes["operational_notes"]] + [""]
    with open(os.path.join(OUT, "strengthen-summary.md"), "w") as fh:
        fh.write("\n".join(L) + "\n")
    print("\n".join(L))


# ----------------------------------------------------------------------------------------------- main
STEPS = {"windows": build_windows3, "did": item3, "dense": item4, "ruh": item5, "med": item6, "robust": item7,
         "power": item8, "summary": summary}

if __name__ == "__main__":
    STEPS[sys.argv[1]]()
