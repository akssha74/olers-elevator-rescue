"""V2 CALIBRATION tasks 3 and 5 (no data access): the preregistered selection of the floor F and the interval type from
the placebo-onset null runs of v2_cal_sim.py, power at the selected settings, and the report
derived/confirm-v2/calibration/c1-calibration.{json,md}.

Selection rule (DRAFT research/confirmatory-preregistration-v2.md, 'Set before freezing, by rule'), read in the
validation_hours arm (L out of sample, as for 2019) at each tabulated event count n:
  F: the smallest of 0.01, 0.02, 0.05 whose R1' false-positive rate (share of null replicates with lower 95% bound
     of SR > 1) is <= 6%;
  interval: percentile unless its false-positive rate exceeds 6% and BCa's does not; then BCa.
Applied jointly as written: for F = 0.01, 0.02, 0.05 in turn, the interval rule sets the interval at that F and F is
selected if that interval's rate is <= 6% (reading 'F-first'). The other order (F chosen for the percentile interval;
BCa only if no F qualifies with the percentile interval) is evaluated beside it and any disagreement is reported. The
rule reads the Monte Carlo point estimate of the rate (1,000 replicates). F = 0 is evaluated for disclosure only.

usage: v2_cal_write.py
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_cal_common as V  # noqa: E402
import v2_cal_sim as SIM  # noqa: E402

C = V.C
C1_SIZES = (27, 30, 33, 36)
IVS = ("percentile", "bca")
IVN = {"percentile": "percentile", "bca": "BCa"}


def load_runs():
    runs = {}
    for p in sorted(glob.glob(os.path.join(V.OUT, "runs", "*.json"))):
        r = json.load(open(p))
        runs.setdefault(r["arm"], {})[str(r["events"])] = r
    return runs


def fpr(run, F, iv):
    return run["conds"]["null"][str(F)][iv]["R1_pass"]["rate"]


def interval_at(run, F):
    """Interval rule at floor F: percentile unless its rate > 6% and BCa's is not."""
    p, b = fpr(run, F, "percentile"), fpr(run, F, "bca")
    if p > V.FPR_MAX and b <= V.FPR_MAX:
        return "bca"
    return "percentile"


def select(run):
    f_first = None
    for F in V.FLOOR_CHOICES:
        iv = interval_at(run, F)
        if fpr(run, F, iv) <= V.FPR_MAX:
            f_first = {"F": F, "interval": iv}
            break
    pct_first = next(({"F": F, "interval": "percentile"} for F in V.FLOOR_CHOICES
                      if fpr(run, F, "percentile") <= V.FPR_MAX), None)
    if pct_first is None:
        pct_first = next(({"F": F, "interval": "bca"} for F in V.FLOOR_CHOICES if fpr(run, F, "bca") <= V.FPR_MAX), None)
    iv0 = interval_at(run, 0.0)
    return {"selected": f_first, "selected_other_reading": pct_first,
            "readings_agree": f_first == pct_first,
            "fpr_by_floor": {str(F): {iv: fpr(run, F, iv) for iv in IVS} for F in V.FLOORS},
            "interval_by_floor": {str(F): interval_at(run, F) for F in V.FLOORS},
            "F0_would_pass": bool(fpr(run, 0.0, iv0) <= V.FPR_MAX), "F0_interval": iv0,
            "F0_fpr": fpr(run, 0.0, iv0)}


def at(run, cond, F, iv):
    o = run["conds"][cond][str(F)]
    return o, o[iv]


def pr(q, d=3):
    return f"{q['rate']:.{d}f} ({q['mc_se']:.{d}f})"


