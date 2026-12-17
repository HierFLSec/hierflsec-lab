"""Turn a run folder into the numbers a paper table needs.

Detection quality is reported threshold-free: AUC of the defence's suspicion scores
against ground truth (child is malicious if it, or any node below it, is an attack
target). AUC is computed per aggregation (one server, one round) and averaged, so that
score scales that drift across rounds do not distort it. AUC = 0.5 is chance; AUC < 0.5
means the score ranks attackers as LESS suspicious than benign children.
"""
from __future__ import annotations
import os
import numpy as np
import pandas as pd


def auc(scores, labels):
    """Mann-Whitney AUC with tie handling. Returns nan if only one class is present."""
    s = np.asarray(scores, float)
    l = np.asarray(labels, bool)
    npos, nneg = l.sum(), (~l).sum()
    if npos == 0 or nneg == 0:
        return float("nan")
    ranks = pd.Series(s).rank(method="average").to_numpy()
    return float((ranks[l].sum() - npos * (npos + 1) / 2) / (npos * nneg))


def summarize_run(run_dir: str) -> dict:
    g = pd.read_csv(os.path.join(run_dir, "global.csv"))
    last = g.iloc[-1]
    out = {"final_accuracy": last["accuracy"], "final_mr": last.get("mr", 1 - last["accuracy"]), "final_loss": last["loss"]}
    for c in g.columns:
        if c.endswith("asr"):
            out[f"final_{c}"] = last[c]
    ap = os.path.join(run_dir, "aggregations.csv")
    a = pd.read_csv(ap) if os.path.exists(ap) else pd.DataFrame(columns=["level"])
    for lvl, d in a.groupby("level"):
        pos = d["n_malicious"].sum()
        neg = (d["n_children"] - d["n_malicious"]).sum()
        out[f"L{lvl}_tpr"] = d["tp"].sum() / pos if pos else np.nan
        out[f"L{lvl}_fpr"] = d["fp"].sum() / neg if neg else np.nan
        out[f"L{lvl}_t_agg_ms"] = 1000 * d["t_agg_s"].mean()
    sp = os.path.join(run_dir, "scores.csv")
    if os.path.exists(sp):
        s = pd.read_csv(sp)
        for lvl, d in s.groupby("level"):
            per = [auc(x["score"], x["malicious"]) for _, x in d.groupby(["global_round", "local_round", "server"])]
            per = [v for v in per if not np.isnan(v)]
            out[f"L{lvl}_auc"] = float(np.mean(per)) if per else np.nan
    out["sim_time_s"] = g["sim_round_time_s"].sum()
    for c in g.columns:                                   # per-class recall at the last round
        if c.startswith("recall_"):
            out[f"final_{c}"] = last[c]
    rj = os.path.join(run_dir, "run.json")
    if os.path.exists(rj):
        import json
        meta = json.load(open(rj, encoding="utf-8"))
        out["wall_time_s"] = meta.get("wall_time_s", np.nan)
    return out


def ci95(x):
    """Mean and half-width of a 95% t-interval (nan half-width for n < 2)."""
    x = np.asarray([v for v in x if not pd.isna(v)], float)
    n = len(x)
    if n == 0:
        return np.nan, np.nan
    if n < 2:
        return float(x.mean()), np.nan
    try:
        from scipy.stats import t
        q = t.ppf(0.975, n - 1)
    except ImportError:
        q = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306,
             9: 2.262}.get(n - 1, 2.0)
    return float(x.mean()), float(q * x.std(ddof=1) / np.sqrt(n))


def mds_analysis(run_dir: str, regions: dict | None = None, round_: int = 0) -> dict:
    """The three MDS analyses (temporal, spatial, clustering) from a run's saved matrices:
      temporal   mean pairwise MDS per global round (mds.csv)
      spatial    pairwise MDS within vs between regions, at one round (default the first)
      clustering PCA(2) + k-means(k=2) on each edge's row of the MDS matrix + silhouette
    `regions` maps region name -> list of edge names (default: the edges' parents, which
    are the regional servers in a 4-level topology)."""
    import json
    from . import mds as M
    from .topology import build_topology
    out = {}
    out["temporal"] = pd.read_csv(os.path.join(run_dir, "mds.csv"))
    z = np.load(os.path.join(run_dir, "matrices", f"mds_g{round_}.npz"), allow_pickle=False)
    names = [str(n) for n in z["names"]]
    D = z["mds"]
    if regions is None:
        cfg = json.load(open(os.path.join(run_dir, "run.json"), encoding="utf-8"))["config"]
        regions = cfg.get("analysis", {}).get("regions")
        if regions is None:
            root = build_topology(cfg)
            parent = {n.name: n.parent.name for n in root.walk() if n.parent is not None}
            regions = {}
            for n in names:
                regions.setdefault(parent[n], []).append(n)
    reg_of = {e: r for r, es in regions.items() for e in es}
    rows = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            ri, rj = reg_of.get(names[i]), reg_of.get(names[j])
            rows.append({"edge_a": names[i], "edge_b": names[j], "region_a": ri, "region_b": rj,
                         "kind": "intra" if ri == rj else "inter", "mds": D[i, j]})
    out["spatial"] = pd.DataFrame(rows)
    Z = M.pca2(D)
    rng = np.random.default_rng(0)
    lab = M.kmeans2_minority(D, rng).astype(int)
    out["clustering"] = pd.DataFrame({"edge": names, "pc1": Z[:, 0], "pc2": Z[:, 1], "cluster": lab,
                                      "region": [reg_of.get(n) for n in names]})
    out["silhouette"] = M.silhouette(Z, lab)
    return out
