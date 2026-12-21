"""One command from a config file to a results folder with a report.

    python -m hierflsec run my_experiment.toml

[experiment] in the config (all optional):
    seeds         = [0, 1, 2]     runs per variant (default: [seed])
    compare_clean = true          also run the same setting WITHOUT attacks, to show the effect
    out           = "results"     parent folder; results go to <out>/<YYYY-MM-DD_HHMM>_<name>/
    timestamp     = true          false: <out>/<name>/ (overwritten by the next run)
    plots         = ["recall_3"]  any extra column of global.csv to plot per round

Output folder:
    report.md            what was run, final metrics clean vs attacked (mean ± 95% CI), figures
    summary.csv          one row per variant: mean and CI of every final metric
    per_run.csv          one row per variant and seed
    curves.csv           every round of every run (MR, accuracy, ASR, ...)
    mr_by_round.png      misclassification rate per global round, clean vs attacked
    accuracy_by_round.png, loss_by_round.png
    asr_by_round.png     attack success rate per round (when the attack defines one)
    attack_effect_by_round.png   attacked minus clean per round (above 0 = degradation)
    <metric>_by_round.png        every metric in [analysis] metrics and column in [experiment] plots
    detection.png        TPR / FPR per server level (when a defence flags children)
    runs/                the raw logs of every run (global, nodes, aggregations, scores, mds)
"""
from __future__ import annotations
import contextlib, copy, io, json, os
import numpy as np
import pandas as pd
from .analysis import summarize_run, ci95, paired_compare, paired_markdown
from .engine import Simulator
from .config import check_and_expand


def _variants(cfg):
    exp = cfg.get("experiment", {})
    v = {"attacked" if cfg.get("attacks") else "clean": cfg}
    if cfg.get("attacks") and exp.get("compare_clean", True):
        c = copy.deepcopy(cfg)
        # keep each attack with NO targets: nothing is poisoned, but its metric (e.g. ASR)
        # is still measured on the clean model, as the baseline
        for a in c["attacks"]:
            a["targets"] = []
            for k in ("count", "fraction", "within"):
                a.pop(k, None)
        v = {"clean": c, **v}
    return v


def _result_dir(parent, name, timestamp=True):
    """results/<YYYY-MM-DD_HHMM>_<name>/ : sorts by date, never overwrites an earlier run.
    With [experiment] timestamp = false: results/<name>/ (overwritten by the next run)."""
    import time
    if not timestamp:
        d = os.path.join(parent, name)
    else:
        stamp = time.strftime("%Y-%m-%d_%H%M")
        d = os.path.join(parent, f"{stamp}_{name}")
        if os.path.exists(d):                       # same minute: add seconds
            d = os.path.join(parent, f"{time.strftime('%Y-%m-%d_%H%M%S')}_{name}")
    os.makedirs(d, exist_ok=True)
    return d


def run_experiment(cfg, out=None, quiet=True):
    cfg = check_and_expand(cfg)
    exp = cfg.get("experiment", {})
    seeds = exp.get("seeds", [cfg.get("seed", 0)])
    out_dir = _result_dir(out or exp.get("out", "results"), cfg.get("name", "experiment"),
                          exp.get("timestamp", True))
    from .engine import resolve_device
    dev = resolve_device(exp.get("device", "auto"))
    print(f"device: {dev}" + (f" ({__import__('torch').cuda.get_device_name(dev)})" if dev.type == "cuda" else ""))
    rows, curves = [], []
    for var, vcfg in _variants(cfg).items():
        for s in seeds:
            c = copy.deepcopy(vcfg)
            c["seed"] = s
            c.setdefault("output", {})["dir"] = os.path.join(out_dir, "runs", var)
            sim = Simulator(c)
            cfg["_class_names"] = sim.meta.get("classes", [])
            buf = io.StringIO()
            with (contextlib.redirect_stdout(buf) if quiet else contextlib.nullcontext()):
                run_dir, _ = sim.run()
            rows.append({"variant": var, "seed": s, **summarize_run(run_dir), "run_dir": run_dir})
            g = pd.read_csv(os.path.join(run_dir, "global.csv"))
            g.insert(0, "seed", s); g.insert(0, "variant", var)
            curves.append(g)
            print(f"done: {var} seed={s}  final MR={rows[-1]['final_mr']:.4f}")
    per = pd.DataFrame(rows); per.to_csv(os.path.join(out_dir, "per_run.csv"), index=False)
    cur = pd.concat(curves); cur.to_csv(os.path.join(out_dir, "curves.csv"), index=False)
    metrics = [m for m in per.columns if m not in ("variant", "seed", "run_dir")]
    summ = []
    for var, d in per.groupby("variant", sort=False):
        r = {"variant": var, "n_seeds": len(d)}
        for m in metrics:
            r[m], r[m + "_ci95"] = ci95(d[m])
        summ.append(r)
    summary = pd.DataFrame(summ); summary.to_csv(os.path.join(out_dir, "summary.csv"), index=False)
    paired = None
    if set(per.variant) >= {"clean", "attacked"}:
        paired = paired_compare(per[per.variant == "clean"], per[per.variant == "attacked"], a="clean", b="attacked")
        paired.to_csv(os.path.join(out_dir, "paired.csv"), index=False)
    cur.attrs["cfg"] = cfg
    figs = _figures(cur, per, out_dir)
    _report(cfg, summary, figs, out_dir, seeds, dev, paired)
    print(f"results: {out_dir}")
    return out_dir, summary