def main():
    runs = load_runs()
    d3 = json.load(open(os.path.join(V.OUT, "d3-reproduction.json")))
    mc = json.load(open(os.path.join(V.OUT, "machinery-check.json")))
    meta = json.load(open(os.path.join(SIM.PREP, "meta.json")))
    sizes = sorted({int(n) for a in runs.values() for n in a})
    missing = [(a, n) for a in SIM.ARMS for n in SIM.SIZES if str(n) not in runs.get(a, {})]
    val, main_ = runs["validation_hours"], runs["main"]
    sel = {str(n): select(val[str(n)]) for n in sizes}
    for n, s in sel.items():
        s["main_arm_fpr_by_floor_disclosure"] = {str(F): {iv: fpr(main_[n], F, iv) for iv in IVS} for F in V.FLOORS}
    at_sel = {}
    for n, s in sel.items():
        if s["selected"] is None:
            continue
        F, iv = s["selected"]["F"], s["selected"]["interval"]
        at_sel[n] = {"F": F, "interval": iv}
        for arm, R in runs.items():
            o, q = at(R[n], "null", F, iv)
            at_sel[n][arm] = {"null_SR_mean": o["SR_mean"], "null_SR_mean_mc_se": o["SR_mean_mc_se"],
                              "null_SR_median": o["SR_median"], "null_SR_median_mc_se": o["SR_median_mc_se"],
                              "R1_false_positive": q["R1_pass"], "R2_pass_under_null": q["R2_pass"],
                              "coverage_of_1": q["coverage_of_1"],
                              "power": {c: {"R1": at(R[n], c, F, iv)[1]["R1_pass"], "R2": at(R[n], c, F, iv)[1]["R2_pass"],
                                            "SR_median": at(R[n], c, F, iv)[0]["SR_median"],
                                            "mean_outage_OE_injected_F0": R[n]["conds"][c]["injection"]["mean_outage_OE_injected_F0"]}
                                        for c in SIM.CONDS[1:]}}
    settings = {
        "endpoint": "SR over hours -2..+1 around recorded onset = [sum O_out / sum E_out] / [sum O_pl / sum E_pl], pooled "
                    "over the outage and placebo windows of the sampled events; O = NFIRS 353 (development panel y), E = "
                    "muL (frozen L predictions); usable hours: y and muL finite",
        "floor": "each window's four-hour E -> max(E, F), outage and placebo windows; windows with no usable hour in "
                 "-2..+1 contribute nothing and are not floored",
        "floors": list(V.FLOORS), "floor_choices_rule": list(V.FLOOR_CHOICES),
        "intervals": {"percentile": "2.5th/97.5th percentiles of the 2,000 event-bootstrap SRs (strengthen.ci; "
                                    "non-finite resamples dropped)",
                      "bca": "confirm.bca: bias correction from the share of resamples below SR, acceleration from the "
                             "leave-one-event-out jackknife of SR"},
        "bootstrap_resamples": V.NB, "replicates": 1000, "sizes": list(SIM.SIZES), "arms": list(SIM.ARMS),
        "null": " ".join(SIM.__doc__.split("Injected surge")[0].split("Null (task 2).")[1].split()),
        "arm_definitions": {"main": "pseudo-windows in any non-outage 2022-2024 hour (mostly L's training rows; in-sample)",
                            "validation_hours": "pseudo-windows in non-outage hours of L's held-out weeks or 2024 "
                                                "(outside L's training rows; matches the out-of-sample 2019 block); the "
                                                "arm the selection rule reads"},
        "seeds": {"null_stream": {a: f"SEED + {SIM.D4.SEEDS[a] - V.SEED} + n = {SIM.D4.SEEDS[a]} + n" for a in SIM.ARMS},
                  "SEED": V.SEED, "bootstrap": "per replicate, the A1.8 stream's draw rng.integers(2**31) -> "
                                               "strengthen.boot_weights(n, seed, 2000)",
                  "injection": f"numpy default_rng([{SIM.INJ_SEED}, arm index (main 0, validation_hours 1), n, r])",
                  "median_mc_se": f"1,000 replicate resamples, seed {V.SEED + 9500}"},
        "injection": " ".join(SIM.__doc__.split("Injected surge (task 4), ")[1].split("usage:")[0].split()),
        "x_per_100k": list(SIM.XS),
        "decision_rules": {"R1'": "lower 95% bound of SR > 1", "R2'": "lower 95% bound of SR >= 3"},
        "rates": "over all 1,000 replicates; a non-finite bound counts as the rule failing and as not covering; Monte "
                 "Carlo SE sqrt(p(1 - p) / 1000); SR mean SE sd / sqrt(1000)",
        "selection_rule": " ".join(__doc__.split("Selection rule")[1].split("usage:")[0].split()),
        "data": "development block only: 2022-2024 panel y (row filter on local hours 2022-01-01 .. 2024-12-31), muL, "
                "non-outage and held-out-week masks, the development primary window set (147 events, 1,828 windows). "
                "No 2019 outcome, no B1 or B2 file read; B1/B2 figures quoted from diagnostics.md D3."}
    code = {os.path.basename(p): C.sha(p) for p in sorted(glob.glob(os.path.join(V.HERE, "v2_cal_*.py")))}
    out = {"label": V.LABEL, "status": "complete" if not missing else f"INCOMPLETE: missing {missing}",
           "written_utc": V.now(), "prereg_draft": "research/confirmatory-preregistration-v2.md",
           "prereg_draft_sha256": C.sha(os.path.join(C.STUDY, "research", "confirmatory-preregistration-v2.md")),
           "code_sha256": code, "settings": settings,
           "task1_d3_reproduction": {"reproduces_d3_exactly": d3["reproduces_d3_exactly"],
                                     "SR": d3["comparison"]["ratio_outage_OE_over_placebo_OE"]["new_code"],
                                     "outage_O_over_E": d3["comparison"]["outage_O_over_E"]["new_code"],
                                     "placebo_O_over_E": d3["comparison"]["placebo_O_over_E"]["new_code"],
                                     "bootstrap": d3["bootstrap"],
                                     "dev_SR_by_floor_disclosure_only": d3["dev_SR_by_floor_disclosure_only"],
                                     "source": "derived/confirm-v2/calibration/d3-reproduction.json"},
           "machinery_check": {"shift_levels_and_median_shifts_equal_a18": meta["machinery_matches_a18"],
                               "replicate_stream_equals_d4_a18_n47": mc["stream_reproduces_d4_a18"],
                               "shift0_data_path": mc["shift0_data_path"],
                               "source": "derived/confirm-v2/calibration/machinery-check.json"},
           "selection": sel, "at_selected": at_sel, "runs": runs,
           "reference_magnitudes_descriptive": {
               "source": "diagnostics.md D3, hours -2..+1 (B1 and B2 exploratory, post-unseal)",
               "excess_per_100k_O_minus_E": {"DEV": 1.429, "B1": 0.940, "B2_rule": 1.195},
               "outage_O_over_E": {"DEV": 12.28, "B1": 13.46, "B2_rule": 19.33},
               "SR": {"DEV": 12.59, "B1": 11.03, "B2_rule": 15.68}}}
    out["paragraph"] = paragraph(out, runs)
    out["superseded"] = {"R2' SR >= 3": "replaced before freezing by the absolute rule (reviews/peer-match-pdm-v3.md, "
                                        "'Design flaws' change 2); its calibration is kept below for the record"}
    ab = abs_section()
    if ab is not None:
        out["absolute_R2"] = ab
    cn = c1n_section()
    if cn is not None:
        out["c1_realised_counts"] = cn
    V.dump(out, os.path.join(V.OUT, "c1-calibration.json"))
    open(os.path.join(V.OUT, "c1-calibration.md"), "w").write(md(out, runs) + (abs_md(ab) if ab else "")
                                                               + (c1n_md(cn) if cn else ""))
    print(out["status"])
    print(out["paragraph"])
    if ab:
        print(ab["status"])
        print(ab["paragraph"])
    if cn:
        print(cn["status"])
        for k in ("paragraph_primary", "paragraph_sensitivity"):
            print(cn[k])


C1N = os.path.join(V.OUT, "c1n")
C1N_PRIMARY, C1N_SENS = 26, 19


def _runs_in(d):
    runs = {}
    for p in sorted(glob.glob(os.path.join(d, "runs", "*.json"))):
        r = json.load(open(p))
        runs.setdefault(r["arm"], {})[str(r["events"])] = r
    return runs


def _abs_interval(r, F):
    q = r["conds"]["null"][str(F)]
    p, b = q["percentile"]["lower_gt_0"]["rate"], q["bca"]["lower_gt_0"]["rate"]
    return ("bca" if (p > V.FPR_MAX and b <= V.FPR_MAX) else "percentile"), {"percentile": p, "bca": b}


