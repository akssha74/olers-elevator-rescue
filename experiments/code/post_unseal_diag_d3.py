"""EXPLORATORY, post-unseal; cannot change the verdict. D3: onset-surge description (development, B1, B2).

For hours -2..+1 and 0..+5 relative to each outage county's recorded onset: observed and L-expected NFIRS 353 in the
outage counties, their ratio, the placebo counties' ratio in the same hours, the ratio of the two, excess per 100,000
customers out (unadjusted O - E and the frozen event_rho profile, whose placebo ratio is the segment's), and the surge
relative to the block's own -24..-7 h per-hour level (per-hour excess ratio; level-shift-adjusted excess; O/E ratio
over the pre-period O/E). 95% intervals: 2,000 event-bootstrap resamples (percentile; seed SEED + 7300 + block index),
the same weights for every quantity of a block. No NFIRS query.
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import post_unseal_diag_common as D  # noqa: E402

C, S = D.C, D.S
BLOCKS = ("DEV", "B1", "B2_rule", "B2_norule")
WINS = {"-2..+1": list(range(-2, 2)), "0..+5": list(range(0, 6))}
PRE = list(range(-24, -6))


def pk(v, b):
    return {"est": float(v), "ci95": S.ci(b)}


def block_d3(bi, b):
    ws, XL, SL = D.load_block(b)
    chk, _ = D.check_reproduces(b, ws, XL, SL)
    ev, XO, MO, XP, MP = D.hourly_arrays(ws, XL, SL)
    E = len(ev)
    W = S.boot_weights(E, D.SEED + 7300 + bi, D.NB)
    f = D.fit(ws, XL, SL, W[:1])
    N = f["N"][:, 0]
    full, boot, _, _ = S.profile_fit(ws, {"L": XL}, {"L": SL}, W)
    dl, db = full[:, 0], boot[:, :, 0]
    ones = np.ones((1, E))

    def sums(A, ks):
        a = A[:, D.kidx(ks)].sum(1)
        return float(ones[0] @ a), W @ a

    WN, N0 = W @ N, float(N.sum())
    kp = D.kidx(PRE)
    Opre, Opre_b = sums(XO + MO, PRE)
    Epre, Epre_b = sums(MO, PRE)
    dpre, dpre_b = float(dl[kp].sum()), db[:, kp].sum(1)
    res = {"block": b, "desc": D.BLOCKS[b]["desc"], "reproduces_frozen_primary": chk["exact"], "events": int(E),
           "customers_out_peak_sum": N0, "bootstrap": {"resamples": D.NB, "seed": D.SEED + 7300 + bi, "type": "event, percentile"},
           "pre_-24_-7": {"observed": Opre, "expected_L": Epre, "O_over_E": pk(Opre / Epre, Opre_b / Epre_b),
                          "excess_per_hour_O_minus_E": pk((Opre - Epre) / 18, (Opre_b - Epre_b) / 18),
                          "profile_excess_per_hour": pk(dpre / 18, dpre_b / 18)},
           "windows": {}}
    for tag, ks in WINS.items():
        h = len(ks)
        o, ob = sums(XO + MO, ks)
        e, eb = sums(MO, ks)
        po, pob = sums(XP + MP, ks)
        pe, peb = sums(MP, ks)
        ki = D.kidx(ks)
        d, dbs = float(dl[ki].sum()), db[:, ki].sum(1)
        with np.errstate(divide="ignore", invalid="ignore"):
            r = {"hours": ks, "outage_observed": o, "outage_expected_L": e,
                 "outage_O_over_E": pk(o / e, ob / eb),
                 "placebo_observed": po, "placebo_expected_L": pe,
                 "placebo_O_over_E": pk(po / pe, pob / peb),
                 "ratio_outage_OE_over_placebo_OE": pk((o / e) / (po / pe), (ob / eb) / (pob / peb)),
                 "excess_per_100k_O_minus_E": pk(1e5 * (o - e) / N0, 1e5 * (ob - eb) / WN),
                 "excess_per_100k_event_rho_profile": pk(1e5 * d / N0, 1e5 * dbs / WN),
                 "relative_to_pre": {
                     "per_hour_excess_over_pre_per_hour_excess_O_minus_E": pk(((o - e) / h) / ((Opre - Epre) / 18),
                                                                              ((ob - eb) / h) / ((Opre_b - Epre_b) / 18)),
                     "level_shift_adjusted_excess_per_100k_O_minus_E": pk(1e5 * ((o - e) - h * (Opre - Epre) / 18) / N0,
                                                                          1e5 * ((ob - eb) - h * (Opre_b - Epre_b) / 18) / WN),
                     "level_shift_adjusted_excess_per_100k_event_rho_profile": pk(1e5 * (d - h * dpre / 18) / N0,
                                                                                  1e5 * (dbs - h * dpre_b / 18) / WN),
                     "OE_over_pre_OE": pk((o / e) / (Opre / Epre), (ob / eb) / (Opre_b / Epre_b))}}
        res["windows"][tag] = r
    return res


def md(out):
    L = ["## D3. Onset surge (hours −2..+1 and 0..+5) in development, B1 and B2", "", f"*{D.LABEL}.*", "",
         "Outage and placebo windows of each block's primary set; O = observed NFIRS 353, E = L-expected. "
         "95% intervals: 2,000 event-bootstrap resamples (percentile). \"Profile\" = the frozen event_rho hourly profile "
         "(placebo ratio of the segment: lead for −2..−1, h0_23 for 0..+5). Relative to pre: the block's own −24..−7 h "
         "per-hour level.", ""]
    for tag in WINS:
        L += [f"### Hours {tag}", "",
              "| block | events | outage O / E | outage O/E | placebo O / E | placebo O/E | outage ÷ placebo O/E | "
              "excess /100k (O − E) | excess /100k (profile) | per-hour excess ÷ pre per-hour | level-shift-adj. /100k (O − E) | "
              "level-shift-adj. /100k (profile) | O/E ÷ pre O/E |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        for b in BLOCKS:
            r = out["blocks"][b]
            w = r["windows"][tag]
            rp = w["relative_to_pre"]

            def c(q, d=2):
                return f"{D.f2(q['est'], d)} {D.fci(q['ci95'], d)}"
            L.append(f"| {b} | {r['events']} | {w['outage_observed']:.0f} / {w['outage_expected_L']:.2f} | {c(w['outage_O_over_E'])} | "
                     f"{w['placebo_observed']:.0f} / {w['placebo_expected_L']:.2f} | {c(w['placebo_O_over_E'])} | "
                     f"{c(w['ratio_outage_OE_over_placebo_OE'])} | {c(w['excess_per_100k_O_minus_E'], 3)} | "
                     f"{c(w['excess_per_100k_event_rho_profile'], 3)} | {c(rp['per_hour_excess_over_pre_per_hour_excess_O_minus_E'], 1)} | "
                     f"{c(rp['level_shift_adjusted_excess_per_100k_O_minus_E'], 3)} | "
                     f"{c(rp['level_shift_adjusted_excess_per_100k_event_rho_profile'], 3)} | {c(rp['OE_over_pre_OE'])} |")
        L.append("")
    L += ["Pre-period (−24..−7 h) reference per block: " + "; ".join(
        f"{b} O/E {out['blocks'][b]['pre_-24_-7']['O_over_E']['est']:.2f} {D.fci(out['blocks'][b]['pre_-24_-7']['O_over_E']['ci95'])}, "
        f"O − E per hour {out['blocks'][b]['pre_-24_-7']['excess_per_hour_O_minus_E']['est']:.3f}" for b in BLOCKS) + ".", ""]
    return "\n".join(L)


def main():
    out = {"question": "D3: onset-surge description (hours -2..+1 and 0..+5) for development, B1 and B2",
           "method": " ".join(__doc__.split()), "blocks": {}}
    for bi, b in enumerate(BLOCKS):
        out["blocks"][b] = block_d3(bi, b)
        print(b, "done", flush=True)
    D.write_section("D3", out, md(out))


if __name__ == "__main__":
    main()
