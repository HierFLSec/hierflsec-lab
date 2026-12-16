"""Multi-seed, multi-setting runner. One command per paper table.

  python -m hierflsec.sweep configs/3l_signflip_mds.toml --seeds 0 1 2 3 4 \
      --grid 'defence.level0=[{"name":"fedavg"},{"name":"mds_v1"},{"name":"mds_v2","decision":"gap"}]' \
      --grid 'data.alpha=[[1.0,0.5],[0.1,0.1]]'

Every combination of grid values is run for every seed. Output folder sweeps/<name>/:
  per_run.csv   one row per (setting, seed) with all metrics and the run folder
  summary.csv   one row per setting: mean and 95% CI half-width (t-interval over seeds)
"""
from __future__ import annotations
import argparse, copy, itertools, json, os, tomllib
import pandas as pd
from .engine import Simulator
from .analysis import summarize_run, ci95


def _set(cfg, key, val):
    d = cfg
    *path, last = key.split(".")
    for p in path:
        d = d.setdefault(p, {})
    d[last] = val


def _label(val):
    if isinstance(val, dict) and "name" in val:
        rest = ",".join(f"{k}={v}" for k, v in val.items() if k != "name")
        return val["name"] + (f"({rest})" if rest else "")
    return json.dumps(val)


def run_sweep(cfg, seeds, grid, out_dir, quiet=True):
    keys = list(grid)
    rows = []
    combos = list(itertools.product(*[grid[k] for k in keys])) if keys else [()]
    os.makedirs(out_dir, exist_ok=True)
    for combo in combos:
        setting = {k: _label(v) for k, v in zip(keys, combo)}
        for seed in seeds:
            c = copy.deepcopy(cfg)
            for k, v in zip(keys, combo):
                _set(c, k, copy.deepcopy(v))
            c["seed"] = seed
            c.setdefault("output", {})["dir"] = os.path.join(out_dir, "runs")
            sim = Simulator(c)
            if quiet:
                import contextlib, io
                with contextlib.redirect_stdout(io.StringIO()):
                    run_dir, _ = sim.run()
            else:
                run_dir, _ = sim.run()
            rows.append({**setting, "seed": seed, **summarize_run(run_dir), "run_dir": run_dir})
            print(f"done {setting} seed={seed}")
    per = pd.DataFrame(rows)
    per.to_csv(os.path.join(out_dir, "per_run.csv"), index=False)
    metrics = [m for m in per.columns if m not in keys + ["seed", "run_dir"]]
    summ = []
    for setting, d in (per.groupby(keys, sort=False) if keys else [((), per)]):
        setting = setting if isinstance(setting, tuple) else (setting,)
        row = dict(zip(keys, setting))
        row["n_seeds"] = len(d)
        for m in metrics:
            row[m], row[m + "_ci95"] = ci95(d[m])
        summ.append(row)
    summary = pd.DataFrame(summ)
    summary.to_csv(os.path.join(out_dir, "summary.csv"), index=False)
    return per, summary


def main():
    p = argparse.ArgumentParser(prog="hierflsec.sweep")
    p.add_argument("config")
    p.add_argument("--seeds", type=int, nargs="+", default=[0, 1, 2])
    p.add_argument("--grid", action="append", default=[], help='key=JSON list of values')
    p.add_argument("--set", action="append", default=[], help="fixed override key=JSON")
    p.add_argument("--out", default=None)
    a = p.parse_args()
    with open(a.config, "rb") as f:
        cfg = tomllib.load(f)
    for s in a.set:
        k, v = s.split("=", 1)
        try:
            v = json.loads(v)
        except json.JSONDecodeError:
            pass
        _set(cfg, k, v)
    grid = {}
    for s in a.grid:
        k, v = s.split("=", 1)
        grid[k] = json.loads(v)
    out = a.out or os.path.join("sweeps", cfg.get("name", "sweep"))
    _, summary = run_sweep(cfg, a.seeds, grid, out)
    cols = [c for c in summary.columns if not c.endswith("_ci95")]
    with pd.option_context("display.width", 200, "display.max_columns", 30):
        print(summary[cols].round(4).to_string(index=False))
    print(f"summary: {os.path.join(out, 'summary.csv')}")


if __name__ == "__main__":
    main()
