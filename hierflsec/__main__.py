"""HierFLSec command line.

  python -m hierflsec run   CONFIG [--seeds 0 1 2] [--set key=value ...] [--out DIR]
        run the experiment (clean + attacked), write report.md, figures and CSVs
  python -m hierflsec check CONFIG
        validate the config and show who the attackers are, without training
  python -m hierflsec list  [--plugins my_attack.py ...]
        list every available attack, defence, dataset and partition
  python -m hierflsec new   attack|defence|metric NAME
        write a ready-to-edit plugin file NAME.py from the template
  python -m hierflsec CONFIG [--seed 1] [--set ...]
        (old form) one single run, raw logs only
"""
import argparse, json, os, shutil, sys


def _overrides(items):
    out = {}
    for s in items:
        k, v = s.split("=", 1)
        try:
            out[k] = json.loads(v)
        except json.JSONDecodeError:
            out[k] = v
    return out


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    from .config import load_config, check_and_expand, load_plugins, DATASETS, PARTITIONS
    if argv and argv[0] in ("run", "check", "list", "new", "compare"):
        cmd, rest = argv[0], argv[1:]
    else:
        cmd, rest = "single", argv
    p = argparse.ArgumentParser(prog=f"hierflsec {cmd}")
    if cmd in ("run", "check", "single"):
        p.add_argument("config")
        p.add_argument("--set", action="append", default=[], help="override, e.g. data.alpha=0.1")
    if cmd == "run":
        p.add_argument("--seeds", type=int, nargs="+")
        p.add_argument("--out")
        p.add_argument("--verbose", action="store_true")
        p.add_argument("--device", choices=["auto", "cpu", "cuda", "mps"],
                       help="where to train: auto (default: cuda, then mps, then cpu)")
    if cmd == "single":
        p.add_argument("--seed", type=int)
    if cmd == "list":
        p.add_argument("--plugins", nargs="*", default=[])
    if cmd == "new":
        p.add_argument("kind", choices=["attack", "defence", "metric"])
        p.add_argument("name")
    if cmd == "compare":
        p.add_argument("a", help="results folder A (the reference, e.g. FedAvg)")
        p.add_argument("b", help="results folder B (e.g. the defence); differences are B - A")
        p.add_argument("--variant", default="attacked", help="which variant to compare (default: attacked)")
        p.add_argument("--metrics", nargs="+", help="columns of per_run.csv (default: mr, accuracy, ASR)")
        p.add_argument("--out", help="folder for compare.md and compare.csv (default: inside B)")
    a = p.parse_args(rest)

    if cmd == "compare":
        import pandas as pd
        from .analysis import paired_compare, paired_markdown
        sides = []
        for d in (a.a, a.b):
            f = os.path.join(d, "per_run.csv")
            if not os.path.exists(f):
                sys.exit(f"not a results folder (no per_run.csv): {d}")
            per = pd.read_csv(f)
            if a.variant not in set(per.variant):
                sys.exit(f"{d} has no variant '{a.variant}' (has: {', '.join(sorted(set(per.variant)))}); use --variant")
            sides.append(per[per.variant == a.variant])
        na, nb = (os.path.basename(os.path.normpath(x)) for x in (a.a, a.b))
        only = sorted(set(sides[0].seed) ^ set(sides[1].seed))
        tab = paired_compare(sides[0], sides[1], a.metrics, a="A", b="B")
        out = a.out or a.b
        os.makedirs(out, exist_ok=True)
        L = [f"# Paired comparison ({a.variant})\n", f"- A: `{na}`", f"- B: `{nb}`",
             f"- Seeds used: {tab.attrs.get('seeds')}" + (f"; ignored (not on both sides): {only}" if only else ""),
             "- Check that A and B differ only in what you mean to compare (same data, hierarchy, attack, seeds).\n"]
        L += paired_markdown(tab, "A", "B")
        open(os.path.join(out, "compare.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")
        tab.to_csv(os.path.join(out, "compare.csv"), index=False)
        print("\n".join(L))
        print(f"\nwrote {os.path.join(out, 'compare.md')} and compare.csv")
        return

    if cmd == "list":
        from .hooks import ATTACKS, DEFENCES, METRICS
        from . import attacks as _a, defences as _d, metrics as _m  # noqa: F401
        load_plugins(a.plugins)
        print("ATTACKS")
        for n, c in sorted(ATTACKS.items()):
            print(f"  {n:24s} {(c.__doc__ or '').strip().splitlines()[0] if c.__doc__ else ''}")
        print("DEFENCES")
        for n, c in sorted(DEFENCES.items()):
            print(f"  {n:24s} {(c.__doc__ or '').strip().splitlines()[0] if c.__doc__ else ''}")
        print("METRICS (add with [analysis] metrics = [...])")
        for n, f in sorted(METRICS.items()):
            print(f"  {n:24s} {(f.__doc__ or '').strip().splitlines()[0] if f.__doc__ else ''}")
        print("DATASETS   ", ", ".join(DATASETS))
        from .data import medmnist_subsets
        subs = medmnist_subsets()
        print("MEDMNIST    " + (", ".join(subs) + "   (data.subset; data.size = 28, 64, 128 or 224)"
                                if subs else "(install with: pip install -e \".[full]\")"))
        print("PARTITIONS ", ", ".join(PARTITIONS))
        return

    if cmd == "new":
        src = os.path.join(os.path.dirname(__file__), "templates", f"my_{a.kind}.py")
        dst = f"{a.name}.py"
        if os.path.exists(dst):
            sys.exit(f"{dst} already exists")
        text = open(src, encoding="utf-8").read().replace(f"my_{a.kind}", a.name)
        open(dst, "w", encoding="utf-8").write(text)
        print(f"wrote {dst}. Edit it, then add  plugins = [\"{dst}\"]  to your config.")
        return

    from . import attacks as _a, defences as _d  # noqa: F401
    if not os.path.exists(a.config):
        folder = os.path.dirname(a.config) or "."
        have = sorted(f for f in os.listdir(folder) if f.endswith(".toml")) if os.path.isdir(folder) else []
        sys.exit(f"Config file not found: {a.config}\n"
                 f"TOML files in {folder}/: {', '.join(have) if have else '(none)'}\n"
                 "Note: the command takes the FILE name, not the `name =` written inside the file.")
    cfg = load_config(a.config, _overrides(a.set))
    if cmd == "check":
        c = check_and_expand(cfg)
        from .topology import build_topology, depth
        root = build_topology(c)
        print(f"OK: {c.get('name')}: {depth(root)} levels, {len(root.clients())} clients")
        for at in c.get("attacks", []):
            print(f"  attack {at['name']}: {len(at['targets'])} targets: {at['targets']}")
        for k, v in c.get("defence", {}).items():
            print(f"  defence {k}: {v['name']}")
        return
    if cmd == "run":
        from .experiment import run_experiment
        if a.seeds:
            cfg.setdefault("experiment", {})["seeds"] = a.seeds
        if a.device:
            cfg.setdefault("experiment", {})["device"] = a.device
        run_experiment(cfg, out=a.out, quiet=not a.verbose)
        return
    from .engine import Simulator
    if a.seed is not None:
        cfg["seed"] = a.seed
    Simulator(cfg).run()


if __name__ == "__main__":
    main()
