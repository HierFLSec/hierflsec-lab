"""Loading, checking and expanding experiment configs (TOML).

What this adds on top of a plain TOML file:

  extends = "../hfl/3L.toml"        inherit another config; this file only states changes
                                       (tables are merged, lists and values replaced)
  plugins = ["my_attack.py"]           your own attack/defence files, loaded before the run

  [[attacks]]                          choose attackers by NUMBER or FRACTION, not by name:
  name      = "tlf_backdoor"
  on        = "clients"                "clients" | "edges" | "servers" | a level number (0 = cloud)
  fraction  = 0.10                     or  count = 10   or  targets = ["client1", ...]
  placement = "distributed"            "distributed" (spread evenly over the tree, one per
                                       parent first) | "clustered" (fill one parent after another)
                                       | "random"
  within    = ["region1", "server12"]  optional: only nodes under these servers, or under the
                                       edges of these [analysis.regions] entries
  params    = { p = 1.0 }

Every name is checked before anything runs, with the list of valid choices in the error.
"""
from __future__ import annotations
import copy, importlib.util, itertools, os, tomllib
from .hooks import ATTACKS, DEFENCES, METRICS
from .topology import build_topology, depth as tree_depth

DATASETS = ["synthetic", "mnist", "fashion-mnist", "cifar10", "csv", "medmnist"]
PARTITIONS = ["iid", "client_dirichlet", "class_dirichlet", "hierarchical", "fedartml"]
TOP_KEYS = {"name", "seed", "extends", "plugins", "data", "federated", "topology", "local", "model",
            "attacks", "defence", "analysis", "system", "output", "experiment", "_class_names"}


class ConfigError(ValueError):
    pass


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict) and k != "topology":
            out[k] = _merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def _resolve(p, base_dir):
    """A path in a config: absolute; else relative to the config file; else relative to the
    folder you run from (so files in exp/ can write  extends = "configs/hfl/3L.toml")."""
    if os.path.isabs(p):
        return p
    here = os.path.join(base_dir, p)
    if os.path.exists(here):
        return here
    cwd = os.path.abspath(p)
    return cwd if os.path.exists(cwd) else here


def load_plugins(paths, base_dir="."):
    """Import user files that register attacks/defences (via @register_attack / @register_defence)."""
    for p in paths or []:
        full = p if os.path.isabs(p) else os.path.join(base_dir, p)
        if not os.path.exists(full):
            raise ConfigError(f"plugin file not found: {full}")
        name = "hfl_plugin_" + os.path.splitext(os.path.basename(full))[0]
        spec = importlib.util.spec_from_file_location(name, full)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)


def load_config(path, overrides=None):
    """Read a TOML config, follow `extends`, load plugins, apply overrides, check and expand."""
    path = os.path.abspath(path)
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    base_dir = os.path.dirname(path)
    # the experiment's name is THIS file's name (exp/3L_tlf10.toml -> "3L_tlf10"), unless
    # this file itself writes  name = "...";  it is never inherited through `extends`
    own_name = cfg.get("name") or os.path.splitext(os.path.basename(path))[0]
    if "extends" in cfg:
        parent = cfg.pop("extends")
        parent = _resolve(parent, base_dir)
        if not os.path.exists(parent):
            raise ConfigError(f"extends: file not found: {parent}")
        cfg = _merge(load_config(parent, None), cfg)
        cfg.pop("_expanded", None)
    # plugin paths: relative to the file that names them, else to the folder you run from
    cfg["plugins"] = [_resolve(p, base_dir) for p in cfg.get("plugins", [])]
    for k, v in (overrides or {}).items():
        set_key(cfg, k, v)
    cfg["name"] = own_name
    for k, v in (overrides or {}).items():       # an override may set the name explicitly
        if k == "name":
            cfg["name"] = v
    cfg.setdefault("seed", 0)
    return cfg


def set_key(cfg, dotted, value):
    """data.alpha=0.1 ; attacks.0.fraction=0.3 (list items by index)."""
    d = cfg
    *path, last = dotted.split(".")
    for part in path:
        d = d[int(part)] if isinstance(d, list) else d.setdefault(part, {})
    if isinstance(d, list):
        d[int(last)] = value
    else:
        d[last] = value


def _candidates(root, on):
    depth = tree_depth(root)
    nodes = list(root.walk())
    if on == "clients":
        return [n for n in nodes if n.is_client]
    if on == "edges":      # servers directly above clients (works for mixed-depth trees)
        return [n for n in nodes if n.children and all(c.is_client for c in n.children)]
    if on == "servers":
        return [n for n in nodes if not n.is_client and n.level > 0]
    if isinstance(on, int):
        return [n for n in nodes if n.level == on]
    raise ConfigError(f'attack "on" must be "clients", "edges", "servers" or a level number, got {on!r}')


def _interleave(node, cand, region_rank=None):
    """Candidates under `node`, ordered round-robin over its subtrees (one per parent first).
    region_rank: optional {edge name: position} so edges of different [analysis.regions]
    alternate (needed in 3 levels, where regions are not servers in the tree)."""
    if node.name in cand:
        return [node]
    kids = node.children
    if region_rank and all(c.name in region_rank for c in kids):
        kids = sorted(kids, key=lambda c: region_rank[c.name])
    lists = [_interleave(c, cand, region_rank) for c in kids]
    return [x for tup in itertools.zip_longest(*lists) for x in tup if x is not None]


