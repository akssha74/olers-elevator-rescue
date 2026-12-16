"""Poisson estimators: sparse-design IRLS (instrument G, CO arm) and PPML with two high-dimensional fixed effects
by weighted alternating projections (E1-FE)."""
import numpy as np
import scipy.sparse as sp


def irls(X, y, offset=None, maxit=50, tol=1e-9, ridge=1e-8):
    """Poisson GLM, log link. X: scipy.sparse CSR (include intercept column). Returns beta, mu."""
    n, k = X.shape
    off = np.zeros(n) if offset is None else offset
    mu = np.full(n, max(y.mean(), 1e-6)) if offset is None else (y + y.mean()) / 2 + 1e-6
    eta = np.log(mu)
    beta = np.zeros(k)
    dev_old = np.inf
    Xt = X.T.tocsr()
    for it in range(maxit):
        z = eta - off + (y - mu) / mu
        W = sp.diags(mu)
        A = (Xt @ W @ X).toarray() + ridge * np.eye(k)
        b = Xt @ (mu * z)
        beta = np.linalg.solve(A, b)
        eta = X @ beta + off
        eta = np.clip(eta, -30, 30)
        mu = np.exp(eta)
        with np.errstate(divide="ignore", invalid="ignore"):
            dev = 2 * np.sum(np.where(y > 0, y * np.log(y / mu), 0) - (y - mu))
        if abs(dev_old - dev) / (abs(dev) + 1e-9) < tol:
            break
        dev_old = dev
    return beta, mu, it + 1


def _demean(v, w, groups, sums_w, tol=1e-9, maxit=5000):
    """Weighted alternating projections of columns of v on the FE groups (list of int arrays)."""
    v = v.copy()
    for it in range(maxit):
        delta = 0.0
        for g, sw in zip(groups, sums_w):
            for j in range(v.shape[1]):
                m = np.bincount(g, weights=w * v[:, j], minlength=len(sw)) / sw
                v[:, j] -= m[g]
                delta = max(delta, np.abs(m).max())
        if delta < tol:
            break
    return v


def drop_separated(y, groups):
    """Iteratively drop observations in FE groups whose outcome is all zero."""
    keep = np.ones(len(y), bool)
    while True:
        changed = False
        for g in groups:
            s = np.bincount(g[keep], weights=y[keep], minlength=g.max() + 1)
            bad = keep & (s[g] == 0)
            if bad.any():
                keep &= ~bad
                changed = True
        if not changed:
            return keep


def ppml_hdfe(y, X, fe, cluster, maxit=100, tol=1e-8):
    """PPML with FEs (list of int arrays). Returns beta, cluster-robust se, n used."""
    keep = drop_separated(y, fe)
    y, X, cluster = y[keep], X[keep], cluster[keep]
    groups = [np.unique(g[keep], return_inverse=True)[1] for g in fe]
    mu = (y + y.mean()) / 2
    eta = np.log(mu)
    dev_old = np.inf
    for it in range(maxit):
        z = eta + (y - mu) / mu
        w = mu
        sums_w = [np.bincount(g, weights=w) for g in groups]
        V = _demean(np.column_stack([z, X]), w, groups, sums_w)
        zt, Xt = V[:, 0], V[:, 1:]
        XtW = Xt.T * w
        beta = np.linalg.solve(XtW @ Xt, XtW @ zt)
        e = zt - Xt @ beta
        eta = z - e
        mu = np.exp(np.clip(eta, -30, 30))
        dev = 2 * np.sum(np.where(y > 0, y * np.log(np.where(y > 0, y, 1) / mu), 0) - (y - mu))
        if abs(dev_old - dev) / (abs(dev) + 1e-9) < tol:
            break
        dev_old = dev
    bread = np.linalg.inv((Xt.T * mu) @ Xt)
    sc = Xt * (y - mu)[:, None]
    cl = np.unique(cluster, return_inverse=True)[1]
    S = np.zeros((cl.max() + 1, X.shape[1]))
    for j in range(X.shape[1]):
        S[:, j] = np.bincount(cl, weights=sc[:, j])
    G = cl.max() + 1
    meat = S.T @ S * G / (G - 1)
    V = bread @ meat @ bread
    return beta, np.sqrt(np.diag(V)), int(keep.sum()), it + 1
