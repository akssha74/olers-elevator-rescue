"""V2 CALIBRATION task 1 (development only): reproduce D3's development surge ratio over hours -2..+1 with the new SR
code (v2_cal_common, F = 0) on D3's inputs (the dry-run primary window set and its L excess / expected matrices,
post_unseal_diag_common.load_block('DEV')), D3's bootstrap (2,000 event resamples, seed SEED + 7300 + 0, percentile)
and D3's customers-out denominator (strengthen.exposure_sums: peak customers out of the outage windows). Every
figure is compared with experiments/derived/post-unseal/diagnostics.json section D3 for exact equality. Also, for
disclosure only, the development SR at each floor F with percentile and BCa intervals.

usage: v2_cal_d3.py   -> derived/confirm-v2/calibration/d3-reproduction.json
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_cal_common as V  # noqa: E402

D, C, S = V.D, V.C, V.S


def main():
    ws, XL, SL = D.load_block("DEV")
    isO = (ws.role == "O").values
    ev = np.array(sorted(ws.event_id[isO].unique()))
    ei = np.searchsorted(ev, ws.event_id.values)
    E = len(ev)
    seed = V.SEED + 7300 + 0
    W = S.boot_weights(E, seed, V.NB)
    k4 = D.kidx(list(V.K4))
    es = V.event_sums(XL[:, k4], SL[:, k4], ei, isO, E)
    N = S.exposure_sums(ws, ev, np.zeros(len(ws), int), 1)[0][:, 0]
    st = V.sr_stats(es["oo"], es["eo"], es["op"], es["ep"], W)
    o, e, po, pe = st["totals"]
    with np.errstate(divide="ignore", invalid="ignore"):
        mine = {"outage_observed": o, "outage_expected_L": e,
                "outage_O_over_E": {"est": o / e, "ci95": S.ci((W @ es["oo"]) / (W @ es["eo"]))},
                "placebo_observed": po, "placebo_expected_L": pe,
                "placebo_O_over_E": {"est": po / pe, "ci95": S.ci((W @ es["op"]) / (W @ es["ep"]))},
                "ratio_outage_OE_over_placebo_OE": {"est": st["est"], "ci95": st["pct"]},
                "excess_per_100k_O_minus_E": {"est": 1e5 * (o - e) / float(N.sum()),
                                              "ci95": S.ci(1e5 * (W @ es["oo"] - W @ es["eo"]) / (W @ N))}}
    ref_all = json.load(open(D.DIAG_JSON))["sections"]["D3"]["blocks"]["DEV"]
    ref = ref_all["windows"]["-2..+1"]
    comp, exact = {}, True
    for k, v in mine.items():
        r = ref[k]
        if isinstance(v, dict):
            a, b = [v["est"], *v["ci95"]], [r["est"], *r["ci95"]]
        else:
            a, b = [v], [r]
        eq = all(float(x) == float(y) for x, y in zip(a, b))
        exact &= eq
        comp[k] = {"new_code": v, "d3": r, "exact": bool(eq), "max_abs_diff": float(max(abs(float(x) - float(y)) for x, y in zip(a, b)))}
    floors = {}
    for F in V.FLOORS:
        eo, ep = V.floored(es, ei, isO, E, F)
        s = V.sr_stats(es["oo"], eo, es["op"], ep, W)
        nfo, nfp = V.n_floored(es, isO, F)
        floors[str(F)] = {"SR": s["est"], "ci95_percentile": s["pct"], "ci95_bca": s["bca"],
                          "outage_expected_floored": s["totals"][1], "placebo_expected_floored": s["totals"][3],
                          "windows_floored_outage": nfo, "windows_floored_placebo": nfp}
    out = {"label": V.LABEL, "task": "1: reproduce D3 (development, hours -2..+1, F = 0)", "written_utc": V.now(),
           "method": " ".join(__doc__.split("usage:")[0].split()),
           "inputs": {"windows": C.rel(D.BLOCKS["DEV"]["prefix"] + ".parquet"),
                      "matrices": C.rel(D.BLOCKS["DEV"]["prefix"] + ".npz"),
                      "d3_reference": C.rel(D.DIAG_JSON) + " sections.D3.blocks.DEV.windows['-2..+1']"},
           "events": int(E), "windows_outage": int(isO.sum()), "windows_placebo": int((~isO).sum()),
           "windows_without_usable_hour_-2_+1": int((~es["has"]).sum()),
           "customers_out_peak_sum": float(N.sum()), "d3_customers_out_peak_sum": ref_all["customers_out_peak_sum"],
           "bootstrap": {"resamples": V.NB, "seed": seed, "seed_rule": "SEED + 7300 + block index (DEV = 0), as D3",
                         "d3_seed": ref_all["bootstrap"]["seed"], "nonfinite_resamples": st["nonfinite_boot"]},
           "reproduces_d3_exactly": bool(exact and float(N.sum()) == ref_all["customers_out_peak_sum"]
                                         and seed == ref_all["bootstrap"]["seed"]),
           "comparison": comp,
           "dev_SR_by_floor_disclosure_only": floors,
           "window_four_hour_E_quantiles": {
               role: {str(q): float(np.quantile(es["Ew"][m & es["has"]], q)) for q in (0.1, 0.25, 0.5, 0.75, 0.9)}
               for role, m in (("outage", isO), ("placebo", ~isO))}}
    V.dump(out, os.path.join(V.OUT, "d3-reproduction.json"))
    print("reproduces D3 exactly:", out["reproduces_d3_exactly"])
    for k, v in comp.items():
        print(k, v["exact"], v["max_abs_diff"], v["new_code"])
    for F, v in floors.items():
        print("F", F, v)


if __name__ == "__main__":
    main()
