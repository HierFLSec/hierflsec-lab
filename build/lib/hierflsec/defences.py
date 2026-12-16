"""Aggregation rules (defences), placeable at any server level.

Every rule receives the children's updates (`deltas`, flat tensors) and returns the
combined update plus an info dict:
    "flagged": [names]        children the rule excluded (for TPR / FPR)
    "scores":  {name: float}  suspicion per child, HIGHER = more suspicious (for AUC)

Rules here:
  fedavg        McMahan et al. 2017, weighted by number of samples
  mds_kmeans    MDS (Alqattan et al. 2025) + PCA + k-means(k=2), minority dropped
  median        coordinate-wise median, Yin et al. 2018
  trimmed_mean  coordinate-wise trimmed mean, Yin et al. 2018 (param beta)
  krum          Blanchard et al. 2017 (param f = assumed attackers)
  multi_krum    Blanchard et al. 2017 (params f, m)
  bulyan        El Mhamdi et al. 2018 (param f)
  norm_clip     norm clipping, Sun et al. 2019 (param max_norm or "median")
  geomed        geometric median / RFA, Pillutla et al. 2022 (Weiszfeld)
  foolsgold     Fung et al. 2020 (similarity of accumulated updates)

A new rule is one small class; see templates/my_defence.py.
"""
import numpy as np
import torch
from .hooks import Defence, register_defence, weighted_mean
from . import mds as M


def _keep(deltas, n_samples, names, mask_keep):
    """Weighted mean over kept children; returns (agg, flagged_names)."""
    keep = [i for i in range(len(deltas)) if mask_keep[i]] or list(range(len(deltas)))
    agg = weighted_mean([deltas[i] for i in keep], [n_samples[i] for i in keep])
    return agg, [names[i] for i in range(len(deltas)) if i not in keep]


def _pairwise_sq(deltas):
    X = torch.stack(deltas)
    return torch.cdist(X, X).pow(2)


