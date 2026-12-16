"""CONFIRM-v2 C2 task 7: prep summary -> derived/confirm-v2/C2/prep-summary.{json,md}.

Expected calls come from the baseline builder only. For C2-confirm and C2-confirm-control onsets E uses lag hours
outside S (v2_c2_calls drops S calls and masks S hours; v2_c2_baseline.run(..., with_observed=False)); no observed
count is computed for them. Development E is read from dev_hourly.parquet (E column only; no O/E ratio).
Population shares: U.S. Census Bureau, Vintage 2023 subcounty population estimates (sub-est2023.csv),
ESTIMATESBASE2020 (April 1, 2020 base derived from the 2020 Census), raw/census/sub-est2023.csv.
"""
import json
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v2_c2_baseline as B  # noqa: E402
import v2_c2_calls as X  # noqa: E402
from v2_c2_common import C2D, C2S, EXP, SEALED, SOURCES, load_sources, log, raw_rows, sha_file, utcnow  # noqa: E402

K4 = [-2, -1, 0, 1]
CENSUS = os.path.join(EXP, "raw", "census", "sub-est2023.csv")
CENSUS_URL = "https://www2.census.gov/programs-surveys/popest/datasets/2020-2023/cities/totals/sub-est2023.csv"
CITY_PLACE = {"seattle": ("53", "63000", "53033"), "everett": ("53", "22640", "53061"),
              "cincinnati": ("39", "15000", "39061"), "sf": ("06", "67000", "06075")}
RAMSEY_CITY_TO_CENSUS = {"Arden Hills": "Arden Hills city", "Falcon Heights": "Falcon Heights city",
                         "Lauderdale": "Lauderdale city", "Little Canada": "Little Canada city",
                         "Maplewood": "Maplewood city", "Mounds View": "Mounds View city",
                         "ANOKA has changed CITY to: Mounds V": "Mounds View city", "New Brighton": "New Brighton city",
                         "North Oaks": "North Oaks city", "North St Paul": "North St. Paul city",
                         "Roseville": "Roseville city", "Shoreview": "Shoreview city", "St Paul": "St. Paul city",
                         "Vadnais Heights": "Vadnais Heights city", "White Bear Lake": "White Bear Lake city (pt.)",
                         "White Bear Twp": "Balance of Ramsey County"}
DEVIATIONS = [
    "Census Data API now requires a key (HTTP 302 to missing_key); population shares use the public Vintage 2023 "
    "subcounty estimates file (ESTIMATESBASE2020 = April 2020 base from the 2020 Census) instead of the P.L. 94-171 table.",
    "Warnings 2014-11..2018-11 were downloaded with IEM's state filter (CA, WA, NY, OH, MD, MN) instead of all-US "
    "months; on 2018-12 the state-filtered file matched the all-US file's county/zone rows for these states exactly. "
    "No NWS zone-county correlation file older than bp02ap19 is on disk, so warnings_full's 'in effect' rule maps "
    "pre-2019 public-zone warnings with bp02ap19 (see warnings-extension.json zone check).",
    "Baseline exclusion uses every >= 5,000 episode onset (before the 24 h merge), a superset of merged onsets.",
    "Filter (d) is operationalised as: every month of [onset - 24 h - 56 d, onset + 72 h] has county EAGLE-I rows on "
    ">= 80% of days, and the county is not New York County (EAGLE-I never observes Manhattan-scale outages).",
    "Filter (e) uses Medical/Fire rows for Ramsey (police rows dominate the all-agency file), unit rows for SF and "
    "Everett, and city-wide totals for NYC; months partially outside a source's span are flagged by the 50% rule.",
    "Everett coverage starts 2015-10-27 (first full day after the first record, 2015-10-26 13:51); Montgomery coverage "
    "is the snapshot's span (2021-09-30 .. 2026-09-28).",
    "EAGLE-I ends 2025-12-31, so no onset after 2025 exists even where CAD runs to 2026.",
    "Column metadata of the 7 Socrata datasets was first read by an unlogged curl at about 05:47Z (no records); the "
    "snapshot script re-read and logged it.",
    "The baseline unit tests were also run once before their ledger run (synthetic data only).",
]


