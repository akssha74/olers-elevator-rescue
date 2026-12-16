"""Post hoc only. From study root: ../../.venv/bin/python -B paper-icccit/revision/selection/run.py"""
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT.parents[2] / "experiments/code"))
import events
import v2_c1_windows as c1

S, C = c1.S, c1.C
S.set_block(**c1.block(str(OUT), str(OUT), c1.e19))
ref = Path(c1.V.OUT)
frozen = json.loads((ref / "results.json").read_text())
mu, ix = c1.predictions()
mu = mu["muL"]
hours = pd.date_range("2019-01-01", periods=mu.shape[1], freq="h")
y = C.b2_y(list(ix), hours, C.dev_rows_since(hours[0]))
panel = list(S.panel_fips())
cx = dict(zip(panel, range(len(panel))))
dq = S.dq_table(panel).dq_pass
eligible = {f for (f, year), (ok, _) in c1.e19()[0].items() if ok and f in cx and dq[f]}
geo = C.counties().set_index("fips")
ex = S.exposure(("out", "frac"))
cust = events.mcc()
hourly, gaps = events.load_hourly([2019, 2020])
assert hourly.hour.dt.year.nunique() == 2
hourly = hourly.loc[hourly.out >= 2500].copy()


def select(ep, ev, radius):
    rows = []
    for event in ev.itertuples():
        first = ep[ep.event_id == event.event_id].groupby("fips").onset.min()
        outage = eligible.intersection(first.index)
        if not outage:
            continue
        for f in sorted(outage):
            rows.append((event.event_id, f, "O", first[f], first[f], np.nan))
        for f, d, _, onset in S.placebo_candidates(event, first, {2019: eligible}, cx, geo, radius):
            rows.append((event.event_id, f, "P", onset, event.start, d))
    w = pd.DataFrame(rows, columns=["event_id", "fips", "role", "on", "alt", "dist_km"])
    for src, dst in [("on", "t0"), ("alt", "t0_alt")]:
        w[dst] = [S.local_index(t, geo.tzid[f]) for t, f in zip(w[src], w.fips)]
    w["ci"] = w.fips.map(cx)
    S.window_exposure(w, ex, cols=(("", "t0"),))
    w["placebo_ok"] = (w.role == "P") & (w.peakfrac < .01)
    w["dq_pass"] = w.fips.map(dq)
    drop = (w.fips == c1.NYC) & (c1.touches(w.t0, c1.NYC_DAY) | c1.touches(w.t0_alt, c1.NYC_DAY))
    return S.select3(w[~drop], radius=radius)


def run(name, absolute=5000, fraction=.10, duration=4, peak=20000, link=250, radius=250):
    events.ABS_THR, events.FRAC_THR, events.MIN_H, events.LINK_KM = absolute, fraction, duration, link
    ep, ev = events.link(events.episodes(hourly, cust), geo.reset_index())
    ev = ev[ev.year == 2019]
    assert ev.end.max() < pd.Timestamp("2020-12-30")
    qualified = ev[ev.max_peak >= peak]
    w = select(ep, qualified, radius)
    args = (w.fips.map(ix).to_numpy(), w.t0.to_numpy(), np.arange(-2, 2))
    observed, expected = [S.wmat(a, *args) for a in (y, mu)]
    assert np.isfinite(observed + expected).all()
    w["observed"] = observed.sum(axis=1)
    w["expected"] = np.maximum(expected.sum(axis=1), frozen["floor"])
    o, p = w[w.role == "O"], w[w.role == "P"]
    rho = p.observed.sum() / p.expected.sum()
    total = o.peak_out.sum()
    result = dict(scenario=name, absolute=absolute, fraction=fraction, hours=duration, peak=peak,
                  link_km=link, control_km=radius, episodes=int((ep.onset.dt.year == 2019).sum()),
                  all_events=len(ev), qualified=len(qualified), events=o.event_id.nunique(),
                  controlled_events=p.event_id.nunique(), outage=len(o), placebo=len(p),
                  outage_O=o.observed.sum(), outage_E=o.expected.sum(), placebo_O=p.observed.sum(),
                  placebo_E=p.expected.sum(), customers_out=total, rho=rho,
                  SR=o.observed.sum() / (o.expected.sum() * rho),
                  A_per_100k=1e5 * (o.observed.sum() - o.expected.sum() * rho) / total)
    if name == "baseline":
        old = pd.read_csv(ref / "windows.csv")
        # Sorting tied onsets on a shorter series can renumber components.
        # Match each by its complete multiset of county/onset pairs.
        def signatures(episodes):
            return {i: tuple(sorted(zip(g.fips, g.onset))) for i, g in episodes.groupby("event_id")}
        original, original_ev = c1.events_2019()
        original_ids = original_ev.loc[original_ev.year == 2019, "event_id"]
        before = signatures(original[original.event_id.isin(original_ids)])
        after = signatures(ep[ep.event_id.isin(ev.event_id)])
        assert sorted(before.values()) == sorted(after.values())
        keys = ["signature", "fips", "role", "t0", "peak_out"]
        w["signature"] = [after[i] for i in w.event_id]
        old["signature"] = [before[i] for i in old.event_id]
        old = old.rename(columns={"t0_local_hour_index_from_2019_01_01": "t0",
                                  "peak_customers_out_k0_72": "peak_out"})
        old["role"] = old.role.str[0].str.upper()
        assert sorted(map(tuple, w[keys].values)) == sorted(map(tuple, old[keys].values))
        for key in ["SR", "A_per_100k", "outage_O", "outage_E", "placebo_O", "placebo_E", "customers_out"]:
            value = frozen["primary"][key]
            np.testing.assert_allclose(result[key], value["est"] if isinstance(value, dict) else value,
                                       rtol=1e-12, atol=1e-12)
    print(name, len(o), len(p), result["SR"], flush=True)
    return result


results = [run("baseline")]
for key, levels in dict(absolute=[2500, 10000], fraction=[.05, .15], duration=[2, 6],
                        peak=[15000, 30000], link=[150, 350], radius=[150, 350]).items():
    for level in levels:
        results.append(run(f"{key}_{level}", **{key: level}))
table = pd.DataFrame(results)
for metric in ["SR", "A_per_100k"]:
    table["delta_" + metric] = table[metric] - table[metric].iloc[0]
table.to_csv(OUT / "results.csv", index=False)