def resolve_targets(spec, root, cfg, rng_seed=0):
    """Turn count/fraction/placement into an explicit list of target names."""
    if "targets" in spec and not any(k in spec for k in ("count", "fraction")):
        return list(spec["targets"])
    cand = _candidates(root, spec.get("on", "clients"))
    within = spec.get("within")
    if within:
        regions = cfg.get("analysis", {}).get("regions", {})
        anchors = set()
        for w in within:
            anchors.update(regions.get(w, [w]))
        by_name = {n.name: n for n in root.walk()}
        missing = [a for a in anchors if a not in by_name]
        if missing:
            raise ConfigError(f"'within' names not found in the topology or [analysis.regions]: {missing}")
        under = {m.name for a in anchors for m in by_name[a].walk()}
        cand = [c for c in cand if c.name in under]
    if "count" in spec:
        k = int(spec["count"])
    elif "fraction" in spec:
        k = int(round(float(spec["fraction"]) * len(cand)))
    else:
        k = len(cand) if within else 0
    if k > len(cand):
        raise ConfigError(f"attack {spec['name']}: asked for {k} attackers but only {len(cand)} candidates")
    placement = spec.get("placement", "distributed")
    cset = {c.name for c in cand}
    if placement == "distributed":
        regions = list(cfg.get("analysis", {}).get("regions", {}).values())
        rank = {}
        for pos, tup in enumerate(itertools.zip_longest(*regions)):
            for j, e in enumerate(tup):
                if e is not None:
                    rank[e] = pos * len(regions) + j
        order = _interleave(root, cset, rank or None)
    elif placement == "clustered":
        order = [n for n in root.walk() if n.name in cset]
    elif placement == "random":
        import numpy as np
        order = [cand[i] for i in np.random.default_rng(rng_seed).permutation(len(cand))]
    else:
        raise ConfigError(f'placement must be "distributed", "clustered" or "random", got {placement!r}')
    return [n.name for n in order[:k]]


def check_and_expand(cfg):
    """Validate names, resolve attackers. Returns a new cfg with explicit `targets`."""
    cfg = copy.deepcopy(cfg)
    if cfg.get("_expanded"):
        return cfg
    from . import attacks as _a, defences as _d, metrics as _m  # noqa: F401  (built-ins)
    load_plugins(cfg.get("plugins", []))
    unknown = set(cfg) - TOP_KEYS - {"_expanded"}
    if unknown:
        raise ConfigError(f"unknown top-level keys {sorted(unknown)}; valid: {sorted(TOP_KEYS)}")
    d = cfg.get("data", {})
    if "name" in d:              # [data] name = "medmnist" is accepted too, and wins over an
        d["dataset"] = d.pop("name")         # inherited `dataset` (e.g. "mnist" from configs/hfl/3L)
    if d.get("dataset", "synthetic") not in DATASETS:
        raise ConfigError(f"data.dataset {d.get('dataset')!r} not in {DATASETS}")
    if d.get("dataset") == "medmnist":
        from .data import medmnist_info, medmnist_subsets, MEDMNIST_SIZES
        info = medmnist_info()
        if info is None:
            raise ConfigError('dataset = "medmnist" needs the medmnist package: pip install -e ".[full]"')
        sub = d.get("subset")
        if sub not in info:
            raise ConfigError(f"data.subset {sub!r}: choose one of {medmnist_subsets()}")
        if info[sub][0] == "multi-label, binary-class" or sub.endswith("3d"):
            kind = "multi-label" if info[sub][0].startswith("multi-label") else "3D"
            raise ConfigError(f"data.subset {sub!r} is {kind}; only single-label 2D subsets are supported "
                              f"for now: {medmnist_subsets()}")
        if int(d.get("size", 64)) not in MEDMNIST_SIZES:
            raise ConfigError(f"data.size must be one of {list(MEDMNIST_SIZES)}")
    if d.get("partition", "client_dirichlet") not in PARTITIONS:
        raise ConfigError(f"data.partition {d.get('partition')!r} not in {PARTITIONS}")
    root = build_topology(cfg)
    names = {n.name for n in root.walk()}
    for a in cfg.get("attacks", []):
        if a.get("name") not in ATTACKS:
            raise ConfigError(f"unknown attack {a.get('name')!r}; available: {sorted(ATTACKS)}")
        a["targets"] = resolve_targets(a, root, cfg, cfg.get("seed", 0))
        bad = [t for t in a["targets"] if t not in names]
        if bad:
            raise ConfigError(f"attack {a['name']}: targets not in topology: {bad[:5]}")
    if cfg.get("federated", {}).get("mode", "federated") not in ("federated", "centralized"):
        raise ConfigError('federated.mode must be "federated" or "centralized"')
    if cfg.get("federated", {}).get("mode") == "centralized":
        from .hooks import Attack
        for a in cfg.get("attacks", []):
            cls = ATTACKS[a["name"]]
            model_hooks = [h for h in ("client_update", "server_upload", "server_broadcast")
                           if getattr(cls, h) is not getattr(Attack, h)]
            if model_hooks:
                raise ConfigError(f"attack {a['name']} changes models ({', '.join(model_hooks)}); in "
                                  "centralized mode only data attacks apply (clients send data, not models)")
    for m in cfg.get("analysis", {}).get("metrics", []):
        if m not in METRICS:
            raise ConfigError(f"analysis.metrics: unknown {m!r}; available: {sorted(METRICS)}")
    for lvl, spec in cfg.get("defence", {}).items():
        if spec.get("name") not in DEFENCES:
            raise ConfigError(f"defence.{lvl}: unknown {spec.get('name')!r}; available: {sorted(DEFENCES)}")
    cfg["_expanded"] = True
    return cfg