def pop_shares(src):
    d = pd.read_csv(CENSUS, dtype=str, encoding="latin-1")
    base = d.assign(pop=d.ESTIMATESBASE2020.astype(float))
    cty = base[base.SUMLEV == "050"].assign(fips=lambda x: x.STATE + x.COUNTY).set_index("fips")
    out = {}
    for k, (st, pl, cf) in CITY_PLACE.items():
        p = base[(base.SUMLEV == "162") & (base.STATE == st) & (base.PLACE == pl)].iloc[0]
        out[k] = {"city": p.NAME, "city_pop_2020": p["pop"], "county_fips": cf, "county": cty.loc[cf, "NAME"],
                  "county_pop_2020": cty.loc[cf, "pop"], "share": p["pop"] / cty.loc[cf, "pop"]}
    for f in ("36005", "36047", "36061", "36081", "36085"):
        out[f"nyc_{f}"] = {"city": f"NYC borough = {cty.loc[f, 'NAME']}", "county_fips": f,
                           "county_pop_2020": cty.loc[f, "pop"], "share": 1.0}
    out["montgomery"] = {"city": "MCFRS dispatch area = Montgomery County", "county_fips": "24031",
                         "county_pop_2020": cty.loc["24031", "pop"], "share": 1.0}
    r = raw_rows("ramsey")
    seen = sorted({RAMSEY_CITY_TO_CENSUS[c] for c in set(r.city) if c in RAMSEY_CITY_TO_CENSUS})
    mcd = base[(base.SUMLEV == "157") & (base.STATE == "27") & (base.COUNTY == "123")].set_index("NAME")["pop"]
    num = float(mcd.reindex(seen).sum())
    out["ramsey"] = {"city": "Ramsey County municipalities present in the ECC elevator snapshot: " + ", ".join(seen),
                     "city_pop_2020": num, "county_fips": "27123", "county_pop_2020": cty.loc["27123", "pop"],
                     "share": num / cty.loc["27123", "pop"],
                     "not_present": sorted(set(mcd.index) - set(seen))}
    return {"source": "U.S. Census Bureau, Vintage 2023 subcounty resident population estimates (sub-est2023.csv), "
                      "ESTIMATESBASE2020", "url": CENSUS_URL, "file_sha256": sha_file(CENSUS), "accessed": "2026-09-30",
            "shares": out}


def e4(df):
    g = df[df.k.isin(K4)].groupby(["onset_id", "role", "kind", "fips", "source", "onset_local"])
    return g.agg(E_m2_p1=("E", lambda x: float(x.sum()) if x.notna().all() else np.nan),
                 n_weeks_min=("n_weeks", "min")).reset_index()