def _c1n_at(sr, ab, n, F, iv_sr, iv_ab):
    """R1' and absolute R2' figures at one setting, both arms."""
    o = {"F": F, "R1_interval": iv_sr, "R2_interval": iv_ab}
    for arm in SIM.ARMS:
        s, a = sr[arm][n]["conds"], ab[arm][n]["conds"]
        sn, an = s["null"][str(F)], a["null"][str(F)]
        o[arm] = {"null": {"SR_median": sn["SR_median"], "R1_false_positive": sn[iv_sr]["R1_pass"],
                           "coverage_of_SR_1": sn[iv_sr]["coverage_of_1"], "upper_below_1": sn[iv_sr]["upper_below_1"],
                           "A_mean": an["A_mean"], "A_sd": an["A_sd"],
                           "R2_false_positive": an[iv_ab]["lower_ge_0.25"], "A_lower_gt_0": an[iv_ab]["lower_gt_0"],
                           "coverage_of_A_0": an[iv_ab]["coverage_of_target"]},
                  "power": {c: {"R1": s[c][str(F)][iv_sr]["R1_pass"], "SR_median": s[c][str(F)]["SR_median"],
                                "mean_outage_OE_injected_F0": s[c]["injection"]["mean_outage_OE_injected_F0"],
                                "R2": a[c][str(F)][iv_ab]["lower_ge_0.25"], "A_lower_gt_0": a[c][str(F)][iv_ab]["lower_gt_0"],
                                "A_target_mean": a[c][str(F)]["target_mean"], "A_median": a[c][str(F)]["A_median"]}
                            for c in SIM.CONDS[1:]}}
    return o


def c1n_section():
    """Calibration rerun at the realised C1 counts (26 primary, 19 null-record sensitivity), same machinery,
    runs under calibration/c1n/. F and the R1' interval by the preregistered rule at 26; the R2' (absolute) interval
    by its rule at the selected F. The 19-event sensitivity uses the primary's setting; the rule read at 19 is
    reported beside it."""
    sr, ab = _runs_in(C1N), _runs_in(os.path.join(C1N, "abs"))
    if not sr:
        return None
    ns = [str(C1N_PRIMARY), str(C1N_SENS)]
    missing = [(k, a, n) for k, R in (("SR", sr), ("A", ab)) for a in SIM.ARMS for n in ns if n not in R.get(a, {})]
    if missing:
        return {"status": f"INCOMPLETE: missing {missing}"}
    rule = {}
    for n in ns:
        s = select(sr["validation_hours"][n])
        s["main_arm_fpr_by_floor_disclosure"] = {str(F): {iv: fpr(sr["main"][n], F, iv) for iv in IVS} for F in V.FLOORS}
        if s["selected"] is not None:
            iva, fa = _abs_interval(ab["validation_hours"][n], s["selected"]["F"])
            s["R2_interval"], s["R2_interval_fpr_lower_gt_0"] = iva, fa
        s["A_fpr_lower_gt_0_by_floor"] = {str(F): _abs_interval(ab["validation_hours"][n], F)[1] for F in V.FLOORS}
        rule[n] = s
    p = rule[ns[0]]
    if p["selected"] is None:
        return {"status": "complete", "selection": rule, "paragraph_primary": "No floor met the rule at 26 events.",
                "paragraph_sensitivity": ""}
    F, iv = p["selected"]["F"], p["selected"]["interval"]
    at_primary = _c1n_at(sr, ab, ns[0], F, iv, p["R2_interval"])
    sens_primary_setting = _c1n_at(sr, ab, ns[1], F, iv, p["R2_interval"])
    q = rule[ns[1]]
    sens_own = (_c1n_at(sr, ab, ns[1], q["selected"]["F"], q["selected"]["interval"], q["R2_interval"])
                if q["selected"] is not None else None)
    chk = {f"{a}_{n}": ab[a][n]["same_replicates_check"]["identical"] for a in SIM.ARMS for n in ns}
    cn = {"status": "complete",
          "counts": {"primary": C1N_PRIMARY, "null_record_sensitivity": C1N_SENS,
                     "source": "derived/confirm-v2/C1/prep-summary.md"},
          "method": " ".join(c1n_section.__doc__.split()),
          "same_replicates_all_identical": bool(all(chk.values())), "same_replicates": chk,
          "selection": rule, "at_primary_setting": {ns[0]: at_primary, ns[1]: sens_primary_setting},
          "sensitivity_at_own_rule_setting": sens_own,
          "runs_SR": sr, "runs_A": ab, "source": "derived/confirm-v2/calibration/c1n/"}
    cn["paragraph_primary"] = c1n_paragraph(cn, ns[0], primary=True)
    cn["paragraph_sensitivity"] = c1n_paragraph(cn, ns[1], primary=False)
    return cn


def _pc(q):
    return f"{100 * q['rate']:.1f}%"


def c1n_paragraph(cn, n, primary):
    a = cn["at_primary_setting"][n]
    v, m = a["validation_hours"], a["main"]
    F, iv, iva = a["F"], a["R1_interval"], a["R2_interval"]
    s = cn["selection"][n]
    oth = "bca" if iv == "percentile" else "percentile"
    ofp = s["fpr_by_floor"][str(F)][oth]
    pw = v["power"]
    if primary:
        head = (f"Calibration at the realised C1 count ({n} events; development 2022–2024 data only, "
                "`experiments/derived/confirm-v2/calibration/c1-calibration.json`, c1_realised_counts). Same A1.8 "
                "placebo-onset null as above (1,000 replicates × 2,000 event resamples at 26 and 19 events, both arms, "
                "F ∈ {0, 0.01, 0.02, 0.05}, percentile and BCa). By the preregistered rule, read in L's held-out-hours "
                f"arm at {n} events, F = {F:g} with the {IVN[iv]} interval (the other reading of the rule "
                f"{'agrees' if s['readings_agree'] else 'disagrees'}), and the {IVN[iva]} interval for A. ")
    else:
        own = s["selected"]
        head = (f"Null-record sensitivity ({n} events), at the primary's setting (F = {F:g}, {IVN[iv]} for SR, "
                f"{IVN[iva]} for A)"
                + ("; the rule read at 19 events gives the same setting. " if own and own["F"] == F and own["interval"] == iv
                   and s.get("R2_interval") == iva else
                   f"; the rule read at 19 events would give F = {own['F']:g} with the {IVN[own['interval']]} interval "
                   f"(figures in the JSON). " if own else "; at 19 events no floor meets the rule. "))
    return (head +
            f"No-effect replicates, held-out arm: R1′ (lower bound of SR > 1) false-positive rate "
            f"{_pc(v['null']['R1_false_positive'])} (other interval type {100 * ofp:.1f}%; in-sample arm "
            f"{_pc(m['null']['R1_false_positive'])}), the SR interval covers 1 in {_pc(v['null']['coverage_of_SR_1'])} "
            f"(upper bound below 1 in {_pc(v['null']['upper_below_1'])}), median null SR {v['null']['SR_median']:.2f}; "
            f"R2′ (lower bound of A ≥ 0.25 per 100,000) passes in {_pc(v['null']['R2_false_positive'])} (in-sample arm "
            f"{_pc(m['null']['R2_false_positive'])}), the lower bound of A exceeds 0 in "
            f"{_pc(v['null']['A_lower_gt_0'])}, and the A interval covers 0 in {_pc(v['null']['coverage_of_A_0'])}. "
            f"Power (held-out arm, Poisson counts injected into the outage windows in hours −2..+1): R1′ "
            f"{_pc(pw['x0.47']['R1'])}, {_pc(pw['x0.94']['R1'])} and {_pc(pw['x1.43']['R1'])} at x = 0.47, 0.94 (B1's "
            f"excess) and 1.43 per 100,000 customers out (development); R2′ {_pc(pw['x0.47']['R2'])}, "
            f"{_pc(pw['x0.94']['R2'])} and {_pc(pw['x1.43']['R2'])}. The pseudo-events are development events; the "
            "power figures assume C1 windows with development-like expected counts and sizes.")