def _f(params, n):
    f = params.get("f", max((n - 3) // 2, 0))
    return int(min(f, max(n - 3, 0)))


@register_defence("fedavg")
class FedAvg(Defence):
    """Weighted mean of the children's updates (McMahan et al. 2017)."""
    def aggregate(self, ctx, deltas, n_samples, names):
        return weighted_mean(deltas, n_samples), {}


@register_defence("median")
class Median(Defence):
    """Coordinate-wise median of the updates (Yin et al. 2018)."""
    def aggregate(self, ctx, deltas, n_samples, names):
        X = torch.stack(deltas)
        med = X.median(0).values
        score = (X - med).norm(dim=1)
        return med, {"scores": dict(zip(names, score.tolist()))}


@register_defence("trimmed_mean")
class TrimmedMean(Defence):
    """params: beta = fraction trimmed at EACH end (default 0.1)."""
    def aggregate(self, ctx, deltas, n_samples, names):
        X = torch.stack(deltas)
        n = len(deltas)
        k = int(np.floor(self.params.get("beta", 0.1) * n))
        k = min(k, (n - 1) // 2)
        S = X.sort(0).values
        agg = S[k:n - k].mean(0)
        score = (X - X.median(0).values).norm(dim=1)
        return agg, {"scores": dict(zip(names, score.tolist()))}


def _krum_scores(deltas, f):
    D = _pairwise_sq(deltas)
    n = len(deltas)
    k = max(n - f - 2, 1)
    return torch.stack([D[i][torch.arange(n) != i].sort().values[:k].sum() for i in range(n)])


@register_defence("krum")
class Krum(Defence):
    """params: f = number of attackers assumed (default (n-3)//2)."""
    def aggregate(self, ctx, deltas, n_samples, names):
        s = _krum_scores(deltas, _f(self.params, len(deltas)))
        best = int(s.argmin())
        return deltas[best], {"flagged": [nm for i, nm in enumerate(names) if i != best],
                              "scores": dict(zip(names, s.tolist()))}


@register_defence("multi_krum")
class MultiKrum(Defence):
    """params: f (attackers assumed), m (children kept, default n - f)."""
    def aggregate(self, ctx, deltas, n_samples, names):
        n = len(deltas)
        f = _f(self.params, n)
        s = _krum_scores(deltas, f)
        m = int(self.params.get("m", n - f))
        keep = set(s.argsort()[:max(m, 1)].tolist())
        agg, flagged = _keep(deltas, n_samples, names, [i in keep for i in range(n)])
        return agg, {"flagged": flagged, "scores": dict(zip(names, s.tolist()))}


@register_defence("bulyan")
class Bulyan(Defence):
    """Krum selection of n - 2f children, then coordinate-wise trimmed mean (drop f each end)."""
    def aggregate(self, ctx, deltas, n_samples, names):
        n = len(deltas)
        f = _f(self.params, n)
        idx, pool = [], list(range(n))
        while len(idx) < max(n - 2 * f, 1) and pool:
            s = _krum_scores([deltas[i] for i in pool], min(f, max(len(pool) - 3, 0)))
            idx.append(pool.pop(int(s.argmin())))
        X = torch.stack([deltas[i] for i in idx]).sort(0).values
        b = min(f, (len(idx) - 1) // 2)
        agg = X[b:len(idx) - b].mean(0)
        full = _krum_scores(deltas, f)
        return agg, {"flagged": [names[i] for i in range(n) if i not in idx],
                     "scores": dict(zip(names, full.tolist()))}


@register_defence("norm_clip")
class NormClip(Defence):
    """params: max_norm (float) or "median" (default: clip to the median norm)."""
    def aggregate(self, ctx, deltas, n_samples, names):
        norms = torch.stack([d.norm() for d in deltas])
        c = self.params.get("max_norm", "median")
        c = float(norms.median()) if c == "median" else float(c)
        clipped = [d * min(1.0, c / (float(nv) + 1e-12)) for d, nv in zip(deltas, norms)]
        return weighted_mean(clipped, n_samples), {"scores": dict(zip(names, norms.tolist()))}


@register_defence("geomed")
class GeoMed(Defence):
    """Geometric median by smoothed Weiszfeld iterations (RFA). params: iters, eps."""
    def aggregate(self, ctx, deltas, n_samples, names):
        X = torch.stack(deltas)
        w = torch.tensor(n_samples, dtype=torch.float32)
        z = weighted_mean(deltas, n_samples)
        for _ in range(int(self.params.get("iters", 10))):
            d = (X - z).norm(dim=1).clamp_min(self.params.get("eps", 1e-6))
            a = w / d
            z = (a[:, None] * X).sum(0) / a.sum()
        return z, {"scores": dict(zip(names, (X - z).norm(dim=1).tolist()))}


@register_defence("foolsgold")
class FoolsGold(Defence):
    """Down-weights children whose accumulated updates are too similar (Sybils).
    State (history) is kept per aggregating server."""
    def __init__(self, **params):
        super().__init__(**params)
        self.hist = {}

    def aggregate(self, ctx, deltas, n_samples, names):
        H = self.hist.setdefault(ctx.node, {})
        for nm, d in zip(names, deltas):
            H[nm] = H.get(nm, torch.zeros_like(d)) + d
        V = torch.stack([H[nm] for nm in names])
        V = V / V.norm(dim=1, keepdim=True).clamp_min(1e-12)
        cs = (V @ V.T).numpy() - np.eye(len(names))
        n = len(names)
        mx = cs.max(1)
        for i in range(n):
            for j in range(n):
                if i != j and mx[i] < mx[j]:
                    cs[i, j] *= mx[i] / mx[j]
        wv = np.clip(1 - cs.max(1), 0, 1)
        if wv.max() > 0:
            wv = wv / wv.max()
        wv[wv == 1] = 0.99
        wv = np.log(wv / (1 - wv) + 1e-12) + 0.5
        wv = np.clip(np.nan_to_num(wv, nan=0.0, posinf=1.0, neginf=0.0), 0, 1)
        if wv.sum() == 0:
            wv = np.ones(n)
        agg = (torch.stack(deltas) * torch.tensor(wv / wv.sum(), dtype=torch.float32)[:, None]).sum(0)
        return agg, {"flagged": [nm for nm, v in zip(names, wv) if v == 0],
                     "scores": dict(zip(names, (1 - wv).tolist()))}


@register_defence("mds_kmeans")
class MDSKMeans(Defence):
    """MDS (Alqattan et al. 2025) used as a filter: MDS matrix between children's models,
    PCA(2) + k-means(k=2), minority cluster dropped, FedAvg over the rest.
    params: on = "weights" (default) | "updates"; jsd_transform; decision = "kmeans" | "none".
    NOTE: k-means always splits in two, so with no attacker it still drops a cluster."""
    def aggregate(self, ctx, deltas, n_samples, names):
        base = ctx.extra.get("parent_weights", 0)
        on = self.params.get("on", "weights")
        vecs = [((base + d) if on == "weights" else d).numpy() for d in deltas]
        mats = M.mds_v1_matrix(vecs, self.params.get("jsd_transform", "softmax"))
        n = len(deltas)
        drop = np.zeros(n, bool)
        if self.params.get("decision", "kmeans") == "kmeans" and n >= 4:
            drop = M.kmeans2_minority(mats["mds"], ctx.rng)
        agg, flagged = _keep(deltas, n_samples, names, ~drop)
        score = mats["mds"].sum(1) / max(n - 1, 1)
        return agg, {"flagged": flagged, "scores": dict(zip(names, score.tolist())), "matrices": mats}
