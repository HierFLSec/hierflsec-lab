"""Model Discrepancy Score.

mds_v1_matrix: the MDS of Alqattan et al. (High-Confidence Computing, 2025):
  four pairwise metrics (cosine, Euclidean, Pearson, Jensen-Shannon), each normalised
  to [0,1], combined by RMS. Open choices are parameters (see `jsd_transform`, `on`).

"""
from __future__ import annotations
import numpy as np
import torch


# ---------------- v1 ----------------
def _to_prob(v: np.ndarray, how: str) -> np.ndarray:
    if how == "softmax":
        e = np.exp(v - v.max())
        return e / e.sum()
    if how == "abs_norm":
        a = np.abs(v)
        return a / a.sum()
    if how == "shift_norm":
        a = v - v.min()
        return a / a.sum()
    raise ValueError(how)


def _jsd(p, q):
    m = 0.5 * (p + q)
    def kl(a, b):
        mask = a > 0
        return np.sum(a[mask] * np.log2(a[mask] / b[mask]))
    return 0.5 * kl(p, m) + 0.5 * kl(q, m)   # base 2 -> range [0, 1]


def mds_v1_matrix(vectors, jsd_transform="softmax"):
    """vectors: list of 1-D arrays (weights or updates). Returns dict of n x n matrices."""
    V = np.stack([np.asarray(v, dtype=np.float64) for v in vectors])
    n = len(V)
    cos_n = np.zeros((n, n)); euc = np.zeros((n, n)); pear_n = np.zeros((n, n)); jsd = np.zeros((n, n))
    norms = np.linalg.norm(V, axis=1) + 1e-12
    C = V - V.mean(1, keepdims=True)
    cn = np.linalg.norm(C, axis=1) + 1e-12
    P = [_to_prob(v, jsd_transform) for v in V]
    for i in range(n):
        for j in range(i + 1, n):
            cos = V[i] @ V[j] / (norms[i] * norms[j])
            r = C[i] @ C[j] / (cn[i] * cn[j])
            vals = (1 - (cos + 1) / 2, np.linalg.norm(V[i] - V[j]), 1 - abs(r), _jsd(P[i], P[j]))
            for M, val in zip((cos_n, euc, pear_n, jsd), vals):
                M[i, j] = M[j, i] = val
    iu = np.triu_indices(n, 1)
    if n > 1:
        lo, hi = euc[iu].min(), euc[iu].max()
        euc_n = (euc - lo) / (hi - lo) if hi > lo else np.zeros_like(euc)
        np.fill_diagonal(euc_n, 0)
    else:
        euc_n = euc
    mds = np.sqrt((cos_n ** 2 + euc_n ** 2 + pear_n ** 2 + jsd ** 2) / 4)
    return {"cosine": cos_n, "euclidean": euc_n, "pearson": pear_n, "jsd": jsd, "mds": mds}


def kmeans2_minority(X, rng, iters=50):
    """PCA(2) + k-means(k=2), as in Alqattan et al. 2025. Returns boolean mask of the smaller cluster.
    NOTE: k-means always returns two clusters, even with no attacker (known limitation)."""
    X = X - X.mean(0)
    U, S, Vt = np.linalg.svd(X, full_matrices=False)
    Z = X @ Vt[:2].T
    best = None
    for _ in range(10):
        c = Z[rng.choice(len(Z), 2, replace=False)]
        for _ in range(iters):
            lab = np.argmin(((Z[:, None] - c[None]) ** 2).sum(-1), 1)
            newc = np.array([Z[lab == k].mean(0) if np.any(lab == k) else c[k] for k in range(2)])
            if np.allclose(newc, c):
                break
            c = newc
        wcss = sum(((Z[lab == k] - c[k]) ** 2).sum() for k in range(2))
        if best is None or wcss < best[0]:
            best = (wcss, lab)
    lab = best[1]
    minority = 0 if (lab == 0).sum() < (lab == 1).sum() else 1
    return lab == minority


def silhouette(X, labels):
    """Mean silhouette score (Euclidean), used to judge the clustering."""
    X = np.asarray(X, float)
    D = np.sqrt(((X[:, None] - X[None]) ** 2).sum(-1))
    s = []
    for i in range(len(X)):
        same = labels == labels[i]
        same[i] = False
        other = ~(labels == labels[i])
        if not same.any() or not other.any():
            s.append(0.0)
            continue
        a, b = D[i, same].mean(), D[i, other].mean()
        s.append((b - a) / max(a, b))
    return float(np.mean(s))


def pca2(X):
    X = np.asarray(X, float)
    X = X - X.mean(0)
    _, _, Vt = np.linalg.svd(X, full_matrices=False)
    return X @ Vt[:2].T