def _has_filter_defence(cfg):
    return any(v.get("name") != "fedavg" for v in cfg.get("defence", {}).values())


def _figures(cur, per, out_dir):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    figs = []
    cols = {"clean": "#4C72B0", "attacked": "#C44E52"}

    def curve(col, fname, ylabel, pct=True):
        if col not in cur.columns or cur[col].isna().all():
            return
        k = 100 if pct else 1
        fig, ax = plt.subplots(figsize=(6, 3.6))
        for var, d in cur.groupby("variant", sort=False):
            m = d.groupby("global_round")[col]
            mu, sd = m.mean(), m.std().fillna(0)
            x = mu.index + 1
            ax.plot(x, k * mu, marker="o", ms=3, label=var, color=cols.get(var))
            ax.fill_between(x, k * (mu - sd), k * (mu + sd), alpha=0.2, color=cols.get(var))
        ax.set_xlabel("Global round"); ax.set_ylabel(ylabel)
        ax.legend(frameon=False); ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout(); fig.savefig(os.path.join(out_dir, fname), dpi=150); plt.close(fig)
        figs.append(fname)

    curve("mr", "mr_by_round.png", "Misclassification rate (%)")
    curve("accuracy", "accuracy_by_round.png", "Accuracy (%)")
    curve("loss", "loss_by_round.png", "Test loss", pct=False)
    asr_cols = [c for c in cur.columns if c.endswith("asr")]
    for c in asr_cols:
        curve(c, f"{c}_by_round.png", f"{c.upper()} (%)")
    cfg = cur.attrs.get("cfg", {})
    base = {"global_round", "variant", "seed", "accuracy", "mr", "loss", "sim_round_time_s"} | set(asr_cols)
    # every other column = metrics from [analysis] metrics or attacks' evaluate(); plus [experiment] plots
    user_cols = [c for c in cur.columns if c not in base and not c.startswith("recall_")]
    user_cols += cfg.get("experiment", {}).get("plots", [])
    for c in dict.fromkeys(user_cols):
        bounded = cur[c].dropna().between(0, 1).all() if c in cur.columns else True
        curve(c, f"{c}_by_round.png", f"{c} (%)" if bounded else c, pct=bool(bounded))
    # effect of the attack per round: attacked minus clean (positive MR = degradation)
    if {"clean", "attacked"} <= set(cur.variant):
        fig, ax = plt.subplots(figsize=(6, 3.6))
        for c, lab in [("mr", "MR"), *[(a, a.upper()) for a in asr_cols]]:
            m = cur.groupby(["variant", "global_round"])[c].mean().unstack(0)
            diff = 100 * (m["attacked"] - m["clean"])
            ax.plot(diff.index + 1, diff, marker="o", ms=3, label=f"{lab}: attacked - clean")
        ax.axhline(0, color="grey", lw=0.8)
        ax.set_xlabel("Global round"); ax.set_ylabel("Difference (percentage points)")
        ax.legend(frameon=False); ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout(); fig.savefig(os.path.join(out_dir, "attack_effect_by_round.png"), dpi=150); plt.close(fig)
        figs.append("attack_effect_by_round.png")
    det = [c for c in per.columns if c.endswith("_tpr")] if _has_filter_defence(cur.attrs.get("cfg", {})) else []
    if det and per[det].notna().any().any():
        fig, ax = plt.subplots(figsize=(6, 3.2))
        lv = [c[:-4] for c in det]
        a = per[per.variant == per.variant.iloc[-1]]
        x = np.arange(len(lv))
        ax.bar(x - 0.2, [100 * a[f"{l}_tpr"].mean() for l in lv], 0.4, label="TPR", color="#55A868")
        ax.bar(x + 0.2, [100 * a[f"{l}_fpr"].mean() for l in lv], 0.4, label="FPR", color="#C44E52")
        ax.set_xticks(x, [f"level {l[1:]}" for l in lv]); ax.set_ylabel("%")
        ax.legend(frameon=False); ax.spines[["top", "right"]].set_visible(False)
        fig.tight_layout(); fig.savefig(os.path.join(out_dir, "detection.png"), dpi=150); plt.close(fig)
        figs.append("detection.png")
    return figs