def main():
    src = load_sources()
    on = pd.read_csv(os.path.join(C2D, "onsets.csv"))
    ct = pd.read_csv(os.path.join(C2D, "controls.csv"))
    seal = X.load_seal()
    dev = pd.read_parquet(os.path.join(C2S, "dev_hourly.parquet"))
    conf = B.run(B.CONFIRM_ROLES, with_observed=False)
    assert "O" not in conf.columns
    ee = pd.concat([e4(dev), e4(conf)], ignore_index=True)
    ee.to_csv(os.path.join(C2D, "expected_m2_p1_by_onset.csv"), index=False)
    per = []
    for (key, f), _ in on.groupby(["source", "fips"]):
        o = on[(on.source == key) & (on.fips == f)]
        c = ct[(ct.source == key) & (ct.fips == f)]
        rec = {"source": key, "fips": int(f), "county": o.county.iloc[0]}
        for role in ("C2-confirm", "C2-dev", "excluded"):
            rec[f"outage_{role}"] = int((o.role == role).sum())
            rec[f"outage_{role}_sum_peak"] = float(o.peak[o.role == role].sum())
        for role in ("C2-confirm-control", "C2-dev-control", "excluded"):
            rec[f"control_{role}"] = int((c.role == role).sum())
        for role in ("C2-confirm", "C2-dev", "C2-confirm-control", "C2-dev-control"):
            x = ee[(ee.source == key) & (ee.fips == f) & (ee.role == role)]
            rec[f"E_m2_p1_{role}_total"] = float(x.E_m2_p1.sum()) if len(x) else 0.0
            rec[f"E_m2_p1_{role}_per_onset"] = float(x.E_m2_p1.mean()) if len(x) else None
            rec[f"E_m2_p1_{role}_nan_onsets"] = int(x.E_m2_p1.isna().sum())
        rec["outage_fresh_all"] = int(o.fresh.sum())
        rec["outage_all"] = int(len(o))
        rec["control_all"] = int(len(c))
        per.append(rec)
    per = pd.DataFrame(per)
    by_src = per.drop(columns=["fips", "county"]).groupby("source").sum(numeric_only=True)
    for role in ("C2-confirm", "C2-dev", "C2-confirm-control", "C2-dev-control"):
        n = by_src[f"outage_{role}"] if "control" not in role else by_src[f"control_{role}"]
        by_src[f"E_m2_p1_{role}_per_onset"] = by_src[f"E_m2_p1_{role}_total"] / n.replace(0, np.nan)
    # sealing-risk diagnostics (hours only; no counts)
    ov_same = int(dev.in_S.sum())
    dev_on = dev.groupby("onset_id").agg(fips=("fips", "first"), source=("source", "first"),
                                         a=("hour_local", "min"), b=("hour_local", "max"))
    cross = 0
    for r in dev_on[dev_on.source == "nyc"].itertuples():
        s = seal[(seal.source == "nyc") & (seal.fips != r.fips)]
        cross += int(((pd.to_datetime(s.start_local) <= r.b) & (pd.to_datetime(s.end_local) >= r.a)).any())
    conf_on = on[on.role == "C2-confirm"]
    ctl_conf = ct[ct.role == "C2-confirm-control"]
    risks = [
        f"{ov_same} development hours fall inside S in the same county; their O is NaN in dev_hourly.parquet.",
        f"{cross} NYC development windows overlap a sealed window of another borough (S is per county; those "
        "hours are read for the development borough only).",
        "County-level exposure versus city-level dispatch: outages outside Seattle, Everett or Cincinnati count as "
        "onsets although the CAD city may have no outage (dilution, see population shares).",
        "King and Snohomish warnings include mountain and foothill public zones mapped to the county; a control onset "
        "may be a Cascades warning with no weather in the city (first_warning_ugcs in controls.csv).",
        "Development onsets (C2-dev) used NFIRS windows or instrument rows; their CAD outcomes are untouched but they "
        "are selected by prior NFIRS use, not at random.",
        "Controls are split by hash, so C2-dev-control windows can overlap C2-confirm-control windows in the same county "
        "only when two merged warning clusters are > 24 h and < 96 h apart; overlapping hours are masked in development.",
        "SF and Everett rows are unit responses deduplicated by call number / incident number; NYC has about 25,000 "
        "duplicate incident ids overall (deduplicated).",
        "Anyone re-running prepared() in v2_c2_calls.py without the seal step would bypass the S mask; only calls() and "
        "hourly_counts() are sealed entry points.",
    ]
    files = {}
    for p in [SEALED, os.path.join(C2D, "crosswalk.json"), os.path.join(C2D, "onsets.csv"),
              os.path.join(C2D, "controls.csv"), os.path.join(C2D, "episodes_5k.csv"), os.path.join(C2D, "seal.json"),
              os.path.join(C2D, "onsets-meta.json"), os.path.join(C2D, "cad-sources.json"),
              os.path.join(C2D, "warnings-extension.json"), os.path.join(C2D, "expected_m2_p1_by_onset.csv"),
              os.path.join(C2S, "dev_hourly.parquet"), os.path.join(C2S, "warnings_W_county_2014_2018.parquet")]:
        if os.path.exists(p):
            files[os.path.relpath(p, EXP)] = sha_file(p)
    for k in SOURCES:
        files[src[k]["rows_file"]] = src[k]["rows_sha256"]
        files[src[k]["monthly_all_file"]] = src[k]["monthly_all_sha256"]
    xw = json.load(open(os.path.join(C2D, "crosswalk.json")))
    pops = pop_shares(src)
    tot_conf = float(ee[ee.role == "C2-confirm"].E_m2_p1.sum())
    res = {"label": "CONFIRM-v2 C2 prep summary (no statistic inside S; development O/E not summarised)",
           "created_utc": utcnow(), "sealed_intervals_sha256": sha_file(SEALED),
           "totals": {"C2-confirm_outage_onsets": int((on.role == "C2-confirm").sum()),
                      "C2-dev_outage_onsets": int((on.role == "C2-dev").sum()),
                      "C2-confirm_controls": int((ct.role == "C2-confirm-control").sum()),
                      "C2-dev_controls": int((ct.role == "C2-dev-control").sum()),
                      "C2-confirm_sum_peak": float(conf_on.peak.sum()),
                      "C2-confirm_E_m2_p1_total": tot_conf,
                      "C2-confirm-control_E_m2_p1_total": float(ee[ee.role == "C2-confirm-control"].E_m2_p1.sum()),
                      "C2-dev_E_m2_p1_total": float(ee[ee.role == "C2-dev"].E_m2_p1.sum()),
                      "C2-dev-control_E_m2_p1_total": float(ee[ee.role == "C2-dev-control"].E_m2_p1.sum()),
                      "confirm_onsets_E_nan": int(ee[ee.role == "C2-confirm"].E_m2_p1.isna().sum())},
           "by_source": by_src.reset_index().to_dict("records"), "by_county": per.to_dict("records"),
           "crosswalk": {k: {"primary": v["primary"], "secondary": v.get("secondary"), "geography": v["geography"]}
                         for k, v in xw["sources"].items()},
           "crosswalk_sha256": sha_file(os.path.join(C2D, "crosswalk.json")), "dst_rule": xw["dst_rule"],
           "population_shares": pops, "files_sha256": files, "deviations": DEVIATIONS, "sealing_risks": risks,
           "confirm_control_count": int(len(ctl_conf))}
    json.dump(res, open(os.path.join(C2D, "prep-summary.json"), "w"), indent=1, default=str)
    write_md(res, by_src, per, pops)
    log("summary", json.dumps(res["totals"]))


