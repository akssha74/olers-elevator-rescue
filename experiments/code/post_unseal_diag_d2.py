"""EXPLORATORY, post-unseal; cannot change the verdict. D2: drivers of B1's pre-onset (-24..-7 h) excess.

(1) Per-event contributions to the pre-period excess of the frozen profile (event_rho, L; the Wald test's input);
    the frozen joint Wald p after dropping the top contributors and after dropping each event once (bootstrap weights
    redrawn with the frozen seed SEED + 300 for the reduced event set).
(2) Staggered exposure: EAGLE-I customers out (exposure panel, local hours) in each outage county's hours -24..-7
    before its recorded onset (onset = first hour >= max(5,000; 10% of customers) sustained >= 4 h), and the county's
    onset lag behind its event's start; pre-period observed / L-expected 353 split by these classes.
(3) NWS warnings (VTEC W) active in each outage county during its hours -24..-7.
DEV and B2 (rule) are computed the same way for comparison. No NFIRS query.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import post_unseal_diag_common as D  # noqa: E402

C, S = D.C, D.S
BLOCKS = ("B1", "DEV", "B2_rule")
PRE = np.arange(-24, -6)
iPre = S.SEGN.index("pre")


def wald(ws, XL, SL, mode="event_rho"):
    E = ws[ws.role == "O"].event_id.nunique()
    W = S.boot_weights(E, D.SEED + 300)
    full, boot, _, _ = S.profile_fit(ws, {"L": XL}, {"L": SL}, W, mode=mode)
    pt = S.pretrend(full, boot, 0)
    return {"joint_wald_p": pt["joint_wald_p"], "chi2_18": pt["joint_wald_chi2_18"], "sum_-24_-7": pt["sum_-24_-7"]["est"],
            "sum_ci95": pt["sum_-24_-7"]["ci95"], "pass": pt["pass"], "n_events": int(E)}


def drop(ws, XL, SL, evs):
    k = ~ws.event_id.isin(evs).values
    return ws[k].reset_index(drop=True), XL[k], SL[k]


def exposure_classes(b, ws, XL, SL, wt, start):
    """Per outage window: pre-period EAGLE-I exposure, onset lag, pre warnings, pre observed and expected 353."""
    O = ws[ws.role == "O"].copy()
    ix = O.index.values
    ex = D.exposure_windows(b, O, PRE)
    out, frac = ex["out"], ex["frac"]
    with np.errstate(invalid="ignore", divide="ignore"):
        cust = np.nanmax(np.where(frac > 0, out / frac, np.nan), 1)
    cust = np.where(np.isfinite(cust), cust, O.fips.map(C.mcc()).values)
    thr = np.maximum(5000.0, 0.10 * cust)
    kp = D.kidx(PRE)
    Y = (XL[ix] + SL[ix])[:, kp]
    M = SL[ix][:, kp]
    O["pre_obs"] = np.nansum(Y, 1)
    O["pre_exp"] = np.nansum(M, 1)
    O["pre_max_out"] = np.nanmax(np.nan_to_num(out, nan=0.0), 1)
    O["pre_max_frac"] = np.nanmax(np.nan_to_num(frac, nan=0.0), 1)
    O["pre_hours_frac_ge_1pct"] = (np.nan_to_num(frac) >= 0.01).sum(1)
    O["pre_any_ge_0.5pct"] = O.pre_max_frac >= 0.005
    O["pre_any_ge_1pct"] = O.pre_max_frac >= 0.01
    O["pre_any_ge_episode_threshold"] = (np.nan_to_num(out) >= thr[:, None]).any(1)
    O["onset_lag_h"] = [(pd.Timestamp(o) - pd.Timestamp(start[int(e)])) / pd.Timedelta(hours=1)
                        for o, e in zip(O.onset_utc, O.event_id)]
    O["lag_gt_7h"] = O.onset_lag_h > 7
    wp = []
    for r in O.itertuples():
        on = pd.Timestamp(r.onset_utc)
        wp.append(",".join(D.active_warnings(wt, int(r.fips), on - pd.Timedelta(hours=24), on - pd.Timedelta(hours=7))))
    O["pre_warnings"] = wp
    O["pre_warned"] = O.pre_warnings != ""
    return O


def split(O, col):
    out = {}
    for v, g in O.groupby(col):
        e = float(g.pre_exp.sum())
        out[str(bool(v))] = {"windows": int(len(g)), "events": int(g.event_id.nunique()), "pre_observed": float(g.pre_obs.sum()),
                             "pre_expected_L": e, "pre_O_over_E": float(g.pre_obs.sum() / e) if e > 0 else None,
                             "pre_excess_O_minus_E": float(g.pre_obs.sum() - e)}
    return out


def block_d2(b, wt):
    ws, XL, SL = D.load_block(b)
    chk, W = D.check_reproduces(b, ws, XL, SL)
    f = D.fit(ws, XL, SL, W)
    ev = f["ev_ids"]
    x3 = D.item3(b)
    start = {int(d["event_id"]): d["start_utc"] for d in x3["per_event"]}
    meta = {int(d["event_id"]): {k: d[k] for k in ("start_utc", "states", "max_peak", "n_outage_counties", "n_placebo_counties")}
            for d in x3["per_event"]}
    base = wald(ws, XL, SL)
    frozen_pt = x3["event_rho"]["pretrend"]["L"]
    tau_pre = f["evt"][:, 0, iPre, 0]
    xo_pre, mo_pre = f["XO"][:, 0, iPre, 0], f["MO"][:, 0, iPre, 0]
    xp_pre, mp_pre = f["XP"][:, iPre, 0], f["MP"][:, iPre, 0]
    tot = float(tau_pre.sum())
    order = np.argsort(-tau_pre)
    res = {"block": b, "desc": D.BLOCKS[b]["desc"], "reproduces_frozen_primary": chk["exact"],
           "frozen_pretrend": {"joint_wald_p": frozen_pt["joint_wald_p"], "sum_-24_-7": frozen_pt["sum_-24_-7"]},
           "recomputed_pretrend": base, "pre_total_excess_event_rho": tot,
           "pre_total_observed": float((xo_pre + mo_pre).sum()), "pre_total_expected_L": float(mo_pre.sum()),
           "placebo_pre_O_over_E": float((xp_pre + mp_pre).sum() / mp_pre.sum()) if mp_pre.sum() > 0 else None}
    top = []
    for i in order[:8]:
        e = int(ev[i])
        top.append({"event_id": e, **meta.get(e, {}), "pre_tau": float(tau_pre[i]), "share_of_block_pre_excess": float(tau_pre[i] / tot),
                    "pre_outage_observed": float(xo_pre[i] + mo_pre[i]), "pre_outage_expected_L": float(mo_pre[i]),
                    "pre_placebo_observed": float(xp_pre[i] + mp_pre[i]), "pre_placebo_expected_L": float(mp_pre[i]),
                    "pre_rho_pooled_fallback": bool(not mp_pre[i] > 0)})
    res["top_pre_contributors"] = top
    cs = np.cumsum(np.sort(tau_pre)[::-1])
    res["events_to_reach_share"] = {str(p): int(np.searchsorted(cs, p * tot) + 1) for p in (0.5, 0.8, 1.0)}
    res["n_events_positive_pre_tau"] = int((tau_pre > 0).sum())
    if b == "B1":
        drops = {}
        for k in (1, 3, 5):
            evs = [int(ev[i]) for i in order[:k]]
            drops[f"drop_top_{k}"] = {"events": evs, **wald(*drop(ws, XL, SL, evs))}
        loeo = []
        for i, e in enumerate(ev):
            r = wald(*drop(ws, XL, SL, [int(e)]))
            loeo.append((int(e), r["joint_wald_p"], r["sum_-24_-7"]))
        loeo.sort(key=lambda t: -t[1])
        drops["loeo_wald_p"] = {"max": loeo[0][1], "max_dropped_event": loeo[0][0], "median": float(np.median([t[1] for t in loeo])),
                                "n_events_whose_removal_gives_p_ge_0.05": int(sum(t[1] >= 0.05 for t in loeo)),
                                "top5": [{"event_id": e, "joint_wald_p": p, "sum_-24_-7": s} for e, p, s in loeo[:5]]}
        res["wald_after_dropping"] = drops
        full, boot, XOh, MOh = S.profile_fit(ws, {"L": XL}, {"L": SL}, W)
        kp = D.kidx(PRE)
        res["pre_profile_by_hour"] = {int(k): {"delta": float(full[j, 0]), "ci95": S.ci(boot[:, j, 0]),
                                               "delta_without_top_event": float(full[j, 0] - (XOh[order[0], j, 0] -
                                                                                MOh[order[0], j, 0] * (f["XP"][order[0], iPre, 0] / f["MP"][order[0], iPre, 0]
                                                                                                       if f["MP"][order[0], iPre, 0] > 0 else
                                                                                                       f["XP"][:, iPre, 0].sum() / f["MP"][:, iPre, 0].sum())))}
                                      for k, j in zip(PRE, kp)}
    # mechanism: pre excess = sum(O - E) - sum(E * rho); rho = -1 when the event's placebo counties saw no 353 in pre
    pool_pre = float(xp_pre.sum() / mp_pre.sum()) if mp_pre.sum() > 0 else 0.0
    fb = ~(mp_pre > 0)
    rho = np.where(fb, pool_pre, xp_pre / np.where(mp_pre > 0, mp_pre, 1.0))
    zero = (~fb) & (xp_pre + mp_pre == 0)
    res["mechanism"] = {
        "outage_O_minus_E": float(xo_pre.sum()),
        "minus_E_times_rho_total": float(-(mo_pre * rho).sum()),
        "minus_E_times_rho_events_placebo_zero_rho_-1": {"events": int(zero.sum()), "term": float(-(mo_pre * rho)[zero].sum())},
        "minus_E_times_rho_events_placebo_nonzero": {"events": int(((~fb) & ~zero).sum()), "term": float(-(mo_pre * rho)[(~fb) & ~zero].sum())},
        "minus_E_times_rho_events_pooled_fallback": {"events": int(fb.sum()), "term": float(-(mo_pre * rho)[fb].sum())},
        "note": "for an event whose placebo windows record 0 rescues in a segment, rho = -1 and the event's excess in that "
                "segment equals its observed count (the whole L expectation is removed)"}
    O = exposure_classes(b, ws, XL, SL, wt, start)
    alt = {m: wald(ws, XL, SL, mode=m) for m in ("eb_rho", "pooled_rho")}
    for thr_col in ("pre_any_ge_1pct", "pre_any_ge_0.5pct", "lag_gt_7h"):
        bad = set(O.index[O[thr_col]])
        k = np.array([i not in bad for i in ws.index])
        k &= ws.event_id.isin(ws[k & (ws.role == "O").values].event_id).values
        wk = ws[k].reset_index(drop=True)
        alt[f"event_rho_without_outage_windows_{thr_col}"] = {"windows_removed": len(bad), **wald(wk, XL[k], SL[k])}
    res["wald_variants_exploratory"] = alt
    topids = {d["event_id"] for d in top[:5]}
    O["top5_pre_contributor"] = O.event_id.isin(topids)
    res["exposure"] = {
        "windows": int(len(O)),
        "share_pre_any_frac_ge_0.5pct": float(O["pre_any_ge_0.5pct"].mean()),
        "share_pre_any_frac_ge_1pct": float(O["pre_any_ge_1pct"].mean()),
        "share_pre_any_ge_episode_threshold": float(O["pre_any_ge_episode_threshold"].mean()),
        "share_onset_lag_gt_7h": float(O.lag_gt_7h.mean()),
        "median_onset_lag_h": float(O.onset_lag_h.median()),
        "share_pre_warned": float(O.pre_warned.mean()),
        "by_pre_any_frac_ge_1pct": split(O, "pre_any_ge_1pct"),
        "by_onset_lag_gt_7h": split(O, "lag_gt_7h"),
        "by_pre_warned": split(O, "pre_warned"),
        "by_top5_pre_contributor": split(O, "top5_pre_contributor"),
        "top5_contributor_windows": {
            "share_pre_any_frac_ge_1pct": float(O[O.top5_pre_contributor]["pre_any_ge_1pct"].mean()),
            "share_onset_lag_gt_7h": float(O[O.top5_pre_contributor].lag_gt_7h.mean()),
            "share_pre_warned": float(O[O.top5_pre_contributor].pre_warned.mean()),
            "pre_warning_phenomena": pd.Series([p for s in O[O.top5_pre_contributor].pre_warnings for p in s.split(",") if p])
            .value_counts().to_dict()},
        "pre_warning_phenomena_all_windows": pd.Series([p for s in O.pre_warnings for p in s.split(",") if p]).value_counts().to_dict()}
    per_ev = O.groupby("event_id").agg(pre_obs=("pre_obs", "sum"), pre_exp=("pre_exp", "sum"),
                                       max_pre_frac=("pre_max_frac", "max"), max_pre_out=("pre_max_out", "max"),
                                       share_windows_pre_ge_1pct=("pre_any_ge_1pct", "mean"),
                                       share_windows_lag_gt_7h=("lag_gt_7h", "mean"),
                                       share_windows_pre_warned=("pre_warned", "mean"),
                                       pre_warnings=("pre_warnings", lambda s: ",".join(sorted({p for x in s for p in x.split(",") if p}))))
    for d in top:
        r = per_ev.loc[d["event_id"]]
        d.update(max_pre_fraction_out=float(r.max_pre_frac), max_pre_customers_out=float(r.max_pre_out),
                 share_windows_pre_frac_ge_1pct=float(r.share_windows_pre_ge_1pct),
                 share_windows_onset_lag_gt_7h=float(r.share_windows_lag_gt_7h),
                 share_windows_pre_warned=float(r.share_windows_pre_warned), pre_warnings=r.pre_warnings)
    return res


def md(out):
    b1 = out["blocks"]["B1"]
    L = ["## D2. B1 pre-onset (−24..−7 h) excess: drivers, staggered exposure, warnings", "", f"*{D.LABEL}.*", "",
         f"B1 frozen pre-trend: joint Wald p {b1['frozen_pretrend']['joint_wald_p']:.3g}, pre-period excess (event_rho, L) "
         f"{b1['pre_total_excess_event_rho']:.2f} (recomputed from the saved matrices: p {b1['recomputed_pretrend']['joint_wald_p']:.3g}, "
         f"sum {b1['recomputed_pretrend']['sum_-24_-7']:.2f}); outage O/E in −24..−7: {b1['pre_total_observed']:.0f}/"
         f"{b1['pre_total_expected_L']:.2f}; placebo O/E {D.f2(b1['placebo_pre_O_over_E'])}. "
         f"{b1['n_events_positive_pre_tau']} of 90 events have a positive pre excess; the top "
         f"{b1['events_to_reach_share']['0.5']} events give 50% of it and {b1['events_to_reach_share']['1.0']} give 100%.", "",
         "**Top contributors (B1)**", "",
         "| event | start (UTC) | states | pre tau | share | outage O/E pre | placebo O/E pre | max pre fraction out | "
         "windows pre ≥ 1% out | windows onset lag > 7 h | windows warned pre | pre warnings |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for d in b1["top_pre_contributors"][:8]:
        L.append(f"| {d['event_id']} | {d['start_utc'][:16]} | {d['states']} | {d['pre_tau']:.2f} | {d['share_of_block_pre_excess']:.2f} | "
                 f"{d['pre_outage_observed']:.0f}/{d['pre_outage_expected_L']:.2f} | {d['pre_placebo_observed']:.0f}/"
                 f"{d['pre_placebo_expected_L']:.2f}{'*' if d['pre_rho_pooled_fallback'] else ''} | {d['max_pre_fraction_out']:.3f} | "
                 f"{d['share_windows_pre_frac_ge_1pct']:.2f} | {d['share_windows_onset_lag_gt_7h']:.2f} | "
                 f"{d['share_windows_pre_warned']:.2f} | {d['pre_warnings'] or 'none'} |")
    wd = b1["wald_after_dropping"]
    L += ["", "(* no placebo county: pooled pre rho.)", "",
          "**Frozen Wald test after removing events (B1; bootstrap redrawn, seed SEED + 300)**: " + "; ".join(
              f"drop top {k.split('_')[-1]} ({', '.join(map(str, v['events']))}): p {v['joint_wald_p']:.3g}, pre sum "
              f"{v['sum_-24_-7']:.2f}" for k, v in wd.items() if k.startswith("drop_top"))
          + f". Leave-one-event-out: max p {wd['loeo_wald_p']['max']:.3g} (drop {wd['loeo_wald_p']['max_dropped_event']}), "
            f"median {wd['loeo_wald_p']['median']:.3g}; events whose single removal gives p ≥ 0.05: "
            f"{wd['loeo_wald_p']['n_events_whose_removal_gives_p_ge_0.05']}.", "",
          "**Staggered exposure and warnings (outage windows; pre = hours −24..−7 before the county's recorded onset)**", "",
          "| block | windows | any pre hour ≥ 0.5% out | ≥ 1% out | ≥ episode threshold | onset lag behind event start > 7 h "
          "(median lag h) | warned in pre | pre O/E, windows ≥ 1% out vs not | pre O/E, lag > 7 h vs not | pre O/E, warned vs not |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for b in BLOCKS:
        x = out["blocks"][b]["exposure"]

        def oe(k):
            s = x[k]
            return f"{D.f2(s.get('True', {}).get('pre_O_over_E'))} vs {D.f2(s.get('False', {}).get('pre_O_over_E'))}"
        L.append(f"| {b} | {x['windows']} | {x['share_pre_any_frac_ge_0.5pct']:.2f} | {x['share_pre_any_frac_ge_1pct']:.2f} | "
                 f"{x['share_pre_any_ge_episode_threshold']:.2f} | {x['share_onset_lag_gt_7h']:.2f} ({x['median_onset_lag_h']:.0f}) | "
                 f"{x['share_pre_warned']:.2f} | {oe('by_pre_any_frac_ge_1pct')} | {oe('by_onset_lag_gt_7h')} | {oe('by_pre_warned')} |")
    L += ["", "**Mechanism of the event_rho pre excess** (sum over events of O − E, minus E × rho; rho = −1 when the "
              "event's placebo counties record no 353 in the segment, so the event's excess equals its observed count):", "",
          "| block | O − E (outage) | −E×rho, placebo zero (events) | −E×rho, placebo non-zero (events) | −E×rho, no placebo (events) | event_rho pre excess |",
          "|---|---|---|---|---|---|"]
    for b in BLOCKS:
        r = out["blocks"][b]
        m = r["mechanism"]
        z, nz, fb = (m["minus_E_times_rho_events_placebo_zero_rho_-1"], m["minus_E_times_rho_events_placebo_nonzero"],
                     m["minus_E_times_rho_events_pooled_fallback"])
        L.append(f"| {b} | {m['outage_O_minus_E']:.2f} | {z['term']:.2f} ({z['events']}) | {nz['term']:.2f} ({nz['events']}) | "
                 f"{fb['term']:.2f} ({fb['events']}) | {r['pre_total_excess_event_rho']:.2f} |")
    L += ["", "**Frozen Wald test, exploratory variants** (p; pre sum):", "",
          "| block | frozen (event_rho) | eb_rho | pooled_rho | event_rho, outage windows with pre ≥ 1% out removed | "
          "… ≥ 0.5% removed | … onset lag > 7 h removed |", "|---|---|---|---|---|---|---|"]
    for b in BLOCKS:
        r = out["blocks"][b]
        v = r["wald_variants_exploratory"]
        cell = lambda q: f"{q['joint_wald_p']:.3g}; {q['sum_-24_-7']:.2f}"  # noqa: E731
        L.append(f"| {b} | {cell(r['recomputed_pretrend'])} | {cell(v['eb_rho'])} | {cell(v['pooled_rho'])} | "
                 f"{cell(v['event_rho_without_outage_windows_pre_any_ge_1pct'])} ({v['event_rho_without_outage_windows_pre_any_ge_1pct']['windows_removed']} windows) | "
                 f"{cell(v['event_rho_without_outage_windows_pre_any_ge_0.5pct'])} ({v['event_rho_without_outage_windows_pre_any_ge_0.5pct']['windows_removed']}) | "
                 f"{cell(v['event_rho_without_outage_windows_lag_gt_7h'])} ({v['event_rho_without_outage_windows_lag_gt_7h']['windows_removed']}) |")
    x = b1["exposure"]
    t5 = x["by_top5_pre_contributor"]
    L += ["", f"B1 top-5 pre contributors' windows: {t5['True']['windows']} windows, pre O/E {D.f2(t5['True']['pre_O_over_E'])} "
              f"(excess {t5['True']['pre_excess_O_minus_E']:.1f}); other windows pre O/E {D.f2(t5['False']['pre_O_over_E'])} "
              f"(excess {t5['False']['pre_excess_O_minus_E']:.1f}). Their pre-period warnings: "
              f"{x['top5_contributor_windows']['pre_warning_phenomena']}.", ""]
    return "\n".join(L)


def main():
    wt = D.warnings_table()
    out = {"question": "D2: B1 pre-onset (-24..-7 h) excess drivers; sub-threshold EAGLE-I exposure before onset; warnings",
           "method": " ".join(__doc__.split()), "blocks": {}}
    for b in BLOCKS:
        out["blocks"][b] = block_d2(b, wt)
        print(b, "done", flush=True)
    D.write_section("D2", out, md(out))


if __name__ == "__main__":
    main()
