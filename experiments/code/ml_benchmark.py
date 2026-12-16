"""POST HOC, exploratory: machine-learning benchmark of the expected-count baseline (research/ml-benchmark-plan.md).

Cannot change any preregistered verdict, the frozen primary model L, or any confirmatory number. Reads the
development panel (training and validation rows of instruments.py) and the development-block windows
(scratch/confirm/dryrun/pool_353_primary); no 2019, dispatch, 2020-2021 or 2025 outcome is read.

usage: ml_benchmark.py probe | fit [MODEL ...] | eval | amend1
  probe  data checks (window-to-panel mapping, missing shares)
  fit    fits the listed models (default: all, in plan order); each saves its predictions as it completes
  eval   scores every saved model and writes experiments/derived/ml-benchmark/ml-benchmark.json
  amend1 plan Amendment 1 from saved predictions; writes experiments/derived/ml-benchmark/ml-benchmark-amendment1.json
"""
import json
import os
import platform
import subprocess
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DERIVED, SCR, SEED  # noqa: E402
import instruments as I  # noqa: E402
import instruments_var as V  # noqa: E402

NT = int(os.environ.get("OMP_NUM_THREADS", "8"))
PANEL = os.path.join(SCR, "panel", "panel.parquet")
PREDS = os.path.join(SCR, "panel", "predictions.parquet")
DEV_PREFIX = os.path.join(SCR, "confirm", "dryrun", "pool_353_primary")
XB = os.path.join(SCR, "ml-benchmark")
OUTD = os.path.join(DERIVED, "ml-benchmark")
OUT = os.path.join(OUTD, "ml-benchmark.json")
LF = I.LF
WX = I.WX
KS = np.arange(-24, 73)
ONSET_K = np.arange(-2, 2)
GROUPS = {"weather": WX, "lags": ["ai_lag7", "ai_lag7_7d", "ai_lag7_28d"], "T": ["T"], "cmean": ["cmean"],
          "calendar": ["how", "doy", "holiday", "trend"]}
HGB_L = dict(learning_rate=0.1, max_iter=500, max_leaf_nodes=63, min_samples_leaf=200, l2_regularization=1.0,
             early_stopping=True, validation_fraction=0.1, n_iter_no_change=20, random_state=SEED)
