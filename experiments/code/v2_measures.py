"""Primary, secondary and consequence measures of the v2 preregistration (onset surge), written to be called unchanged
by the confirmation runner on C1 and computed on development by v2_cal_secondaries.py.

Inputs (the runner's native format, confirm.load_windows / strengthen.window_values):
  ws  window table, one row per window: event_id, role ('O' outage county, 'P' placebo county), ci, t0 (county row and
      local-hour index of onset in the hourly arrays), hod (local hour of the window's onset), peak_out (peak customers
      out, k = 0..72; D3's per-100k denominator), onset_utc.
  X   excess matrix O - E, Sx expected matrix E, both (n_windows, 97) over k = -24..+72 (strengthen.KS), NaN = unusable.
      Observed = X + Sx, summed in post_unseal_diag_d3.py's order (v2_cal_common.event_sums).
  W   (B, n_events) event-bootstrap weights over the events of ws in sorted event_id order (strengthen.boot_weights).
  F   per-window floor on a four-hour expected count (selected 0.01), applied only to four-hour (-2..+1) sums.

Pooled quantities: sums over windows and events; bootstrap recomputes every sum (and the placebo ratio) under each
weight vector; intervals are percentile (strengthen.ci) unless a function says otherwise.
  SR  = [sum O_out / sum E_out] / [sum O_pl / sum E_pl]
  A   = 1e5 * (sum O_out - sum E_out * rho_pl) / sum N, rho_pl = sum O_pl / sum E_pl, N = outage-window peak_out
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_cal_common as V  # noqa: E402

S, C, D = V.S, V.C, V.D
ONSET = (-2, -1, 0, 1)
DAY_HOURS = tuple(range(7, 22))


def kidx(ks):
    return np.array([int(np.where(S.KS == k)[0][0]) for k in ks])


def events(ws):
    isO = (ws.role == "O").values
    ev = np.array(sorted(ws.event_id[isO].unique()))
    return ev, np.searchsorted(ev, ws.event_id.values), isO


def window_matrices(ws, y, mu, shift=0):
    """X, Sx for the windows of ws from hourly arrays y (observed) and mu (expected) with every onset moved by `shift`
    hours; usable hours need y and mu finite."""
    t0 = ws.t0.values + shift
    Y, M = S.wmat(y, ws.ci.values, t0), S.wmat(mu, ws.ci.values, t0)
    ok = np.isfinite(Y) & np.isfinite(M)
    return np.where(ok, Y - M, np.nan), np.where(ok, M, np.nan)


def sums(ws, X, Sx, ks=ONSET, F=0.0, mask=None):
    """Per-event sums over hours ks (outage observed oo, expected eo; placebo op, ep; customers out N), windows limited
    to `mask`; four-hour E floored at F per window."""
    ev, ei, isO = events(ws)
    k = kidx(ks)
    Xk, Sk = X[:, k], Sx[:, k]
    if mask is not None:
        Xk, Sk = np.where(mask[:, None], Xk, np.nan), np.where(mask[:, None], Sk, np.nan)
    es = V.event_sums(Xk, Sk, ei, isO, len(ev))
    eo, ep = V.floored(es, ei, isO, len(ev), F)
    m = isO if mask is None else isO & mask
    N = np.bincount(ei[m], np.nan_to_num(ws.peak_out.values[m]), len(ev))
    return {"oo": es["oo"], "eo": eo, "op": es["op"], "ep": ep, "N": N, "ev": ev}


def _tot(W, v):
    return np.ones(len(v)) @ v, W @ v


def abs_stats(s, W, bca=True):
    """A = 1e5 (sum O_out - sum E_out rho_pl) / sum N with percentile and BCa (jackknife) intervals."""
    oo, eo, op, ep, N = s["oo"], s["eo"], s["op"], s["ep"], s["N"]
    (o, ob), (e, eb), (po, pob), (pe, peb), (n, nb) = (_tot(W, v) for v in (oo, eo, op, ep, N))
    with np.errstate(divide="ignore", invalid="ignore"):
        est = 1e5 * (o - e * (po / pe)) / n
        boot = 1e5 * (ob - eb * (pob / peb)) / nb
        jack = 1e5 * ((o - oo) - (e - eo) * ((po - op) / (pe - ep))) / (n - N)
    iv = C.bca(est, boot, jack)[0] if bca else [None, None]
    nan = lambda v: np.nan if v is None else float(v)  # noqa: E731
    return {"est": float(est), "boot": boot, "pct": [nan(v) for v in S.ci(boot)], "bca": [nan(v) for v in iv],
            "rho_pl": float(po / pe), "nonfinite_boot": int((~np.isfinite(boot)).sum())}


def sr_stats(s, W, bca=True):
    return V.sr_stats(s["oo"], s["eo"], s["op"], s["ep"], W, bca)


def _pk(est, boot):
    return {"est": float(est), "ci95": S.ci(boot)}


def sr_and_abs(ws, X, Sx, W, F, mask=None, ks=ONSET):
    s = sums(ws, X, Sx, ks, F, mask)
    a, r = abs_stats(s, W), sr_stats(s, W)
    o, e, po, pe = r["totals"]
    return {"SR": {"est": r["est"], "ci95": r["pct"], "ci95_bca": r["bca"]},
            "A_per_100k": {"est": a["est"], "ci95": a["pct"], "ci95_bca": a["bca"]},
            "outage_O": o, "outage_E": e, "placebo_O": po, "placebo_E": pe, "customers_out": float(s["N"].sum()),
            "events_with_outage_window": int((s["N"] > 0).sum()) if mask is not None else int(len(s["ev"]))}


# ------------------------------------------------------------------------------------------------ (a) placebo in time
def placebo_in_time(ws, X7, Sx7, W, F, mask=None):
    """SR over hours -2..+1 for the same outage and placebo windows with onset moved 7 days (168 h) earlier (X7, Sx7
    from window_matrices(ws, y, mu, -168)); target 1."""
    return sr_and_abs(ws, X7, Sx7, W, F, mask)


# ------------------------------------------------------------------------------------------------ (b) day versus night
def day_night(ws, X, Sx, W, F):
    """SR and A for windows whose own onset local hour is 07:00-21:59 (day) versus 22:00-06:59 (night), outage and
    placebo windows classified alike; plus the day / night SR ratio."""
    day = np.isin(ws.hod.values, DAY_HOURS)
    out = {}
    bs = {}
    for tag, m in (("day", day), ("night", ~day)):
        s = sums(ws, X, Sx, ONSET, F, m)
        r = sr_stats(s, W, bca=False)
        a = abs_stats(s, W, bca=False)
        out[tag] = {"SR": {"est": r["est"], "ci95": r["pct"]}, "A_per_100k": {"est": a["est"], "ci95": a["pct"]},
                    "outage_windows": int(((ws.role == "O").values & m).sum()),
                    "placebo_windows": int(((ws.role == "P").values & m).sum()),
                    "outage_O": r["totals"][0], "outage_E": r["totals"][1]}
        bs[tag] = (r["est"], r["boot"])
    with np.errstate(divide="ignore", invalid="ignore"):
        out["SR_day_over_night"] = _pk(np.divide(bs["day"][0], bs["night"][0]), bs["day"][1] / bs["night"][1])
    out["definition"] = "day = window onset local hour 7..21, night = 22..6 (strengthen 'hod')"
    return out


# ------------------------------------------------------------------------------------------------ (c) dose-response
def tertile_cuts(values):
    q1, q2 = np.quantile(np.asarray(values, float), [1 / 3, 2 / 3])
    return {"q33": float(q1), "q67": float(q2)}


def tertile_of(v, cuts):
    v = np.asarray(v, float)
    return np.where(v <= cuts["q33"], 0, np.where(v <= cuts["q67"], 1, 2))


def dose_response(ws, X, Sx, W, F, cuts):
    """SR and A by tertile of outage-window peak customers out (cuts fixed from development); every placebo window
    of the block forms the placebo ratio of each tertile."""
    isO = (ws.role == "O").values
    t = tertile_of(np.nan_to_num(ws.peak_out.values), cuts)
    out, bs = {"cuts_peak_customers_out": cuts}, {}
    for j, tag in enumerate(("T1_low", "T2_mid", "T3_high")):
        m = (~isO) | (isO & (t == j))
        s = sums(ws, X, Sx, ONSET, F, m)
        r, a = sr_stats(s, W, bca=False), abs_stats(s, W, bca=False)
        out[tag] = {"outage_windows": int((isO & (t == j)).sum()), "SR": {"est": r["est"], "ci95": r["pct"]},
                    "A_per_100k": {"est": a["est"], "ci95": a["pct"]}, "outage_O": r["totals"][0],
                    "outage_E": r["totals"][1], "customers_out": float(s["N"].sum())}
        bs[tag] = (r, a)
    with np.errstate(divide="ignore", invalid="ignore"):
        out["SR_T3_over_T1"] = _pk(np.divide(bs["T3_high"][0]["est"], bs["T1_low"][0]["est"]),
                                   bs["T3_high"][0]["boot"] / bs["T1_low"][0]["boot"])
        out["A_T3_minus_T1"] = _pk(bs["T3_high"][1]["est"] - bs["T1_low"][1]["est"],
                                   bs["T3_high"][1]["boot"] - bs["T1_low"][1]["boot"])
    return out


# ------------------------------------------------------------------------------------------------ (d) duration
def duration(ws, X, Sx, W, hours=range(-6, 13)):
    """Per hour k: pooled outage O/E, placebo O/E, placebo-adjusted excess (O_out - E_out * rho_pl,k) and its rate per
    100k customers out; the first hour k >= 0 whose outage O/E interval contains that hour's placebo O/E, and the
    first k >= 0 from which every later hour to the last one does. No floor (single hours)."""
    rows, inc = [], []
    for k in hours:
        s = sums(ws, X, Sx, (k,), 0.0)
        (o, ob), (e, eb), (po, pob), (pe, peb), (n, nb) = (_tot(W, s[v]) for v in ("oo", "eo", "op", "ep", "N"))
        with np.errstate(divide="ignore", invalid="ignore"):
            oe, pl = _pk(o / e, ob / eb), _pk(po / pe, pob / peb)
            ex = _pk(o - e * po / pe, ob - eb * pob / peb)
            rate = _pk(1e5 * (o - e * po / pe) / n, 1e5 * (ob - eb * pob / peb) / nb)
        c = oe["ci95"][0] <= pl["est"] <= oe["ci95"][1]
        rows.append({"k": int(k), "outage_O": float(o), "outage_E": float(e), "outage_O_over_E": oe,
                     "placebo_O_over_E": pl, "excess": ex, "excess_per_100k": rate, "outage_ci_contains_placebo": bool(c)})
        inc.append((int(k), bool(c)))
    post = [(k, c) for k, c in inc if k >= 0]
    first = next((k for k, c in post if c), None)
    stay = next((k for i, (k, _) in enumerate(post) if all(c for _, c in post[i:])), None)
    return {"hours": rows, "first_hour_ge0_outage_ci_contains_placebo": first,
            "first_hour_ge0_from_which_all_later_contain": stay}


# ------------------------------------------------------------------------------------------------ (e) share in onset
def onset_share(ws, X, Sx, W, F, whole=tuple(range(-6, 73))):
    """Share of the pooled placebo-adjusted excess over hours -6..+72 (no floor) that falls in hours -2..+1 (floor F),
    each with its own pooled placebo ratio."""
    a, b = sums(ws, X, Sx, ONSET, F), sums(ws, X, Sx, whole, 0.0)
    (o, ob), (e, eb), (po, pob), (pe, peb) = (_tot(W, a[v]) for v in ("oo", "eo", "op", "ep"))
    (O, Ob), (E, Eb), (PO, POb), (PE, PEb) = (_tot(W, b[v]) for v in ("oo", "eo", "op", "ep"))
    num, numb = o - e * po / pe, ob - eb * pob / peb
    den, denb = O - E * PO / PE, Ob - Eb * POb / PEb
    with np.errstate(divide="ignore", invalid="ignore"):
        return {"excess_-2_+1": _pk(num, numb), "excess_-6_+72": _pk(den, denb), "share": _pk(num / den, numb / denb),
                "raw_excess_-2_+1_O_minus_E": float(o - e), "raw_excess_-6_+72_O_minus_E": float(O - E)}


# ------------------------------------------------------------------------------------------------ (f) per-event excess
def wquantile(v, W, q):
    """Inverse-CDF quantile of v under each weight row of W (smallest value whose cumulative weight share >= q)."""
    o = np.argsort(v, kind="stable")
    cw = np.cumsum(W[:, o], 1)
    j = (cw >= q * cw[:, -1:] - 1e-12).argmax(1)
    return v[o][j]


def per_event_excess(ws, X, Sx, W, F, size_cuts):
    """Per-event excess in hours -2..+1: O_e - E_e * rho_pl (block pooled placebo ratio, recomputed per resample),
    summarised by weighted quantiles and shares, overall and by tertile of event size (sum of outage-window peak
    customers out; cuts fixed from development)."""
    s = sums(ws, X, Sx, ONSET, F)
    one = np.ones((1, len(s["oo"])))
    rho, rhob = (one @ s["op"]) / (one @ s["ep"]), (W @ s["op"]) / (W @ s["ep"])

    def summ(sel):
        x0 = s["oo"][sel] - s["eo"][sel] * rho[0]
        xb = s["oo"][sel][None, :] - s["eo"][sel][None, :] * rhob[:, None]
        w1, Wb = one[:, sel], W[:, sel]
        out = {"events": int(sel.sum())}
        for tag, q in (("median", 0.5), ("q25", 0.25), ("q75", 0.75), ("q90", 0.9)):
            b = np.array([wquantile(xb[i], Wb[i:i + 1], q)[0] for i in range(len(Wb))])
            out[tag] = _pk(wquantile(x0, w1, q)[0], b)
        for tag, c in (("share_ge_1", 1.0), ("share_ge_5", 5.0)):
            with np.errstate(divide="ignore", invalid="ignore"):
                out[tag] = _pk((x0 >= c).mean(), ((xb >= c) * Wb).sum(1) / Wb.sum(1))
        out["total"] = float(x0.sum())
        return out

    t = tertile_of(s["N"], size_cuts)
    res = {"all": summ(np.ones(len(t), bool)), "size_cuts_event_customers_out": size_cuts}
    for j, tag in enumerate(("T1_small", "T2_mid", "T3_large")):
        res[tag] = summ(t == j)
    return res


# ------------------------------------------------------------------------------------------------ (g) any rescue
def p_any_rescue(ws, X, Sx, W, min_customers=1e5, ks=tuple(range(0, 6))):
    """Events with >= min_customers summed outage-window peak customers out: share with at least one observed rescue
    in the outage counties in hours 0..+5, against the mean Poisson probability 1 - exp(-E_e) under L (and under
    E_e * rho_pl, placebo-adjusted). Bootstrap over the qualifying events (their columns of W)."""
    s = sums(ws, X, Sx, ks, 0.0)
    sel = s["N"] >= min_customers
    Wb = W[:, sel]
    one = np.ones(sel.sum())
    any_ = (s["oo"][sel] > 0.5).astype(float)
    p0, p0r = 1 - np.exp(-s["eo"][sel]), None
    rho, rhob = s["op"].sum() / s["ep"].sum(), (W @ s["op"]) / (W @ s["ep"])
    p0r = 1 - np.exp(-s["eo"][sel] * rho)
    p0rb = 1 - np.exp(-s["eo"][sel][None, :] * rhob[:, None])
    den = Wb.sum(1)
    return {"events": int(sel.sum()), "min_customers_out": min_customers, "hours": list(ks),
            "observed_share_ge1": _pk(any_ @ one / sel.sum(), (Wb @ any_) / den),
            "expected_under_E": _pk(p0.mean(), (Wb @ p0) / den),
            "expected_under_E_times_rho_pl": _pk(p0r.mean(), (Wb * p0rb).sum(1) / den)}


# ------------------------------------------------------------------------------------------------ (h) multiple of a day
def multiple_of_day(ws, X, Sx, W, F):
    """Onset-window (-2..+1) outage-county observed rescues, and placebo-adjusted excess, as a multiple of the same
    counties' expected count over the 24 hours before onset (sum of E over k = -24..-1, i.e. the preceding local day
    through onset). No floor on the 24-hour sum."""
    a, d = sums(ws, X, Sx, ONSET, F), sums(ws, X, Sx, tuple(range(-24, 0)), 0.0)
    (o, ob), (e, eb), (po, pob), (pe, peb) = (_tot(W, a[v]) for v in ("oo", "eo", "op", "ep"))
    E24, E24b = _tot(W, d["eo"])
    with np.errstate(divide="ignore", invalid="ignore"):
        return {"expected_24h_before": float(E24), "onset_observed": float(o),
                "observed_over_expected_day": _pk(o / E24, ob / E24b),
                "excess_over_expected_day": _pk((o - e * po / pe) / E24, (ob - eb * pob / peb) / E24b),
                "definition": "denominator = sum of E over k = -24..-1 in the outage-county windows"}


def drop_windows(ws, X, Sx, keep):
    """Keep the windows in `keep`, then drop events left without an outage window (and their placebo windows)."""
    k = np.asarray(keep, bool)
    evO = set(ws.event_id[k & (ws.role == "O").values])
    k &= ws.event_id.isin(evO).values
    return ws[k].reset_index(drop=True), X[k], Sx[k]
