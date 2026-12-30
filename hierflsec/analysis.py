"""Turn a run folder into the numbers a paper table needs.

Detection quality is reported threshold-free: AUC of the defence's suspicion scores
against ground truth (child is malicious if the update it sent in that round carries an
attack: it is an attack target, or an attacker below it was sampled and not filtered out).
AUC is computed per aggregation (one server, one round) and averaged, so that score scales that drift across rounds do not distort it. AUC = 0.5 is chance; AUC < 0.5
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


# ---------------------------------------------------------------- paired comparisons
def sign_flip_test(diffs, n_mc: int = 100_000, seed: int = 0) -> float:
    """Two-sided paired sign-flip permutation test of mean(diffs) = 0.

    Exact (all 2^n sign patterns) for n <= 16, Monte Carlo otherwise. Note the floor on the
    exact p-value: with n pairs the smallest possible p is 2 / 2^n, so 3 seeds can never give
    p < 0.05 (min 0.25), 5 seeds give at least 0.0625, and 6 seeds are the minimum for 0.05.
    """
    d = np.asarray([v for v in diffs if not pd.isna(v)], float)
    n = len(d)
    if n == 0:
        return float("nan")
    obs = abs(d.mean())
    if np.allclose(d, 0):
        return 1.0
    if n <= 16:
        signs = ((np.arange(2 ** n)[:, None] >> np.arange(n)) & 1) * 2 - 1
    else:
        signs = np.random.default_rng(seed).choice([-1, 1], size=(n_mc, n))
    null = np.abs((signs * d).mean(axis=1))
    return float(np.mean(null >= obs - 1e-12))


def holm(pvals):
    """Holm step-down adjustment; nan p-values stay nan and do not count."""
    p = np.asarray(pvals, float)
    out = np.full_like(p, np.nan)
    idx = [i for i in np.argsort(p) if not np.isnan(p[i])]
    m, running = len(idx), 0.0
    for k, i in enumerate(idx):
        running = max(running, min(1.0, (m - k) * p[i]))
        out[i] = running
    return out


def default_compare_metrics(columns):
    cols = [c for c in ("final_mr", "final_accuracy") if c in columns]
    cols += [c for c in columns if c.startswith("final_") and c.endswith("asr")]
    return list(dict.fromkeys(cols))


def paired_compare(per_a: pd.DataFrame, per_b: pd.DataFrame, metrics=None, a="A", b="B") -> pd.DataFrame:
    """Compare two sets of runs matched by seed: difference = b - a, per metric.

    per_a / per_b: rows with a `seed` column and metric columns (per_run.csv of one variant).
    Returns one row per metric with the mean of each side, the paired mean difference and its
    95% CI, paired Cohen's dz, the sign-flip p-value, and the Holm-adjusted p-value across the
    metrics compared here (one family).
    """
    A = per_a.drop_duplicates("seed").set_index("seed")
    B = per_b.drop_duplicates("seed").set_index("seed")
    seeds = sorted(set(A.index) & set(B.index))
    if not seeds:
        raise ValueError("no common seeds: paired comparison needs the same seeds on both sides")
    metrics = metrics or default_compare_metrics([c for c in A.columns if c in B.columns])
    rows = []
    for m in metrics:
        if m not in A.columns or m not in B.columns:
            continue
        d = (B.loc[seeds, m] - A.loc[seeds, m]).astype(float).to_numpy()
        mean_d, half = ci95(d)
        sd = np.std(d, ddof=1) if len(d) > 1 else np.nan
        rows.append({"metric": m, "n_pairs": len(seeds), f"mean_{a}": float(A.loc[seeds, m].mean()),
                     f"mean_{b}": float(B.loc[seeds, m].mean()), "diff_mean": mean_d, "diff_ci95": half,
                     "dz": float(mean_d / sd) if sd and not np.isnan(sd) and sd > 0 else np.nan,
                     "p_signflip": sign_flip_test(d)})
    out = pd.DataFrame(rows)
    if len(out):
        out["p_holm"] = holm(out["p_signflip"])
        out.attrs["seeds"] = seeds
    return out


def paired_markdown(tab: pd.DataFrame, a: str, b: str) -> list[str]:
    """Markdown lines for a paired_compare table (values in percentage points for rates)."""
    L = [f"| metric | {a} | {b} | {b} − {a} (95% CI) | dz | p | p (Holm) |", "|---|---|---|---|---|---|---|"]
    for _, r in tab.iterrows():
        ci = "" if pd.isna(r["diff_ci95"]) else f" ± {100*r['diff_ci95']:.2f}"
        dz = "–" if pd.isna(r["dz"]) else f"{r['dz']:.2f}"
        L.append(f"| {r['metric'].replace('final_', '')} | {100*r[f'mean_{a}']:.2f} | {100*r[f'mean_{b}']:.2f} | "
                 f"{100*r['diff_mean']:+.2f}{ci} | {dz} | {r['p_signflip']:.3g} | {r['p_holm']:.3g} |")
    n = int(tab["n_pairs"].iloc[0]) if len(tab) else 0
    L.append(f"\nPaired by seed (n = {n}). p: exact two-sided sign-flip permutation test; "
             f"Holm across the {len(tab)} metrics above. With n pairs the smallest possible p is "
             f"{2 / 2**n:.3g}" + (" — too few seeds for p < 0.05 (use 6 or more)." if n and 2 / 2**n >= 0.05 else "."))
    return L
