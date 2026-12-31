"""Results logger: everything needed to rebuild Q1 tables without re-running.

Output folder (one per run):
  run.json          config, config SHA-256, seed, library versions, timings, peak memory
  global.csv        per global round: accuracy, loss, ASR, per-class recall
  nodes.csv         per node per round: role, malicious, samples, train time, bytes, update norm
  aggregations.csv  per server aggregation: defence, T_agg, children, flagged, TP/FP, sim time
                    "malicious" = the update sent in that round carries an attack;
                    "has_attacker" = there is an attacker at or below the node, sampled or not
  scores.csv        per child per aggregation: defence suspicion score + ground truth (for AUC)
  mds.csv           per global round: mean pairwise MDS v1 (and each metric) between edge servers
  matrices/*.npz    (optional) MDS / feature matrices per aggregation
"""
from __future__ import annotations
import csv, hashlib, json, os, platform, time
import numpy as np


def config_hash(cfg: dict) -> str:
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, default=str).encode()).hexdigest()


def _peak_rss_mb():
    """Peak memory of this process in MB, on Linux/Mac (resource) and Windows (psutil, if present)."""
    try:
        import resource, sys
        r = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return r / 1024 / (1024 if sys.platform == "darwin" else 1)    # Mac reports bytes, Linux KB
    except ImportError:                                                 # Windows has no `resource`
        try:
            import psutil
            mi = psutil.Process().memory_info()
            return getattr(mi, "peak_wset", mi.rss) / 2**20
        except Exception:
            return None


class Logger:
    def __init__(self, cfg):
        out = cfg.get("output", {}).get("dir", "runs")
        name = cfg.get("name", "exp")
        h = config_hash(cfg)
        self.dir = os.path.join(out, f"{name}_seed{cfg['seed']}_{h[:8]}")
        os.makedirs(self.dir, exist_ok=True)
        self.save_matrices = cfg.get("output", {}).get("save_matrices", False)
        if self.save_matrices:
            os.makedirs(os.path.join(self.dir, "matrices"), exist_ok=True)
        self.rows = {"global": [], "nodes": [], "aggregations": [], "scores": [], "mds": []}
        import torch
        self.meta = {"config": cfg, "config_sha256": h, "seed": cfg["seed"],
                     "versions": {"python": platform.python_version(), "torch": torch.__version__,
                                  "numpy": np.__version__},
                     "platform": platform.platform(), "start": time.strftime("%Y-%m-%dT%H:%M:%S")}

    def log(self, table, **row):
        self.rows[table].append(row)

    def matrices(self, key, mats):
        if self.save_matrices and mats:
            np.savez_compressed(os.path.join(self.dir, "matrices", f"{key}.npz"),
                                **{k: np.asarray(v) for k, v in mats.items()})

    def close(self, **extra):
        for t, rows in self.rows.items():
            if not rows:
                continue
            keys = list(dict.fromkeys(k for r in rows for k in r))
            with open(os.path.join(self.dir, f"{t}.csv"), "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, keys)
                w.writeheader()
                w.writerows(rows)
        self.meta.update(extra)
        self.meta["end"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        self.meta["peak_rss_mb"] = _peak_rss_mb()
        with open(os.path.join(self.dir, "run.json"), "w", encoding="utf-8") as f:
            json.dump(self.meta, f, indent=2, default=str)
        return self.dir