GRID = [(lr, leaves, msl) for lr in (0.05, 0.2) for leaves in (31, 127) for msl in (100, 1000)]
ORDER = ["L_refit", "HGB_SE"] + [f"L_no_{g}" for g in GROUPS] + ["NN_P", "RF_P", "L_tuned"]
LABEL = "POST HOC, exploratory (research/ml-benchmark-plan.md); cannot change any preregistered verdict"


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def jdump(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(obj, f, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    os.replace(tmp, path)


def load_panel():
    cols = ["fips", "hour", "y", "nonout", "eligible", "heldout_week"] + [c for c in LF if c != "cmean"]
    pn = pd.read_parquet(PANEL, columns=cols)
    train, val = I.split(pn)
    cmean = pn.loc[train].groupby("fips").y.mean()
    pn["cmean"] = pn.fips.map(cmean).astype(float)
    return pn, train, val


def dev_windows(pn):
    """Development windows and their panel row indices (n_windows x len(KS); -1 outside the panel)."""
    ws = pd.read_parquet(DEV_PREFIX + ".parquet")
    z = np.load(DEV_PREFIX + ".npz")
    f = pn.fips.values
    uf, first, cnt = np.unique(f, return_index=True, return_counts=True)
    nh = int(cnt[0])
    assert np.all(cnt == nh) and np.all(first == np.arange(len(uf)) * nh), "panel is not county-contiguous"
    off = int((pd.Timestamp("2022-01-01") - pd.Timestamp("2019-01-01")) / pd.Timedelta(hours=1))
    idx = off + ws.t0.values[:, None] + KS[None, :]
    ok = (idx >= off) & (idx < nh)
    rows = np.where(ok, ws.ci.values[:, None] * nh + idx, -1)
    return ws, {k[2:]: z[k] for k in z.files if k.startswith("X_")}, {k[2:]: z[k] for k in z.files if k.startswith("S_")}, rows


def wmat(a, rows):
    v = np.where(rows >= 0, a[np.clip(rows, 0, None)], np.nan).astype(np.float64)
    return v


def inner_weeks(pn, train):
    week = ((pn.hour - pd.Timestamp("2018-12-31")).dt.days // 7).values
    tw = np.unique(week[train])
    rng = np.random.default_rng(SEED + 11)
    held = set(rng.choice(tw, size=int(round(0.1 * len(tw))), replace=False).tolist())
    inner = train & np.isin(week, list(held))
    return train & ~inner, inner


def pred_mask(pn, train, val, rows):
    m = train | val
    r = rows[rows >= 0]
    m = m.copy()
    m[r] = True
    return m & pn.cmean.notna().values


def save_pred(name, mu, info):
    os.makedirs(XB, exist_ok=True)
    np.save(os.path.join(XB, f"{name}.npy"), mu.astype(np.float32))
    jdump(info, os.path.join(OUTD, "fits", f"{name}.json"))
    log("saved", name, json.dumps(info)[:300])


# ----------------------------------------------------------------------------------------------- models
def fit_hgb(pn, train, feats, loss="poisson", params=None, fit_rows=None):
    from sklearn.ensemble import HistGradientBoostingRegressor
    p = dict(HGB_L, **(params or {}))
    cat = [feats.index("how")] if "how" in feats else None
    m = HistGradientBoostingRegressor(loss=loss, categorical_features=cat, **p)
    rows = train if fit_rows is None else fit_rows
    t0 = time.time()
    m.fit(pn.loc[rows, feats].astype(float).values, pn.y.values[rows].astype(float))
    return m, round(time.time() - t0, 1)


def predict_rows(model, X, pm, floor=None):
    mu = np.full(len(pm), np.nan)
    idx = np.where(pm)[0]
    for s in range(0, len(idx), 2_000_000):
        ii = idx[s:s + 2_000_000]
        p = model(X(ii))
        mu[ii] = p if floor is None else np.maximum(p, floor)
    return mu


def hgb_X(pn, feats):
    arr = pn[feats].astype(float).values
    return lambda ii: arr[ii]


def imputed(pn, train):
    """Inputs of L with missing values filled by training means plus missing indicators (RF-P, NN-P)."""
    cols, ind = [], []
    for c in LF:
        v = pn[c].values.astype(np.float32)
        cols.append(v)
        if np.isnan(v[train]).any():
            ind.append(c)
    X = np.column_stack(cols)
    means = np.nanmean(X[train], axis=0)
    miss = np.isnan(X)
    X = np.where(miss, means[None, :], X).astype(np.float32)
    J = [LF.index(c) for c in ind]
    X = np.column_stack([X] + [miss[:, j].astype(np.float32) for j in J])
    return X, LF + [f"miss_{c}" for c in ind]


def fit_rf(pn, train, pm):
    from sklearn.ensemble import RandomForestRegressor
    X, names = imputed(pn, train)
    m = RandomForestRegressor(n_estimators=100, criterion="poisson", max_samples=0.1, min_samples_leaf=200,
                              max_features=0.5, n_jobs=NT, random_state=SEED)
    t0 = time.time()
    m.fit(X[train], pn.y.values[train].astype(float))
    secs = round(time.time() - t0, 1)
    mu = predict_rows(m.predict, lambda ii: X[ii], pm, floor=1e-6)
    return mu, {"fit_secs": secs, "inputs": names, "n_estimators": 100, "criterion": "poisson", "max_samples": 0.1,
                "min_samples_leaf": 200, "max_features": 0.5, "threads": NT, "min_pred_floor": 1e-6}


def nn_inputs(pn, train):
    import math
    num = {"log_cmean": np.log(np.maximum(pn.cmean.values, 1e-6)),
           "doy_sin": np.sin(2 * math.pi * pn.doy.values / 365.25), "doy_cos": np.cos(2 * math.pi * pn.doy.values / 365.25),
           "holiday": pn.holiday.values.astype(float), "trend": pn.trend.values.astype(float)}
    for c in WX:
        num[c] = pn[c].values.astype(float)
    for c in ("T", "ai_lag7", "ai_lag7_7d", "ai_lag7_28d"):
        num["log1p_" + c] = np.log1p(np.maximum(pn[c].values.astype(float), 0))
    names = list(num)
    X = np.column_stack([num[k] for k in names]).astype(np.float32)
    miss = np.isnan(X)
    mcols = [j for j in range(X.shape[1]) if miss[train, j].any()]
    mu_ = np.nanmean(X[train], axis=0)
    sd_ = np.nanstd(X[train], axis=0)
    sd_[sd_ == 0] = 1.0
    X = np.where(miss, mu_[None, :], X)
    X = ((X - mu_) / sd_).astype(np.float32)
    X = np.column_stack([X] + [miss[:, j].astype(np.float32) for j in mcols])
    names += [f"miss_{names[j]}" for j in mcols]
    off = np.log(np.maximum(pn.cmean.values, 1e-6)).astype(np.float32)
    return X, pn.how.values.astype(np.int64), off, names


def fit_nn(pn, train, pm):
    import torch
    torch.set_num_threads(NT)
    torch.manual_seed(SEED)
    X, H, off, names = nn_inputs(pn, train)
    y = pn.y.values.astype(np.float32)
    fit_rows, inner = inner_weeks(pn, train)
    p = X.shape[1]

    class Net(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.emb = torch.nn.Embedding(168, 8)
            self.mlp = torch.nn.Sequential(torch.nn.Linear(p + 8, 64), torch.nn.ReLU(), torch.nn.Linear(64, 64),
                                           torch.nn.ReLU(), torch.nn.Linear(64, 1))

        def forward(self, x, h, o):
            return self.mlp(torch.cat([x, self.emb(h)], 1)).squeeze(1) + o

    net = Net()
    opt = torch.optim.Adam(net.parameters(), lr=2e-3)
    fi, ii_ = np.where(fit_rows)[0], np.where(inner)[0]
    Xt, Ht, Ot, Yt = (torch.from_numpy(a) for a in (X, H, off, y))

    def eta(idx):
        out = []
        with torch.no_grad():
            for s in range(0, len(idx), 1_000_000):
                j = torch.from_numpy(idx[s:s + 1_000_000])
                out.append(net(Xt[j], Ht[j], Ot[j]).numpy())
        return np.concatenate(out).astype(np.float64)

    rng = np.random.default_rng(SEED + 12)
    best, best_state, bad, hist = np.inf, None, 0, []
    t0 = time.time()
    for ep in range(20):
        net.train()
        perm = fi[rng.permutation(len(fi))]
        for s in range(0, len(perm), 8192):
            j = torch.from_numpy(perm[s:s + 8192])
            e = net(Xt[j], Ht[j], Ot[j])
            loss = (torch.exp(e) - Yt[j] * e).mean()
            opt.zero_grad()
            loss.backward()
            opt.step()
        net.eval()
        d = I.dev(y[ii_].astype(float), np.exp(eta(ii_)))
        hist.append(round(d, 6))
        log("NN_P epoch", ep + 1, "inner deviance", d, round(time.time() - t0, 1), "s")
        if d < best - 1e-6:
            best, bad = d, 0
            best_state = {k: v.clone() for k, v in net.state_dict().items()}
        else:
            bad += 1
            if bad >= 3:
                break
    secs = round(time.time() - t0, 1)
    net.load_state_dict(best_state)
    net.eval()
    mu = np.full(len(pm), np.nan)
    idx = np.where(pm)[0]
    mu[idx] = np.exp(eta(idx))
    return mu, {"fit_secs": secs, "inputs": names + ["hour_of_week_embedding_8"], "epochs_run": len(hist),
                "best_epoch": int(np.argmin(hist)) + 1, "inner_deviance_by_epoch": hist, "hidden": [64, 64],
                "optimizer": "Adam lr 2e-3 batch 8192", "early_stopping": "patience 3 on withheld 10% of training weeks",
                "threads": NT, "n_params": int(sum(v.numel() for v in net.parameters()))}


def perm_importance(model, pn, val, feats):
    rng = np.random.default_rng(SEED + 13)
    vi = np.where(val & pn.cmean.notna().values)[0]
    vi = np.sort(rng.choice(vi, size=min(1_000_000, len(vi)), replace=False))
    X = pn[feats].astype(float).values[vi]
    y = pn.y.values[vi].astype(float)
    base = I.dev(y, model.predict(X))
    out = {"base_deviance": base, "n_rows": int(len(vi)), "repeats": 3, "feature": {}, "group": {}}
    for name, cols in [(c, [c]) for c in feats] + [("group:" + g, cs) for g, cs in GROUPS.items()]:
        inc = []
        for r in range(3):
            Xp = X.copy()
            p = rng.permutation(len(vi))
            for c in cols:
                Xp[:, feats.index(c)] = X[p, feats.index(c)]
            inc.append(I.dev(y, model.predict(Xp)) - base)
        key = "group" if name.startswith("group:") else "feature"
        out[key][name.replace("group:", "")] = {"mean_increase": float(np.mean(inc)), "sd": float(np.std(inc, ddof=1)),
                                                "relative_increase": float(np.mean(inc) / base)}
        log("perm", name, np.mean(inc))
    return out


def run_fit(names):
    pn, train, val = load_panel()
    ws, X, Sx, rows = dev_windows(pn)
    pm = pred_mask(pn, train, val, rows)
    log("loaded", len(pn), "train", int(train.sum()), "val", int(val.sum()), "pred rows", int(pm.sum()), "threads", NT)
    for name in names:
        log("fit", name)
        if name == "L_refit" or name.startswith("L_no_") or name == "HGB_SE":
            drop = GROUPS[name[5:]] if name.startswith("L_no_") else []
            feats = [c for c in LF if c not in drop]
            loss = "squared_error" if name == "HGB_SE" else "poisson"
            m, secs = fit_hgb(pn, train, feats, loss)
            floor = 1e-4 if loss == "squared_error" else None
            mu = predict_rows(m.predict, hgb_X(pn, feats), pm, floor)
            info = {"fit_secs": secs, "n_iter": int(m.n_iter_), "inputs": feats, "loss": loss, "threads": NT,
                    "settings": HGB_L, "pred_floor": floor}
            if name == "L_refit":
                frozen = pd.read_parquet(PREDS, columns=["muL"]).muL.values.astype(np.float64)
                ok = pm & np.isfinite(frozen)
                d = np.abs(mu[ok].astype(np.float32).astype(np.float64) - frozen[ok])
                info["reproduces_frozen_L"] = {"rows": int(ok.sum()), "max_abs_diff": float(d.max()),
                                               "max_rel_diff": float(np.max(d / np.maximum(frozen[ok], 1e-12)))}
                info["permutation_importance"] = perm_importance(m, pn, val, feats)
            save_pred(name, mu, info)
        elif name == "NN_P":
            mu, info = fit_nn(pn, train, pm)
            save_pred(name, mu, info)
        elif name == "RF_P":
            mu, info = fit_rf(pn, train, pm)
            save_pred(name, mu, info)
        elif name == "L_tuned":
            fit_rows, inner = inner_weeks(pn, train)
            grid = []
            for lr, leaves, msl in GRID:
                prm = {"learning_rate": lr, "max_leaf_nodes": leaves, "min_samples_leaf": msl}
                m, secs = fit_hgb(pn, train, LF, "poisson", prm, fit_rows=fit_rows)
                d = I.dev(pn.y.values[inner].astype(float), m.predict(pn.loc[inner, LF].astype(float).values))
                grid.append({"params": prm, "inner_deviance": d, "n_iter": int(m.n_iter_), "fit_secs": secs})
                log("grid", prm, d, m.n_iter_, secs)
            prm = min(grid, key=lambda g: g["inner_deviance"])["params"]
            m, secs = fit_hgb(pn, train, LF, "poisson", prm)
            mu = predict_rows(m.predict, hgb_X(pn, LF), pm)
            save_pred(name, mu, {"fit_secs": secs, "n_iter": int(m.n_iter_), "selected": prm, "grid": grid,
                                 "inputs": LF, "threads": NT})
        else:
            raise SystemExit(f"unknown model {name}")


# ----------------------------------------------------------------------------------------------- evaluation
def hardware():
    def sysctl(k):
        try:
            return subprocess.run(["sysctl", "-n", k], capture_output=True, text=True).stdout.strip()
        except OSError:
            return None
    import sklearn
    try:
        import torch
        tv = torch.__version__
    except ImportError:
        tv = None
    return {"cpu": sysctl("machdep.cpu.brand_string"), "cores": os.cpu_count(),
            "memory_gb": round(int(sysctl("hw.memsize") or 0) / 2 ** 30), "os": platform.platform(),
            "python": platform.python_version(), "scikit_learn": sklearn.__version__, "torch": tv,
            "numpy": np.__version__, "pandas": pd.__version__}


def dev_estimates(ws, Y, M, W, keep_events=None):
    """SR and A over hours -2..+1 with C1's definitions; percentile intervals from the event weights W."""
    kk = np.searchsorted(KS, ONSET_K)
    O = np.nansum(Y[:, kk], 1)
    has = (np.isfinite(Y[:, kk]) & np.isfinite(M[:, kk])).any(1)
    E = np.where(has, np.maximum(np.nansum(M[:, kk], 1), 0.01), 0.0)  # C1 floors only windows with a usable hour
    ev = np.array(sorted(ws.event_id[ws.role == "O"].unique()))
    pos = {e: i for i, e in enumerate(ev)}
    ei = ws.event_id.map(pos).values
    isO = (ws.role == "O").values
    N = np.where(isO, ws.peak_out.values, 0.0)
    keep = np.ones(len(ev), bool) if keep_events is None else np.isin(ev, keep_events)
    sums = np.zeros((5, len(ev)))
    for j, v in enumerate((np.where(isO, O, 0), np.where(isO, E, 0), np.where(~isO, O, 0), np.where(~isO, E, 0), N)):
        np.add.at(sums[j], ei, v)
    sums[:, ~keep] = 0

    def est(w):
        s = w @ sums.T
        rho = s[..., 2] / s[..., 3]
        return (s[..., 0] / s[..., 1]) / rho, 1e5 * (s[..., 0] - rho * s[..., 1]) / s[..., 4], rho

    sr, a, rho = est(np.ones(len(ev)))
    bsr, ba, _ = est(W)
    pc = lambda b: [float(np.nanpercentile(b, 2.5)), float(np.nanpercentile(b, 97.5))]  # noqa: E731
    t = sums[:, keep].sum(1)
    return {"events": int(keep.sum()), "outage_O": float(t[0]), "outage_E": float(t[1]), "comparison_O": float(t[2]),
            "comparison_E": float(t[3]), "dose": float(t[4]), "rho": float(rho),
            "SR": {"est": float(sr), "ci95": pc(bsr)}, "A_per_100k": {"est": float(a), "ci95": pc(ba)}}


def spearman(a, b):
    ra, rb = pd.Series(a).rank().values, pd.Series(b).rank().values
    return float(np.corrcoef(ra, rb)[0, 1])


def spearman_perm(a, b, n_perm=100_000, seed=20261004):
    ra, rb = pd.Series(a).rank().values, pd.Series(b).rank().values
    obs = float(np.corrcoef(ra, rb)[0, 1])
    rng = np.random.default_rng(seed)
    perms = np.argsort(rng.random((n_perm, len(rb))), axis=1)
    za = (ra - ra.mean()) / ra.std()
    zb = (rb[perms] - rb.mean()) / rb.std()
    r = (zb * za).mean(axis=1)
    count = int(np.sum(np.abs(r) >= abs(obs) - 1e-12))
    return {"rho": obs, "n": len(ra), "n_perm": n_perm, "seed": seed, "p_two_sided": (count + 1) / (n_perm + 1)}


def run_eval():
    t0 = time.time()
    res = {"label": LABEL, "plan": "research/ml-benchmark-plan.md", "status": "running", "hardware": hardware()}
    v2 = json.load(open(os.path.join(DERIVED, "strengthen", "instrument-validity-v2.json")))
    fd = os.path.join(OUTD, "fits")
    fits = {f[:-5]: json.load(open(os.path.join(fd, f))) for f in sorted(os.listdir(fd)) if f.endswith(".json")}
    pn, train, val = load_panel()
    ws, Xd, Sd, rows = dev_windows(pn)
    pr = pd.read_parquet(PREDS, columns=["muTf", "muG", "muL", "muT"])
    mus = {"T": pr.muTf.values.astype(float), "G": pr.muG.values.astype(float), "L": pr.muL.values.astype(float)}
    names = ["T", "G", "L"] + [n for n in ORDER if os.path.exists(os.path.join(XB, f"{n}.npy"))]
    for n in names[3:]:
        mus[n] = np.load(os.path.join(XB, f"{n}.npy")).astype(float)
    log("models", names)

    # window mapping check: L expected counts over the development windows equal the saved matrices
    ML = wmat(mus["L"], rows)
    okS = np.isfinite(Sd["L"])
    res["dev_window_mapping_check"] = {"cells": int(okS.sum()),
                                      "max_abs_diff_L_expected": float(np.max(np.abs(ML[okS] - Sd["L"][okS])))}

    fips = pn.fips.values
    y_all = pn.y.values.astype(float)
    tr = pn.loc[train]
    cm = tr.groupby("fips").y.mean()
    q = np.quantile(cm.values, [0.25, 0.5, 0.75])
    tier_c = pd.Series(np.searchsorted(q, cm.values, side="right"), index=cm.index)
    tier = pd.Series(fips).map(tier_c).values
    has_t = np.isfinite(tier)
    tier = np.where(has_t, tier, -1).astype(int)
    del tr
    fin3 = np.all([np.isfinite(mus[k]) for k in ("T", "G", "L")], axis=0)
    fin_all = np.all([np.isfinite(mus[k][train | val]) for k in names], axis=0)
    res["rows_finite_all_models_share_of_train_or_val"] = float(fin_all.mean())
    trm = train & fin3 & has_t
    wst = V.windows(trm, fips)
    wtier = tier[wst]
    Sw = V.window_sums(y_all, wst)
    common_old = val & fin3
    n_old = int(common_old.sum())
    rng = np.random.default_rng(SEED)
    Vd = {k: rng.uniform(size=n_old) for k in ("T", "G", "L")}
    onsets = pd.read_csv(os.path.join(SCR, "pilot_onsets.csv"))
    starts, fb = V.pseudo_picks(pn.hour, fips, val, fin3, onsets, rng)
    S = V.window_sums(y_all, starts)
    wt = tier[starts]
    y = y_all[common_old]
    tv = tier[common_old]
    ev = np.array(sorted(ws.event_id[ws.role == "O"].unique()))
    rngb = np.random.default_rng(SEED + 9100)
    Wb = np.stack([np.bincount(rngb.integers(len(ev), size=len(ev)), minlength=len(ev)).astype(float) for _ in range(2000)])
    yr = ws[ws.role == "O"].groupby("event_id").year.min()
    ev2024 = yr[yr == 2024].index.values
    Yd = Xd["L"] + Sd["L"]
    okd = np.isfinite(Yd) & np.all([np.isfinite(wmat(mus[k], rows)) for k in names], 0)
    res["dev_cells_common"] = int(okd.sum())
    Ydc = np.where(okd, Yd, np.nan)
    models = {}
    for j, k in enumerate(names):
        mu = mus[k]
        if not np.all(np.isfinite(mu[common_old])) or not np.all(np.isfinite(mu[trm])):
            raise SystemExit(f"{k}: non-finite predictions on scored rows")
        ah_t, aw_t = [], []
        for t in range(V.NTIER):
            m = trm & (tier == t)
            ah_t.append(V.fit_alpha(y_all[m], mu[m])["alpha"])
            aw_t.append(V.fit_alpha(Sw[wtier == t], V.window_sums(mu, wst)[wtier == t])["alpha"])
        ah = np.where(tv >= 0, np.array(ah_t)[np.clip(tv, 0, V.NTIER - 1)], 0.0)
        mv = mu[common_old]
        Vk = Vd[k] if k in Vd else np.random.default_rng(SEED + 500 + j).uniform(size=n_old)
        M = V.window_sums(mu, starts)
        e = S - M
        aW = np.array(aw_t)[wt]
        z = e / np.sqrt(M + aW * M ** 2)
        se = e.std(ddof=1) / np.sqrt(len(e))
        r = {"poisson_deviance": I.dev(y, mv), "mean_log_score_nb": V.nb_logscore(y, mv, ah),
             "calibration_slope_nb": V.calib_slope_nb(y, mv, ah), "pi90_coverage_nb": V.coverage_nb(y, mv, ah, Vk),
             "false_alarm_share": float(np.mean(np.abs(z) > 1.96)), "mean_sim_excess": float(e.mean()),
             "mean_sim_excess_ci95": [float(e.mean() - 1.96 * se), float(e.mean() + 1.96 * se)],
             "mean_pred": float(mv.mean()), "alpha_hourly_by_tier": ah_t, "alpha_window_by_tier": aw_t}
        r["criteria"] = {"slope_0.9_1.1": 0.9 <= r["calibration_slope_nb"] <= 1.1,
                         "coverage_0.87_0.93": 0.87 <= r["pi90_coverage_nb"] <= 0.93,
                         "false_alarms_3_7pct": 0.03 <= r["false_alarm_share"] <= 0.07,
                         "sim_excess_ci_contains_0": r["mean_sim_excess_ci95"][0] <= 0 <= r["mean_sim_excess_ci95"][1]}
        r["meets_all_criteria_except_deviance_rank"] = bool(all(r["criteria"].values()))
        r["by_volume_tier"] = {int(t): {"rows": int(np.sum(tv == t)), "obs_over_exp": float(y[tv == t].sum() / mv[tv == t].sum()),
                                        "calibration_slope_nb": V.calib_slope_nb(y[tv == t], mv[tv == t], ah[tv == t])}
                               for t in range(V.NTIER)}
        Md = np.where(okd, wmat(mu, rows), np.nan)
        r["dev_all"] = dev_estimates(ws, Ydc, Md, Wb)
        r["dev_2024"] = dev_estimates(ws, Ydc, Md, Wb, keep_events=ev2024)
        if k in fits:
            r["fit"] = {kk: vv for kk, vv in fits[k].items() if kk != "permutation_importance"}
        models[k] = r
        log(k, json.dumps({x: r[x] for x in ("poisson_deviance", "calibration_slope_nb", "pi90_coverage_nb",
                                             "false_alarm_share")}), "SR", r["dev_all"]["SR"]["est"], "A",
            r["dev_all"]["A_per_100k"]["est"])
        res["models"] = models
        jdump(res, OUT)

    # reproduction of the stored validation results for T, G, L
    rep = {}
    for k in ("T", "G", "L"):
        st = v2["summary_table"][k]
        rep[k] = {"deviance": [st["poisson_deviance"], models[k]["poisson_deviance"]],
                  "slope": [st["calibration_slope_nb (decision)"], models[k]["calibration_slope_nb"]],
                  "coverage": [st["pi90_coverage_nb (decision)"], models[k]["pi90_coverage_nb"]],
                  "false_alarms": [st["pseudo_share_nb_window_tier (decision)"], models[k]["false_alarm_share"]]}
    res["reproduces_instrument_validity_v2"] = rep
    dr = json.load(open(os.path.join(DERIVED, "confirm-v2", "dryrun", "dryrun-c1.json")))["primary_dev"]
    la = models["L"]["dev_all"]
    res["reproduces_dryrun_c1_dev"] = {"outage_E": [dr["outage_E"], la["outage_E"]], "placebo_E": [dr["placebo_E"], la["comparison_E"]],
                                      "SR": [dr["SR"]["est"], la["SR"]["est"]], "A": [dr["A_per_100k"]["est"], la["A_per_100k"]["est"]]}
    res["reproduction_ok"] = bool(all(abs(a - b) <= 1e-9 * max(1.0, abs(a)) for r in rep.values() for a, b in r.values()))
    res["dev_reproduction_ok"] = bool(all(abs(a - b) <= 1e-6 * max(1.0, abs(a))
                                          for a, b in res["reproduces_dryrun_c1_dev"].values()))

    # L_refit only checks that the pipeline reproduces L, so it is not a separate model in the comparisons
    cmp = [k for k in names if k != "L_refit"]
    learned = [k for k in cmp if k != "T"]

    def across(block):
        srs = {k: models[k][block]["SR"]["est"] for k in cmp}
        aas = {k: models[k][block]["A_per_100k"]["est"] for k in cmp}
        return {
            "SR_range": [min(srs.values()), max(srs.values())], "A_range": [min(aas.values()), max(aas.values())],
            "SR_max_over_min": max(srs.values()) / min(srs.values()),
            "A_max_over_min": max(aas.values()) / min(aas.values()),
            "SR_range_learned": [min(srs[k] for k in learned), max(srs[k] for k in learned)],
            "A_range_learned": [min(aas[k] for k in learned), max(aas[k] for k in learned)],
            "spearman_abs_log_SR_dev_vs_abs_slope_error": spearman(
                [abs(np.log(srs[k] / srs["L"])) for k in cmp if k != "L"],
                [abs(1 - models[k]["calibration_slope_nb"]) for k in cmp if k != "L"]),
            "spearman_abs_log_A_dev_vs_abs_slope_error": spearman(
                [abs(np.log(aas[k] / aas["L"])) for k in cmp if k != "L"],
                [abs(1 - models[k]["calibration_slope_nb"]) for k in cmp if k != "L"])}

    res["summary"] = {
        "models": cmp, "n_models": len(cmp), "dev_all": across("dev_all"), "dev_2024": across("dev_2024"),
        "meets_all_criteria": [k for k in cmp if models[k]["meets_all_criteria_except_deviance_rank"]],
        "deviance_rank": sorted(cmp, key=lambda k: models[k]["poisson_deviance"])}
    if "L_refit" in fits:
        res["permutation_importance_L"] = fits["L_refit"].get("permutation_importance")
    res["status"] = "completed"
    res["secs"] = round(time.time() - t0, 1)
    jdump(res, OUT)
    log("done", res["secs"], "s; reproduction_ok", res["reproduction_ok"])


THREE_DAY_K = np.arange(-6, 73)
OUT_A1 = os.path.join(OUTD, "ml-benchmark-amendment1.json")


def window_sums_by_event(ws, Y, M, ks, tier_w):
    """Per-event sums for outage (O, E by tier) and comparison (O, E by tier) windows over hours ks; C1's floor."""
    kk = np.searchsorted(KS, ks)
    O = np.nansum(Y[:, kk], 1)
    has = (np.isfinite(Y[:, kk]) & np.isfinite(M[:, kk])).any(1)
    E = np.where(has, np.maximum(np.nansum(M[:, kk], 1), 0.01), 0.0)
    ev = np.array(sorted(ws.event_id[ws.role == "O"].unique()))
    ei = ws.event_id.map({e: i for i, e in enumerate(ev)}).values
    isO = (ws.role == "O").values
    nt = V.NTIER + 1  # the last bucket holds windows whose county has no training-mean tier
    tier_w = np.where(tier_w < 0, V.NTIER, tier_w)
    s = {"Oo": np.zeros(len(ev)), "Oc": np.zeros(len(ev)), "N": np.zeros(len(ev)),
         "Eo": np.zeros((nt, len(ev))), "Ec": np.zeros((nt, len(ev))), "Oc_t": np.zeros((nt, len(ev)))}
    np.add.at(s["Oo"], ei[isO], O[isO])
    np.add.at(s["Oc"], ei[~isO], O[~isO])
    np.add.at(s["N"], ei[isO], ws.peak_out.values[isO])
    for t in range(nt):
        mo, mc = isO & (tier_w == t), ~isO & (tier_w == t)
        np.add.at(s["Eo"][t], ei[mo], E[mo])
        np.add.at(s["Ec"][t], ei[mc], E[mc])
        np.add.at(s["Oc_t"][t], ei[mc], O[mc])
    return ev, s


def a1_estimates(ev, s, W, keep_events=None):
    keep = np.ones(len(ev)) if keep_events is None else np.isin(ev, keep_events).astype(float)
    Wk = W * keep[None, :]
    one = keep

    def est(w):
        Oo, Oc, N = w @ s["Oo"], w @ s["Oc"], w @ s["N"]
        Eo_t, Ec_t, Oc_t = w @ s["Eo"].T, w @ s["Ec"].T, w @ s["Oc_t"].T
        Eo, Ec = Eo_t.sum(-1), Ec_t.sum(-1)
        rho = Oc / Ec
        sr = (Oo / Eo) / rho
        a = 1e5 * (Oo - rho * Eo) / N
        rho_t = np.where(Ec_t > 0, Oc_t / np.where(Ec_t > 0, Ec_t, 1.0), rho[..., None] if np.ndim(rho) else rho)
        adj = (rho_t * Eo_t).sum(-1)
        return {"SR": sr, "A": a, "rho": rho, "A_max": 1e5 * Oo / N, "SR_strat": Oo / adj,
                "A_strat": 1e5 * (Oo - adj) / N, "Eo_t": Eo_t, "Ec_t": Ec_t, "rho_t": rho_t}

    p = est(one)
    b = est(Wk)
    pc = lambda x: [float(np.nanpercentile(x, 2.5)), float(np.nanpercentile(x, 97.5))]  # noqa: E731
    out = {"events": int(keep.sum()), "outage_O": float(one @ s["Oo"]), "comparison_O": float(one @ s["Oc"]),
           "outage_E": float(p["Eo_t"].sum()), "comparison_E": float(p["Ec_t"].sum()), "dose": float(one @ s["N"]),
           "rho": float(p["rho"]), "A_max": float(p["A_max"]),
           "identity_abs_diff": float(abs(p["A"] - p["A_max"] * (1 - 1 / p["SR"]))),
           "rho_by_tier": [float(x) for x in p["rho_t"]],
           "outage_E_share_by_tier": [float(x) for x in p["Eo_t"] / p["Eo_t"].sum()],
           "comparison_E_share_by_tier": [float(x) for x in p["Ec_t"] / p["Ec_t"].sum()]}
    for k in ("SR", "A", "SR_strat", "A_strat"):
        out[k] = {"est": float(p[k]), "ci95": pc(b[k])}
    return out


def run_amend1():
    """Amendment 1 of research/ml-benchmark-plan.md: identity check, three-day window, deviance correlation,
    volume-stratified comparison ratio. Saved predictions only; no refit, no confirmatory block."""
    t0 = time.time()
    base = json.load(open(OUT))
    res = {"label": LABEL + "; amendment 1", "plan": "research/ml-benchmark-plan.md (Amendment 1)",
           "status": "running"}
    pn = pd.read_parquet(PANEL, columns=["fips", "hour", "y", "nonout", "eligible", "heldout_week"])
    train, val = I.split(pn)
    ws, Xd, Sd, rows = dev_windows(pn)
    pr = pd.read_parquet(PREDS, columns=["muTf", "muG", "muL"])
    mus = {"T": pr.muTf.values.astype(float), "G": pr.muG.values.astype(float), "L": pr.muL.values.astype(float)}
    cmp = base["summary"]["models"]
    for n in cmp:
        if n not in mus:
            mus[n] = np.load(os.path.join(XB, f"{n}.npy")).astype(float)
    cm = pn.loc[train].groupby("fips").y.mean()
    q = np.quantile(cm.values, [0.25, 0.5, 0.75])
    tier_c = pd.Series(np.searchsorted(q, cm.values, side="right"), index=cm.index)
    uf = np.unique(pn.fips.values)
    tier_w = pd.Series(uf[ws.ci.values]).map(tier_c).fillna(-1).astype(int).values
    res["windows_without_tier"] = int((tier_w < 0).sum())
    ev_all = np.array(sorted(ws.event_id[ws.role == "O"].unique()))
    rngb = np.random.default_rng(SEED + 9100)
    Wb = np.stack([np.bincount(rngb.integers(len(ev_all), size=len(ev_all)), minlength=len(ev_all)).astype(float)
                   for _ in range(2000)])
    yr = ws[ws.role == "O"].groupby("event_id").year.min()
    ev2024 = yr[yr == 2024].index.values
    Yd = Xd["L"] + Sd["L"]
    okd = np.isfinite(Yd) & np.all([np.isfinite(wmat(mus[k], rows)) for k in cmp], 0)
    Ydc = np.where(okd, Yd, np.nan)
    windows = {"onset": ONSET_K, "three_day": THREE_DAY_K}
    models = {}
    for k in cmp:
        Md = np.where(okd, wmat(mus[k], rows), np.nan)
        models[k] = {}
        for wn, ks in windows.items():
            ev, s = window_sums_by_event(ws, Ydc, Md, ks, tier_w)
            assert np.array_equal(ev, ev_all)
            models[k][wn] = {"all": a1_estimates(ev, s, Wb), "2024": a1_estimates(ev, s, Wb, ev2024)}
        log(k, {wn: (round(models[k][wn]["all"]["SR"]["est"], 3), round(models[k][wn]["all"]["A"]["est"], 3))
                for wn in windows})
    chk = models["L"]["onset"]["all"]
    ref = base["models"]["L"]["dev_all"]
    res["reproduces_onset_L"] = {"SR": [ref["SR"]["est"], chk["SR"]["est"]], "A": [ref["A_per_100k"]["est"], chk["A"]["est"]],
                                 "SR_ci95": [ref["SR"]["ci95"], chk["SR"]["ci95"]]}
    res["reproduction_ok"] = bool(abs(ref["SR"]["est"] - chk["SR"]["est"]) < 1e-9 and
                                  abs(ref["A_per_100k"]["est"] - chk["A"]["est"]) < 1e-9 and
                                  np.allclose(ref["SR"]["ci95"], chk["SR"]["ci95"]))
    dev = {k: base["models"][k]["poisson_deviance"] for k in cmp}
    slope_err = {k: abs(1 - base["models"][k]["calibration_slope_nb"]) for k in cmp}
    others = [k for k in cmp if k != "L"]
    summ = {}
    for wn in windows:
        for blk in ("all", "2024"):
            srs = {k: models[k][wn][blk]["SR"]["est"] for k in cmp}
            aas = {k: models[k][wn][blk]["A"]["est"] for k in cmp}
            srs_s = {k: models[k][wn][blk]["SR_strat"]["est"] for k in cmp}
            aas_s = {k: models[k][wn][blk]["A_strat"]["est"] for k in cmp}
            dl = [abs(np.log(srs[k] / srs["L"])) for k in others]
            summ[f"{wn}_{blk}"] = {
                "SR_range": [min(srs.values()), max(srs.values())], "A_range": [min(aas.values()), max(aas.values())],
                "SR_argmin_argmax": [min(srs, key=srs.get), max(srs, key=srs.get)],
                "A_argmin_argmax": [min(aas, key=aas.get), max(aas, key=aas.get)],
                "SR_max_over_min": max(srs.values()) / min(srs.values()),
                "A_max_over_min": max(aas.values()) / min(aas.values()) if min(aas.values()) > 0 else None,
                "A_max_minus_min": max(aas.values()) - min(aas.values()),
                "SR_strat_range": [min(srs_s.values()), max(srs_s.values())],
                "A_strat_range": [min(aas_s.values()), max(aas_s.values())],
                "identity_max_abs_diff": max(models[k][wn][blk]["identity_abs_diff"] for k in cmp),
                "spearman_abs_log_SR_dev_vs_deviance": spearman(dl, [dev[k] for k in others]),
                "spearman_abs_log_SR_dev_vs_abs_slope_error": spearman(dl, [slope_err[k] for k in others]),
                "spearman_perm_vs_deviance": spearman_perm(dl, [dev[k] for k in others]),
                "spearman_perm_vs_abs_slope_error": spearman_perm(dl, [slope_err[k] for k in others])}
    res["models"] = models
    res["summary"] = summ
    res["status"] = "completed"
    res["secs"] = round(time.time() - t0, 1)
    jdump(res, OUT_A1)
    log("done", res["secs"], "s; reproduction_ok", res["reproduction_ok"])


def run_probe():
    pn, train, val = load_panel()
    ws, Xd, Sd, rows = dev_windows(pn)
    mL = pd.read_parquet(PREDS, columns=["muL"]).muL.values.astype(float)
    ML = wmat(mL, rows)
    ok = np.isfinite(Sd["L"])
    print({"rows": len(pn), "train": int(train.sum()), "val": int(val.sum()), "windows": len(ws),
           "map_max_abs_diff": float(np.max(np.abs(ML[ok] - Sd["L"][ok]))), "map_cells": int(ok.sum()),
           "missing_share_train": {c: float(pn[c].isna().values[train].mean()) for c in LF},
           "dev_events": int(ws[ws.role == "O"].event_id.nunique()),
           "dev_events_2024": int(ws[ws.role == "O"].groupby("event_id").year.min().eq(2024).sum()),
           "dev_peak_out_sum": float(ws.loc[ws.role == "O", "peak_out"].sum()),
           "pred_rows": int(pred_mask(pn, train, val, rows).sum())})


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "probe"
    if cmd == "probe":
        run_probe()
    elif cmd == "fit":
        run_fit(sys.argv[2:] or ORDER)
    elif cmd == "eval":
        run_eval()
    elif cmd == "amend1":
        run_amend1()
    else:
        raise SystemExit(__doc__)