def _fmt(r, m, pct=True):
    v, h = r.get(m), r.get(m + "_ci95")
    if v is None or pd.isna(v):
        return "–"
    k = 100 if pct else 1
    return f"{k*v:.2f} ± {k*h:.2f}" if h is not None and not pd.isna(h) and h > 0 else f"{k*v:.2f}"


def _report(cfg, summary, figs, out_dir, seeds, dev="cpu", paired=None):
    from .topology import build_topology, depth
    root = build_topology(cfg)
    L = []
    L.append(f"# {cfg.get('name', 'experiment')}\n")
    d = cfg.get("data", {})
    L.append(f"- Data: `{d.get('dataset')}`, partition `{d.get('partition', 'client_dirichlet')}`"
             + (f", alpha {d.get('alpha')}" if "alpha" in d else ""))
    L.append(f"- Hierarchy: {depth(root)} levels, {len(root.clients())} clients; "
             f"rounds {cfg['federated']['rounds']}, participation {cfg['federated'].get('participation')}")
    for a in cfg.get("attacks", []):
        L.append(f"- Attack `{a['name']}` on {len(a['targets'])} nodes "
                 f"({a.get('placement', 'explicit') if 'targets' in a and ('count' in a or 'fraction' in a) else 'explicit list'}): "
                 f"{', '.join(a['targets'][:8])}{' …' if len(a['targets']) > 8 else ''}; params {a.get('params', {})}")
    dfn = cfg.get("defence", {}) or {"level*": {"name": "fedavg"}}
    L.append("- Defences: " + ", ".join(f"{k} = `{v['name']}`" for k, v in dfn.items()))
    L.append(f"- Seeds: {seeds} (values are mean ± 95% CI half-width over seeds)")
    import torch
    devname = torch.cuda.get_device_name(dev) if getattr(dev, "type", "") == "cuda" else str(dev)
    wt = summary["wall_time_s"].mean() if "wall_time_s" in summary else float("nan")
    L.append(f"- Device: `{devname}`; wall time per run: {wt/60:.1f} min (training + evaluation)\n")
    L.append("## Final results (%)\n")
    ms = ["final_mr", "final_accuracy"] + [c for c in summary.columns if c.startswith("final_") and c.endswith("asr")
                                           and not c.endswith("_ci95")]
    if _has_filter_defence(cfg):
        ms += [c for c in summary.columns if c.endswith(("_tpr", "_fpr", "_auc")) and not c.endswith("_ci95")]
    ms = [m for m in dict.fromkeys(ms) if m in summary.columns and summary[m].notna().any()]
    L.append("| variant | " + " | ".join(m.replace("final_", "") for m in ms) + " |")
    L.append("|---|" + "---|" * len(ms))
    for _, r in summary.iterrows():
        L.append(f"| {r['variant']} | " + " | ".join(_fmt(r, m, not m.endswith("_auc")) for m in ms) + " |")
    if set(summary.variant) >= {"clean", "attacked"}:
        c = summary.set_index("variant")
        dmr = 100 * (c.loc["attacked", "final_mr"] - c.loc["clean", "final_mr"])
        L.append(f"\n**Effect of the attack:** final MR changed by {dmr:+.2f} percentage points.")
        for m in [m for m in ms if m.endswith("asr")]:
            L.append(f"{m.replace('final_', '').upper()} clean {100*c.loc['clean', m]:.2f}% → attacked {100*c.loc['attacked', m]:.2f}%.")
    if paired is not None and len(paired):
        L.append("\n## Paired test: attacked vs clean (percentage points)\n")
        L += paired_markdown(paired, "clean", "attacked")
        L.append("`paired.csv` holds the same numbers. To compare two experiments (e.g. two defences), "
                 "run `hierflsec compare <results A> <results B>`.")
    rec = [c for c in summary.columns if c.startswith("final_recall_") and not c.endswith("_ci95")]
    if rec:
        names = cfg.get("_class_names") or []
        L.append("\n## Recall per class at the last round (%)\n")
        L.append("| class | " + " | ".join(summary["variant"]) + " |")
        L.append("|---|" + "---|" * len(summary))
        for c in rec:
            k = int(c.rsplit("_", 1)[1])
            lab = f"{k}: {names[k]}" if k < len(names) else str(k)
            L.append(f"| {lab} | " + " | ".join(_fmt(r, c) for _, r in summary.iterrows()) + " |")
    L.append("\n`summary.csv` holds the same numbers (mean and 95% CI per variant).\n")
    for f in figs:
        L.append(f"![{f}]({f})\n")
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    with open(os.path.join(out_dir, "config_used.json"), "w", encoding="utf-8") as fh:
        json.dump(cfg, fh, indent=1, default=str)