def c1n_md(cn):
    L = ["", "## Calibration at the realised C1 counts (26 primary, 19 null-record sensitivity)", "",
         f"Status: {cn['status']}."]
    if cn["status"] != "complete":
        return "\n".join(L + [""])
    L += [f"{cn['method']} Same replicates as SR in the A runs: {cn['same_replicates_all_identical']}. Runs: "
          "`c1n/runs`, `c1n/replicates`, `c1n/abs/`; code `v2_cal_sim.py`, `v2_cal_abs.py` (V2CAL_RUN_ROOT = c1n), "
          "ledger `v2_cal_sim_c1n`, `v2_cal_abs_c1n` and one record per arm and size.", "",
          "### Quotable paragraph (C1 primary, 26 events)", "", cn["paragraph_primary"], "",
          "### Quotable paragraph (null-record sensitivity, 19 events)", "", cn["paragraph_sensitivity"], "",
          "### Selection by the preregistered rule (validation_hours arm)", "",
          "| n | R1′ FPR pct / BCa, F = 0.01 | F = 0.02 | F = 0.05 | F = 0 | selected F | SR interval | other reading "
          "agrees | A 'lower > 0' FPR pct / BCa at selected F | A interval |", "|---|---|---|---|---|---|---|---|---|---|"]
    for n, s in cn["selection"].items():
        fb = s["fpr_by_floor"]
        cell = lambda F: f"{fb[str(F)]['percentile']:.3f} / {fb[str(F)]['bca']:.3f}"  # noqa: E731
        se = s["selected"]
        af = s.get("R2_interval_fpr_lower_gt_0")
        afc = f"{af['percentile']:.3f} / {af['bca']:.3f}" if af else "—"
        L.append(f"| {n} | {cell(0.01)} | {cell(0.02)} | {cell(0.05)} | {cell(0.0)} | {se['F'] if se else 'none'} | "
                 f"{IVN[se['interval']] if se else '—'} | {s['readings_agree']} | {afc} | "
                 f"{IVN[s['R2_interval']] if se else '—'} |")
    L += ["", "### At the primary's setting", "",
          "| n | arm | R1′ FPR | coverage of SR = 1 | median null SR | R2′ FPR | A lower > 0 | coverage of A = 0 | "
          "R1′ x=0.47 | R1′ x=0.94 | R1′ x=1.43 | R2′ x=0.47 | R2′ x=0.94 | R2′ x=1.43 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for n, a in cn["at_primary_setting"].items():
        for arm in SIM.ARMS:
            u, p = a[arm]["null"], a[arm]["power"]
            L.append(f"| {n} | {arm} | {pr(u['R1_false_positive'])} | {pr(u['coverage_of_SR_1'])} | {u['SR_median']:.2f} | "
                     f"{pr(u['R2_false_positive'])} | {pr(u['A_lower_gt_0'])} | {pr(u['coverage_of_A_0'])} | "
                     + " | ".join(f"{p[c]['R1']['rate']:.3f}" for c in SIM.CONDS[1:]) + " | "
                     + " | ".join(f"{p[c]['R2']['rate']:.3f}" for c in SIM.CONDS[1:]) + " |")
    L += ["", "### Every setting, no-effect null (R1′ FPR, coverage of 1; R2′ FPR, A lower > 0, coverage of 0)", "",
          "| arm | n | F | interval | R1′ FPR | coverage of 1 | R2′ FPR | A lower > 0 | coverage of A = 0 |",
          "|---|---|---|---|---|---|---|---|---|"]
    for arm in SIM.ARMS:
        for n in (str(C1N_PRIMARY), str(C1N_SENS)):
            for F in V.FLOORS:
                for iv in IVS:
                    q = cn["runs_SR"][arm][n]["conds"]["null"][str(F)][iv]
                    w = cn["runs_A"][arm][n]["conds"]["null"][str(F)][iv]
                    L.append(f"| {arm} | {n} | {F:g} | {IVN[iv]} | {pr(q['R1_pass'])} | {pr(q['coverage_of_1'])} | "
                             f"{pr(w['lower_ge_0.25'])} | {pr(w['lower_gt_0'])} | {pr(w['coverage_of_target'])} |")
    L += ["", "### Every setting, power (R1′ / R2′)", "",
          "| arm | n | F | interval | x=0.47 | x=0.94 | x=1.43 |", "|---|---|---|---|---|---|---|"]
    for arm in SIM.ARMS:
        for n in (str(C1N_PRIMARY), str(C1N_SENS)):
            for F in V.FLOORS:
                for iv in IVS:
                    cells = [f"{cn['runs_SR'][arm][n]['conds'][c][str(F)][iv]['R1_pass']['rate']:.3f} / "
                             f"{cn['runs_A'][arm][n]['conds'][c][str(F)][iv]['lower_ge_0.25']['rate']:.3f}"
                             for c in SIM.CONDS[1:]]
                    L.append(f"| {arm} | {n} | {F:g} | {IVN[iv]} | " + " | ".join(cells) + " |")
    L += ["", "Pseudo-events are development events (A1.8), so the null and power figures carry development window "
          "structure (about 3.5 outage windows per event; E_out ≈ 0.13 per 100,000 customers out over hours −2..+1). "
          "C1 has 62 outage windows over 26 events (2.4 per event) and E_out 3.54 over 2.92 million customers out "
          "(0.12 per 100,000), with 27 of 62 outage windows below E = 0.01 (development: 115 of 508).", ""]
    return "\n".join(L)


ABS = os.path.join(V.OUT, "abs")


def abs_section():
    """Absolute R2' (v2_cal_abs.py): interval by the preregistered logic on 'lower bound of A > 0' in the
    validation_hours arm at F = 0.01, then false-positive rates, coverage and power at that interval."""
    rp = sorted(glob.glob(os.path.join(ABS, "runs", "*.json")))
    if not rp:
        return None
    runs = {}
    for p in rp:
        r = json.load(open(p))
        runs.setdefault(r["arm"], {})[str(r["events"])] = r
    missing = [(a, n) for a in SIM.ARMS for n in SIM.SIZES if str(n) not in runs.get(a, {})]
    dev = json.load(open(os.path.join(ABS, "dev-A.json")))
    F = "0.01"
    sel, at_sel = {}, {}
    for n, r in sorted(runs.get("validation_hours", {}).items(), key=lambda t: int(t[0])):
        q = r["conds"]["null"][F]
        p, b = q["percentile"]["lower_gt_0"]["rate"], q["bca"]["lower_gt_0"]["rate"]
        iv = "bca" if (p > V.FPR_MAX and b <= V.FPR_MAX) else "percentile"
        sel[n] = {"interval": iv, "fpr_lower_gt_0": {"percentile": p, "bca": b},
                  "fpr_ok": bool(q[iv]["lower_gt_0"]["rate"] <= V.FPR_MAX)}
        at_sel[n] = {"interval": iv}
        for arm in SIM.ARMS:
            if n not in runs.get(arm, {}):
                continue
            c = runs[arm][n]["conds"]
            at_sel[n][arm] = {"null": {"A_mean": c["null"][F]["A_mean"], "A_median": c["null"][F]["A_median"],
                                       "A_sd": c["null"][F]["A_sd"],
                                       **{k: c["null"][F][iv][k] for k in ("lower_gt_0", "lower_ge_0.25", "coverage_of_target",
                                                                           "upper_lt_0")}},
                              "power": {cond: {"target_mean": c[cond][F]["target_mean"], "A_median": c[cond][F]["A_median"],
                                               **{k: c[cond][F][iv][k] for k in ("lower_gt_0", "lower_ge_0.25",
                                                                                 "coverage_of_target")}}
                                        for cond in SIM.CONDS[1:]}}
    chk = {f"{a}_{n}": r["same_replicates_check"]["identical"] for a, R in runs.items() for n, r in R.items()}
    ab = {"status": "complete" if not missing else f"INCOMPLETE: missing {missing}",
          "rule": "R2' (absolute): lower 95% bound of A >= 0.25 per 100,000 customers out, A = 1e5 (sum O_out - sum "
                  "E_out rho_pl) / sum N over hours -2..+1, rho_pl = sum O_pl / sum E_pl, F = 0.01, N = outage-window "
                  "peak customers out; also reported: lower bound of A > 0",
          "interval_rule": "percentile unless its false-positive rate for 'lower bound of A > 0' exceeds 6% and BCa's "
                           "does not (validation_hours arm, F = 0.01, per n)",
          "same_replicates_as_sr_calibration": chk, "same_replicates_all_identical": bool(all(chk.values())),
          "development_A": dev["by_floor"], "selection": sel, "at_selected": at_sel, "runs": runs,
          "source": "derived/confirm-v2/calibration/abs/"}
    ab["paragraph"] = abs_paragraph(ab)
    return ab


def abs_paragraph(ab):
    c1 = [str(n) for n in C1_SIZES if str(n) in ab["at_selected"]]
    a = ab["at_selected"]
    ivs = sorted({a[n]["interval"] for n in c1})
    v = lambda n, *k: _get(a[n]["validation_hours"], k)  # noqa: E731
    fp0 = [v(n, "null", "lower_gt_0", "rate") for n in c1]
    fp25 = [v(n, "null", "lower_ge_0.25", "rate") for n in c1]
    cov = [v(n, "null", "coverage_of_target", "rate") for n in c1]
    mfp = [_get(a[n]["main"], ("null", "lower_gt_0", "rate")) for n in c1]
    pw = {x: ([v(n, "power", f"x{x}", "lower_ge_0.25", "rate") for n in c1],
              [v(n, "power", f"x{x}", "lower_gt_0", "rate") for n in c1]) for x in SIM.XS}
    d = ab["development_A"]["0.01"]["A_per_100k"]
    return (
        "R2′ (materiality, absolute; replaces the ratio rule before freezing): the lower 95% bound of the "
        "placebo-adjusted excess A ≥ 0.25 rescues per 100,000 customers out in hours −2..+1, i.e. one excess rescue per "
        "400,000-customer outage in the first four hours. A = 10^5 × (ΣO_out − ΣE_out × ρ_pl) / ΣN, ρ_pl = ΣO_pl / ΣE_pl "
        "over the block's placebo windows, E floored at 0.01 per window, N = outage-window peak customers out. "
        f"Development A = {d['est']:.2f} [{d['ci95_percentile'][0]:.2f}, {d['ci95_percentile'][1]:.2f}] per 100,000 "
        f"(percentile; {10 * d['est']:.1f} per million). Calibration on the same A1.8 placebo-onset null replicates "
        f"as R1′ (1,000 × 2,000 event resamples; ranges over {c1[0]}–{c1[-1]} events): the interval is "
        f"{' / '.join(IVN[i] for i in ivs)} by the rule; A > 0 whenever SR > 1 (finite ratios), so with the percentile "
        "interval 'lower bound of A > 0' is in effect R1′ (same decision in 9,999 of the 10,000 null replicates across "
        "both arms and 27–46 events). In L's held-out-hours arm the lower bound of "
        "A exceeds 0 in "
        f"{rng_(fp0)} and reaches 0.25 in {rng_(fp25)} of no-effect replicates (in-sample arm: > 0 in {rng_(mfp)}), and "
        f"the interval covers 0 in {rng_(cov)}. Power in the held-out arm (Poisson counts injected into the outage "
        f"windows): R2′ {rng_(pw[0.47][0])} at 0.47 per 100,000, {rng_(pw[0.94][0])} at 0.94 (B1's size) and "
        f"{rng_(pw[1.43][0])} at 1.43 (development); lower bound > 0: {rng_(pw[0.47][1])}, {rng_(pw[0.94][1])} and "
        f"{rng_(pw[1.43][1])}. Source: `experiments/derived/confirm-v2/calibration/c1-calibration.json` (absolute_R2).")


def _get(d, ks):
    for k in ks:
        d = d[k]
    return d


def abs_md(ab):
    F = "0.01"
    L = ["", "## Absolute R2′ (added after peer match v3; replaces SR ≥ 3)", "",
         f"Status: {ab['status']}. Rule: {ab['rule']}. Interval rule: {ab['interval_rule']}. Same replicates, bootstrap "
         f"weights and injected counts as the SR calibration above (SR recomputed identically in every replicate: "
         f"{ab['same_replicates_all_identical']}). Code `v2_cal_abs.py`, functions `v2_measures.py`.", "",
         "### Quotable paragraph (absolute R2′)", "", ab["paragraph"], "",
         "### Development A (D3 inputs and bootstrap, seed 20268229)", "",
         "| F | A per 100k | percentile | BCa | ρ_pl |", "|---|---|---|---|---|"]
    for f, v in ab["development_A"].items():
        a = v["A_per_100k"]
        L.append(f"| {float(f):g} | {a['est']:.3f} | [{a['ci95_percentile'][0]:.3f}, {a['ci95_percentile'][1]:.3f}] | "
                 f"[{a['ci95_bca'][0]:.3f}, {a['ci95_bca'][1]:.3f}] | {v['rho_pl']:.3f} |")
    L += ["", "### Interval selection (validation_hours arm, F = 0.01)", "",
          "| n | 'lower > 0' FPR percentile | BCa | interval |", "|---|---|---|---|"]
    for n, s in ab["selection"].items():
        L.append(f"| {n} | {s['fpr_lower_gt_0']['percentile']:.3f} | {s['fpr_lower_gt_0']['bca']:.3f} | {IVN[s['interval']]} |")
    L += ["", "### No-effect null, F = 0.01", "",
          "| arm | n | interval | mean A | median A | sd A | lower > 0 | lower ≥ 0.25 | coverage of 0 | upper < 0 |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for arm in SIM.ARMS:
        for n in sorted(ab["runs"].get(arm, {}), key=int):
            c = ab["runs"][arm][n]["conds"]["null"][F]
            for iv in IVS:
                q = c[iv]
                L.append(f"| {arm} | {n} | {IVN[iv]} | {c['A_mean']:.3f} | {c['A_median']:.3f} | {c['A_sd']:.3f} | "
                         f"{pr(q['lower_gt_0'])} | {pr(q['lower_ge_0.25'])} | {pr(q['coverage_of_target'])} | {pr(q['upper_lt_0'])} |")
    L += ["", "### Power, F = 0.01 (target = injected excess per 100k on the rows used)", "",
          "| arm | n | interval | x | mean target | median A | lower > 0 | lower ≥ 0.25 (R2′) | coverage of target |",
          "|---|---|---|---|---|---|---|---|---|"]
    for arm in SIM.ARMS:
        for n in sorted(ab["runs"].get(arm, {}), key=int):
            for iv in IVS:
                for cond in SIM.CONDS[1:]:
                    c = ab["runs"][arm][n]["conds"][cond][F]
                    q = c[iv]
                    L.append(f"| {arm} | {n} | {IVN[iv]} | {cond[1:]} | {c['target_mean']:.3f} | {c['A_median']:.3f} | "
                             f"{pr(q['lower_gt_0'])} | {pr(q['lower_ge_0.25'])} | {pr(q['coverage_of_target'])} |")
    L += ["", "F = 0 results are in the JSON (`absolute_R2.runs`). Development secondaries: `dev-secondaries.md`; "
          "null-record exclusion: `null-records.json` and `dev-secondaries.md`.", ""]
    return "\n".join(L)


def rng_(vals, d=1, pct=True):
    lo, hi = min(vals), max(vals)
    f = (lambda v: f"{100 * v:.{d}f}") if pct else (lambda v: f"{v:.{d}f}")
    u = "%" if pct else ""
    return f"{f(lo)}{u}" if f(lo) == f(hi) else f"{f(lo)}–{f(hi)}{u}"


def paragraph(out, runs):
    sel, at_sel = out["selection"], out["at_selected"]
    c1 = [str(n) for n in C1_SIZES if str(n) in sel]
    chosen = {n: sel[n]["selected"] for n in c1}
    if any(v is None for v in chosen.values()):
        bad = [n for n, v in chosen.items() if v is None]
        head = (f"No floor in {{0.01, 0.02, 0.05}} met the rule at {', '.join(bad)} events (rates in "
                f"c1-calibration.md); the rule gives no setting there.")
        ok = [n for n in c1 if chosen[n] is not None]
    else:
        ok = c1
        head = ""
    sets = sorted({(chosen[n]["F"], chosen[n]["interval"]) for n in ok})
    val = lambda n, k: at_sel[n]["validation_hours"][k]  # noqa: E731
    fp = [val(n, "R1_false_positive")["rate"] for n in ok]
    cov = [val(n, "coverage_of_1")["rate"] for n in ok]
    r2n = [val(n, "R2_pass_under_null")["rate"] for n in ok]
    med = [val(n, "null_SR_median") for n in ok]
    mfp = [at_sel[n]["main"]["R1_false_positive"]["rate"] for n in ok]
    p94 = [val(n, "power")["x0.94"]["R1"]["rate"] for n in ok]
    q94 = [val(n, "power")["x0.94"]["R2"]["rate"] for n in ok]
    p47 = [val(n, "power")["x0.47"]["R1"]["rate"] for n in ok]
    q47 = [val(n, "power")["x0.47"]["R2"]["rate"] for n in ok]
    oe94 = [val(n, "power")["x0.94"]["mean_outage_OE_injected_F0"] for n in ok]
    oe143 = [val(n, "power")["x1.43"]["mean_outage_OE_injected_F0"] for n in ok]
    p143 = [val(n, "power")["x1.43"]["R2"]["rate"] for n in ok]
    ivs = {n: chosen[n]["interval"] for n in ok}
    Fs = {n: str(chosen[n]["F"]) for n in ok}
    up1 = [runs["validation_hours"][n]["conds"]["null"][Fs[n]][ivs[n]]["upper_below_1"]["rate"] for n in ok]
    other = {n: "bca" if ivs[n] == "percentile" else "percentile" for n in ok}
    ofp = [runs["validation_hours"][n]["conds"]["null"][Fs[n]][other[n]]["R1_pass"]["rate"] for n in ok]
    f0 = [sel[n]["F0_would_pass"] for n in c1]
    setting = "; ".join(f"F = {F:g} with the {IVN[iv]} interval" for F, iv in sets)
    ns = ", ".join(ok)
    all_n = [n for n in sel if sel[n]["selected"] is not None]
    same_all = len({(sel[n]["selected"]["F"], sel[n]["selected"]["interval"]) for n in all_n}) == 1 and len(all_n) == len(sel)
    txt = (
        "Calibration (development 2022–2024 data only; `experiments/derived/confirm-v2/calibration/c1-calibration.json`). "
        "The new SR code reproduces D3's development surge ratio exactly (12.59 [8.83, 18.12], percentile, 2,000 event "
        "resamples). No-effect null: Amendment A1.8's placebo-onset replicates (each development event moved by whole "
        "days to non-outage hours, its outage and placebo windows together; true SR = 1), 1,000 replicates × 2,000 "
        "event-bootstrap resamples at 27, 30, 33, 36 and 46 events, with pseudo-onsets either in L's held-out hours (the "
        "arm matching the out-of-sample 2019 block, which the rule reads) or in L's in-sample hours. "
        + (head + " " if head else "")
        + f"By the rule, the setting at {ns} events is {setting}. At that setting, in the held-out arm, R1′'s "
        f"false-positive rate is {rng_(fp)} (Monte Carlo SE ≤ {100 * max(val(n, 'R1_false_positive')['mc_se'] for n in ok):.1f} "
        f"points; the other interval type gives {rng_(ofp)}), the interval covers SR = 1 in {rng_(cov)} of "
        f"replicates (the misses are mostly upper bounds below 1, {rng_(up1)}), R2′ passes in "
        f"{'none' if max(r2n) == 0 else rng_(r2n)} of the null replicates, and the median null SR is "
        f"{rng_(med, 2, False)}; in the in-sample arm R1′'s false-positive rate is {rng_(mfp)}. "
        f"F = 0 would {'also meet' if all(f0) else 'not meet' if not any(f0) else 'meet at some sizes only'} the 6% bound. "
        f"Power (held-out arm, same replicates and bootstrap weights) with Poisson counts injected into the outage "
        f"windows in hours −2..+1: at 0.94 excess rescues per 100,000 customers out (B1's D3 excess; mean outage O/E "
        f"{rng_(oe94, 1, False)} on these windows) R1′ {rng_(p94)}, R2′ {rng_(q94)}; at 0.47 per 100,000 (half of B1) "
        f"R1′ {rng_(p47)}, R2′ {rng_(q47)}; at 1.43 per 100,000 (development; mean outage O/E {rng_(oe143, 1, False)}, "
        f"B1's 13.5 in O/E terms) R2′ {rng_(p143)}."
        + (" The setting is the same at every tabulated size from 27 to 46 events, so it applies to any realised C1 "
           "count in that range." if same_all else
           " The setting differs between tabulated sizes; at an untabulated realised count the calibration is rerun at "
           "that count before freezing."))
    return txt


def md(out, runs):
    s, d3 = out["settings"], out["task1_d3_reproduction"]
    L = ["# C1 calibration of the v2 decision rules (development data only)", "",
         f"*{V.LABEL}.* Written {out['written_utc']}; status: {out['status']}. JSON twin: `c1-calibration.json`. "
         "Code: `experiments/code/v2_cal_{common,d3,sim,write}.py`. Per-replicate results: `replicates/<arm>_n<n>.npz`; "
         "per-run summaries: `runs/<arm>_n<n>.json`. Each run has a `v2_cal_*` record in `experiments/run-ledger.jsonl`.", "",
         "## Quotable paragraph for the frozen preregistration", "",
         "The R2′ ratio rule (SR ≥ 3) in this paragraph and in the tables below is superseded by the absolute R2′ "
         "(section at the end); F, the R1′ interval and the R1′ calibration are unchanged.", "", out["paragraph"], "",
         "## Settings", "",
         f"- **Endpoint**: {s['endpoint']}.",
         f"- **Floor**: {s['floor']}; F ∈ {{{', '.join(f'{F:g}' for F in V.FLOORS)}}} (the rule chooses among "
         f"{{{', '.join(f'{F:g}' for F in V.FLOOR_CHOICES)}}}; F = 0 for disclosure).",
         f"- **Intervals**: percentile — {s['intervals']['percentile']}; BCa — {s['intervals']['bca']}.",
         f"- **Null (no effect)**: {s['null']}",
         f"- **Arms**: main — {s['arm_definitions']['main']}; validation_hours — {s['arm_definitions']['validation_hours']}.",
         f"- **Replicates**: 1,000 per arm and size; sizes {', '.join(map(str, SIM.SIZES))} events; 2,000 event-bootstrap "
         "resamples per replicate.",
         f"- **Seeds**: null stream main {s['seeds']['null_stream']['main']}, validation_hours "
         f"{s['seeds']['null_stream']['validation_hours']} (SEED = {V.SEED}; A1.8's and D4's seeds); bootstrap: "
         f"{s['seeds']['bootstrap']}; injection: {s['seeds']['injection']}; MC SE of medians: {s['seeds']['median_mc_se']}.",
         f"- **Injected surge (power)**: {s['injection']}",
         f"- **Rates**: {s['rates']}.",
         f"- **Selection rule**: {s['selection_rule']}",
         f"- **Data**: {s['data']}", "",
         "## Task 1: D3 reproduction", "",
         f"New code, F = 0, D3's inputs and bootstrap (seed {d3['bootstrap']['seed']}, 2,000 event resamples, percentile): "
         f"reproduces D3 exactly (every figure equal to full double precision): **{d3['reproduces_d3_exactly']}**.", "",
         "| quantity | new code | D3 |", "|---|---|---|",
         f"| outage O/E | {d3['outage_O_over_E']['est']:.2f} [{d3['outage_O_over_E']['ci95'][0]:.2f}, {d3['outage_O_over_E']['ci95'][1]:.2f}] | 12.28 [9.89, 15.52] |",
         f"| placebo O/E | {d3['placebo_O_over_E']['est']:.2f} [{d3['placebo_O_over_E']['ci95'][0]:.2f}, {d3['placebo_O_over_E']['ci95'][1]:.2f}] | 0.98 [0.74, 1.28] |",
         f"| SR | {d3['SR']['est']:.2f} [{d3['SR']['ci95'][0]:.2f}, {d3['SR']['ci95'][1]:.2f}] | 12.59 [8.83, 18.12] |", "",
         "Development SR by floor (actual development onsets; disclosure only, does not enter the rule):", "",
         "| F | SR | percentile | BCa | outage windows floored | placebo windows floored |", "|---|---|---|---|---|---|"]
    for F, v in d3["dev_SR_by_floor_disclosure_only"].items():
        L.append(f"| {float(F):g} | {v['SR']:.2f} | [{v['ci95_percentile'][0]:.2f}, {v['ci95_percentile'][1]:.2f}] | "
                 f"[{v['ci95_bca'][0]:.2f}, {v['ci95_bca'][1]:.2f}] | {v['windows_floored_outage']} of 508 | "
                 f"{v['windows_floored_placebo']} of 1320 |")
    mc = out["machinery_check"]
    L += ["", "Machinery checks: per-arm shift levels and median eligible shifts equal A1.8's: "
          f"{mc['shift_levels_and_median_shifts_equal_a18']}; the replicate stream reproduces D4's saved replicates "
          f"(primary estimate and pre-trend Wald P, first 5 replicates at 47 events, both arms, bit for bit): "
          f"{mc['replicate_stream_equals_d4_a18_n47']}. Shift-0 data path (panel y and muL at the real onsets, usable "
          f"hours needing only y and muL finite): SR {mc['shift0_data_path']['SR']:.3f} vs D3 "
          f"{mc['shift0_data_path']['d3_SR']:.3f} (outage O {mc['shift0_data_path']['totals_O_E_Opl_Epl'][0]:.0f} vs 466: "
          "D3's matrices also need T and G finite).", ""]
    L += ["## Task 2: no-effect calibration", "",
          "R1′ = false-positive rate (lower bound > 1); R2′ = rate of lower bound ≥ 3; coverage of SR = 1. Monte Carlo "
          "SE in parentheses.", ""]
    for arm in SIM.ARMS:
        for iv in IVS:
            L += [f"### {arm} arm, {IVN[iv]} interval", "",
                  "| n | F | mean null SR | median null SR | R1′ false-positive | R2′ pass | coverage of 1 | upper < 1 | mean width |",
                  "|---|---|---|---|---|---|---|---|---|"]
            for n in sorted(runs[arm], key=int):
                for F in V.FLOORS:
                    o = runs[arm][n]["conds"]["null"][str(F)]
                    q = o[iv]
                    L.append(f"| {n} | {F:g} | {o['SR_mean']:.3f} ({o['SR_mean_mc_se']:.3f}) | {o['SR_median']:.3f} "
                             f"({o['SR_median_mc_se']:.3f}) | {pr(q['R1_pass'])} | {pr(q['R2_pass'])} | "
                             f"{pr(q['coverage_of_1'])} | {pr(q['upper_below_1'])} | {q['mean_width']:.2f} |")
            L.append("")
    L += ["## Task 3: selection by the preregistered rule (validation_hours arm)", "",
          "| n | R1′ FPR pct / BCa, F = 0.01 | F = 0.02 | F = 0.05 | selected F | interval | other reading agrees | "
          "F = 0 (pct / BCa) | F = 0 would pass | main-arm FPR at selected |", "|---|---|---|---|---|---|---|---|---|---|"]
    for n, sl in out["selection"].items():
        fb = sl["fpr_by_floor"]
        cell = lambda F: f"{fb[str(F)]['percentile']:.3f} / {fb[str(F)]['bca']:.3f}"  # noqa: E731
        se = sl["selected"]
        mfs = (f"{sl['main_arm_fpr_by_floor_disclosure'][str(se['F'])][se['interval']]:.3f}" if se else "—")
        L.append(f"| {n} | {cell(0.01)} | {cell(0.02)} | {cell(0.05)} | {se['F'] if se else 'none qualifies'} | "
                 f"{IVN[se['interval']] if se else '—'} | {sl['readings_agree']} | {cell(0.0)} | {sl['F0_would_pass']} | {mfs} |")
    L += ["", "The rule reads the Monte Carlo point estimate; at 1,000 replicates the SE of a 6% rate is 0.75 points.", ""]
    L += ["## Task 4: power at the selected settings", "",
          "Injected surge in outage windows, hours −2..+1, x per 100,000 customers out. 'Injected O/E' = mean over "
          "replicates of (O_out + injected) / E_out at F = 0 (the development null outage O/E is about 1).", "",
          "| n | F | interval | arm | x | injected O/E | median SR | R1′ power | R2′ power |", "|---|---|---|---|---|---|---|---|---|"]
    for n, a in out["at_selected"].items():
        for arm in SIM.ARMS:
            for c in SIM.CONDS[1:]:
                p = a[arm]["power"][c]
                L.append(f"| {n} | {a['F']:g} | {IVN[a['interval']]} | {arm} | {c[1:]} | {p['mean_outage_OE_injected_F0']:.1f} | "
                         f"{p['SR_median']:.2f} | {pr(p['R1'])} | {pr(p['R2'])} |")
    L += ["", "Reference magnitudes (diagnostics.md D3, hours −2..+1; B1/B2 exploratory, post-unseal): excess per 100k "
          "(O − E) DEV 1.429, B1 0.940, B2 1.195; outage O/E DEV 12.28, B1 13.46, B2 19.33. On the development "
          "pseudo-windows an injection of 0.94 per 100k (B1's per-100k excess) gives a mean outage O/E of about 9, "
          "below B1's 13.46, because B1's windows had fewer expected rescues per customer out (E_out 13.45 over about "
          "17.8 million customers out vs 37.94 over 30.0 million in development); B1's 13.5 in O/E terms corresponds to "
          "about 1.43 per 100k here. The draft's phrase 'B1, 13.5 outage O/E' should say which of the two scales the "
          "power statement uses.", "",
          "## Task 4: power, every setting", ""]
    for arm in SIM.ARMS:
        L += [f"### {arm} arm", "", "| n | F | interval | R1′ x=0.47 | R2′ x=0.47 | R1′ x=0.94 | R2′ x=0.94 | R1′ x=1.43 | R2′ x=1.43 |",
              "|---|---|---|---|---|---|---|---|---|"]
        for n in sorted(runs[arm], key=int):
            for F in V.FLOORS:
                for iv in IVS:
                    cells = []
                    for c in SIM.CONDS[1:]:
                        q = runs[arm][n]["conds"][c][str(F)][iv]
                        cells += [f"{q['R1_pass']['rate']:.3f}", f"{q['R2_pass']['rate']:.3f}"]
                    L.append(f"| {n} | {F:g} | {IVN[iv]} | " + " | ".join(cells) + " |")
        L.append("")
    L += ["Monte Carlo SE of a power p is sqrt(p(1 − p)/1000) ≤ 0.016.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    main()