def fmt(x, d=2):
    return "" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:,.{d}f}"


def write_md(res, by_src, per, pops):
    t = res["totals"]
    L = ["# CONFIRM-v2 block C2: preparation summary", "",
         f"Created {res['created_utc']}. Sealed set S: `sealed-intervals.csv`, sha256 `{res['sealed_intervals_sha256']}`. "
         "No elevator call inside S was read; development O/E is saved but not summarised into a ratio.", "",
         "## Totals", "",
         f"- C2-confirm outage onsets: {t['C2-confirm_outage_onsets']} (sum of peak customers out "
         f"{t['C2-confirm_sum_peak']:,.0f}); C2-dev outage onsets: {t['C2-dev_outage_onsets']}.",
         f"- Controls: {t['C2-confirm_controls']} C2-confirm-control, {t['C2-dev_controls']} C2-dev-control.",
         f"- Expected elevator calls in hours -2..+1 (baseline, hours outside S): C2-confirm outage onsets "
         f"{t['C2-confirm_E_m2_p1_total']:.2f} in total; C2-confirm-control {t['C2-confirm-control_E_m2_p1_total']:.2f}; "
         f"C2-dev {t['C2-dev_E_m2_p1_total']:.2f}; C2-dev-control {t['C2-dev-control_E_m2_p1_total']:.2f}.", "",
         "## By source", "",
         "| Source | Confirm onsets | Dev onsets | Excluded onsets | Confirm controls | Dev controls | Sum peak (confirm) | "
         "E(-2..+1) per confirm onset | E total confirm | E per dev onset | E per confirm control |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, r in by_src.iterrows():
        L.append(f"| {k} | {int(r['outage_C2-confirm'])} | {int(r['outage_C2-dev'])} | {int(r['outage_excluded'])} | "
                 f"{int(r['control_C2-confirm-control'])} | {int(r['control_C2-dev-control'])} | "
                 f"{r['outage_C2-confirm_sum_peak']:,.0f} | {fmt(r['E_m2_p1_C2-confirm_per_onset'], 3)} | "
                 f"{fmt(r['E_m2_p1_C2-confirm_total'], 2)} | {fmt(r['E_m2_p1_C2-dev_per_onset'], 3)} | "
                 f"{fmt(r['E_m2_p1_C2-confirm-control_per_onset'], 3)} |")
    L += ["", "## By county", "",
          "| Source | County | All onsets | Fresh | Confirm | Dev | Excluded | Confirm controls | Dev controls | "
          "Sum peak (confirm) | E per confirm onset |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for d in per.to_dict("records"):
        L.append(f"| {d['source']} | {d['county']} ({d['fips']}) | {d['outage_all']} | {d['outage_fresh_all']} | "
                 f"{d['outage_C2-confirm']} | {d['outage_C2-dev']} | {d['outage_excluded']} | "
                 f"{d['control_C2-confirm-control']} | {d['control_C2-dev-control']} | "
                 f"{fmt(d['outage_C2-confirm_sum_peak'], 0)} | {fmt(d['E_m2_p1_C2-confirm_per_onset'], 3)} |")
    L += ["", "## Crosswalk (primary outcome)", ""]
    for k, v in res["crosswalk"].items():
        L.append(f"- **{k}**: primary {v['primary']}; secondary {v['secondary'] or 'none'}. Geography: {v['geography']}")
    L += ["", f"DST: {res['dst_rule']}", "", "## City share of county population (dilution)", "",
          f"Source: {pops['source']} ({pops['url']}, accessed {pops['accessed']}).", "",
          "| Source | City / area | County | Share |", "|---|---|---|---|"]
    for k, v in pops["shares"].items():
        L.append(f"| {k} | {v['city'][:90]} | {v.get('county', v['county_fips'])} | {v['share']:.3f} |")
    L += ["", "## Deviations", ""] + [f"- {x}" for x in res["deviations"]]
    L += ["", "## Sealing risks", ""] + [f"- {x}" for x in res["sealing_risks"]]
    L += ["", "## Files (sha256)", ""] + [f"- `{k}` `{v}`" for k, v in res["files_sha256"].items()]
    open(os.path.join(C2D, "prep-summary.md"), "w").write("\n".join(L) + "\n")


if __name__ == "__main__":
    main()
