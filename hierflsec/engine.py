"""Synchronous hierarchical FedAvg (HierFAVG generalised to any depth) with hooks.

Each server at level l runs tau[l] rounds. In each round it broadcasts its model,
a sampled fraction of its children train (clients) or run their own sub-hierarchy
(servers), each child returns an update (delta), and the server aggregates the
deltas with the defence placed at its level. tau[0] is the number of global rounds.

Simulated time (cost model): a client's time = measured training time x its compute
factor + transfer time at the link bandwidth of its level; a server's round time =
max over its participating children + its measured aggregation time T_agg (which
includes the defence). This gives per-round latency without real hardware; on a real
testbed the measured values replace the model.

Options:
  local.optimizer = "adam" | "sgd"          federated.sampling = "rotate" (ceil, no repeats)
  federated.init_training (cloud trains an initial model on held-out data)
  data.partition (see data.py)              analysis.mds (MDS between edge servers)
  experiment.device = "auto" | "cpu" | "cuda" | "mps"   (auto: cuda, then mps, then cpu)

Device: only the model and the training/evaluation batches live on the device; model
vectors, updates, aggregation, defences, MDS and attacks stay on the CPU, so every result
file has the same format on any device. GPU kernels are not bit-for-bit identical to CPU
ones, so GPU results can differ slightly from CPU results with the same seed; runs on
the same device and software are repeatable.
"""
from __future__ import annotations
import time, zlib
import numpy as np
import torch
from torch.nn.utils import parameters_to_vector
from torch.utils.data import DataLoader, TensorDataset

from . import data as D, models, topology as T
from .hooks import ATTACKS, DEFENCES, METRICS, Context
from . import attacks as _a, defences as _d, metrics as _m  # noqa: F401  (register built-ins)
from .logger import Logger


def resolve_device(spec="auto"):
    """'auto' -> cuda if available, else mps (Apple GPU), else cpu."""
    spec = (spec or "auto").lower()
    cuda = torch.cuda.is_available()
    mps = getattr(torch.backends, "mps", None) is not None and torch.backends.mps.is_available()
    if spec == "auto":
        return torch.device("cuda" if cuda else "mps" if mps else "cpu")
    if spec == "cuda" and not cuda:
        raise RuntimeError('device = "cuda" but no CUDA GPU is available here (use "auto" or "cpu")')
    if spec == "mps" and not mps:
        raise RuntimeError('device = "mps" but no Apple GPU (MPS) is available here (use "auto" or "cpu")')
    if spec not in ("cpu", "cuda", "mps"):
        raise ValueError(f'device must be "auto", "cpu", "cuda" or "mps", got {spec!r}')
    return torch.device(spec)


def _rng(seed, *keys):
    h = zlib.crc32("|".join(map(str, keys)).encode())
    return np.random.default_rng([seed, h])


class Simulator:
    def __init__(self, cfg: dict):
        from .config import check_and_expand
        cfg = check_and_expand(cfg)     # validates names, resolves count/fraction/placement
        self.cfg = cfg
        self.seed = cfg["seed"]
        torch.manual_seed(self.seed)
        np.random.seed(self.seed)
        self.device = resolve_device(cfg.get("experiment", {}).get("device", "auto"))
        self.root = T.build_topology(cfg)
        self.depth = T.depth(self.root)
        fl = cfg["federated"]
        self.tau = list(fl["rounds"])                       # one per server level
        if len(self.tau) != self.depth - 1:
            raise ValueError(f"federated.rounds needs {self.depth-1} values (one per server level)")
        part = fl.get("participation", 1.0)
        self.part = part if isinstance(part, list) else [part] * (self.depth - 1)
        self.local = cfg["local"]

        train, test, self.meta = D.load(cfg)
        self.test = test
        labels = train.tensors[1].numpy()
        all_idx = np.arange(len(labels))
        init = fl.get("init_training", {})
        self.init_idx = None
        extra_part = init.get("source") == "extra_partition"
        if not extra_part and init.get("samples", 0) > 0:   # cloud's own IID held-out data
            r = _rng(self.seed, "init")
            self.init_idx = r.choice(all_idx, init["samples"], replace=False)
            all_idx = np.setdiff1d(all_idx, self.init_idx)
        part_mode = cfg["data"].get("partition", "client_dirichlet")
        alpha = cfg["data"].get("alpha", 0.01)
        names = [c.name for c in self.root.clients()]
        if extra_part:          # data split into (clients + 1) parts; part 0 = cloud
            names = ["__cloud_init__"] + names
        a_flat = alpha if not isinstance(alpha, list) else alpha[-1]
        if part_mode == "client_dirichlet":
            sub = D.client_dirichlet(labels[all_idx], names, a_flat, _rng(self.seed, "partition"),
                                     cfg["data"].get("samples_per_client"))
        elif part_mode == "fedartml":
            fa = dict(cfg["data"].get("fedartml", {}))
            sub = D.fedartml_split(labels[all_idx], names, random_state=fa.pop("random_state", 0), **fa)
        elif part_mode == "iid":
            perm = _rng(self.seed, "partition").permutation(len(all_idx))
            sub = {nm: part for nm, part in zip(names, np.array_split(perm, len(names)))}
        elif part_mode == "class_dirichlet":
            sub = D.class_dirichlet(labels[all_idx], names, a_flat, _rng(self.seed, "partition"))
        else:
            sub = D.hierarchical_dirichlet(labels[all_idx], self.root, alpha, _rng(self.seed, "partition"))
        idx = {k: all_idx[v] for k, v in sub.items()}
        if extra_part:
            self.init_idx = idx.pop("__cloud_init__")
        self.train = train
        self.sampling = fl.get("sampling", "rotate")
        self.model = models.build(self.meta, cfg.get("model", {}).get("name")).to(self.device)
        self.n_params = parameters_to_vector(self.model.parameters()).numel()
        self.bytes_per_model = self.n_params * 4

        # attacks
        self.attacks = [ATTACKS[a["name"]](a.get("targets", []), **a.get("params", {}))
                        for a in cfg.get("attacks", [])]
        self.malicious = set().union(*[a.targets for a in self.attacks]) if self.attacks else set()
        # defences per server level
        dcfg = cfg.get("defence", {})
        self.defences = {}
        for l in range(self.depth - 1):
            spec = dcfg.get(f"level{l}", {"name": "fedavg"})
            self.defences[l] = DEFENCES[spec["name"]](**{k: v for k, v in spec.items() if k != "name"})

        # client datasets (data-poisoning hooks applied once here)
        self.client_data = {}
        for c in self.root.clients():
            x, y = train.tensors[0][idx[c.name]], train.tensors[1][idx[c.name]]
            for a in self.attacks:
                if c.name in a.targets:
                    xf, y = a.client_data(self._ctx(c, 0, 0), D.as_float(x), y)
                    x = D.as_stored(xf, x)                  # uint8 images stay uint8
            self.client_data[c.name] = (x, y)

        # Centralised ML (CML): same clients, same partition and same data attacks, but every
        # client's (possibly poisoned) data is sent to the cloud, which trains one model on all
        # of it. One global round = local.epochs passes over the pooled data.
        self.centralized = fl.get("mode", "federated") == "centralized"
        if self.centralized:
            xs, ys = zip(*self.client_data.values())
            self.client_data = {"__central__": (torch.cat(xs), torch.cat(ys))}

        sysc = cfg.get("system", {})
        self.bw = sysc.get("bandwidth_mbps", [100.0] * (self.depth - 1))   # link into level l+1
        self.compute = sysc.get("compute_factor", {})                       # {client: factor}
        self.log = Logger(cfg)
        self._edge_models = {}
        self._tainted = {}      # server name -> did an attacker reach its latest upload?

    # ---------- helpers ----------
    def _ctx(self, node, g, r, **extra):
        return Context(node.name, node.level, g, r, _rng(self.seed, node.name, g, r),
                       self.meta["n_classes"], extra)

    def _subtree_malicious(self, node):
        """Is there an attacker anywhere at or below this node (whether or not it took part)?"""
        return any(n.name in self.malicious for n in node.walk())

    def _upload_malicious(self, node):
        """Ground truth for detection: does the update this child has just sent carry an attack?
        A client: it is an attacker. A server: it is an attacker itself, or at least one attacker
        below it was sampled in this call and was not removed by the server's own defence.
        With participation < 1 an edge that merely HAS an attacker often sends a clean update;
        counting it as malicious would make TPR and AUC look worse than they are."""
        return node.name in self.malicious or self._tainted.get(node.name, False)

    def _get(self):
        return parameters_to_vector(self.model.parameters()).detach().to("cpu", copy=True)

    def _set(self, w):
        # Copy values into the parameters. torch's vector_to_parameters makes the
        # parameters VIEWS of `w`, so training would then modify `w` in place and every
        # client update (new - w) would be zero. Regression test: test_client_updates_nonzero.
        with torch.no_grad():
            i = 0
            for p in self.model.parameters():
                n = p.numel()
                p.copy_(w[i:i + n].view_as(p))
                i += n

    def _comm_time(self, level):
        return self.bytes_per_model * 8 / (self.bw[min(level - 1, len(self.bw) - 1)] * 1e6)

    # ---------- client ----------
    def _train_client(self, node, w, g, r):
        x, y = self.client_data[node.name]
        self._set(w)
        self.model.train()
        if self.local.get("optimizer", "adam") == "adam":
            opt = torch.optim.Adam(self.model.parameters(), lr=self.local.get("lr", 1e-3))
        else:
            opt = torch.optim.SGD(self.model.parameters(), lr=self.local.get("lr", 0.05),
                                  momentum=self.local.get("momentum", 0.0))
        gen = torch.Generator().manual_seed(int(_rng(self.seed, "loader", node.name, g, r).integers(1 << 31)))
        dl = DataLoader(TensorDataset(x, y), batch_size=self.local.get("batch_size", 32), shuffle=True,
                        generator=gen)
        t0 = time.perf_counter()
        for _ in range(self.local.get("epochs", 1)):
            for xb, yb in dl:
                xb, yb = D.as_float(xb).to(self.device, non_blocking=True), yb.to(self.device)
                opt.zero_grad()
                torch.nn.functional.cross_entropy(self.model(xb), yb).backward()
                opt.step()
        t_train = time.perf_counter() - t0
        delta = self._get() - w
        for a in self.attacks:
            if node.name in a.targets:
                delta = a.client_update(self._ctx(node, g, r, parent_weights=w), delta)
        sim = t_train * self.compute.get(node.name, 1.0) + 2 * self._comm_time(node.level)
        return delta, len(y), t_train, sim

    # ---------- server ----------
    def _choose(self, node, pool, g, r):
        """Children for this round. "rotate": k = ceil(fraction x n), drawn
        without replacement from a pool that refills when it runs short; the pool is
        rebuilt at each call of the server (i.e. each time its parent invokes it)."""
        n = len(node.children)
        frac = self.part[node.level]
        rng = _rng(self.seed, "sample", node.name, g, r)
        if self.sampling == "rotate":
            k = max(1, int(np.ceil(frac * n - 1e-9)))
            if len(pool) < k:
                pool[:] = list(range(n))
            pick = sorted(rng.choice(pool, k, replace=False).tolist())
            for i in pick:
                pool.remove(i)
        else:
            k = max(1, int(round(frac * n)))
            pick = sorted(rng.choice(n, k, replace=False).tolist())
        return [node.children[i] for i in pick]

    def _run_server(self, node, w, g):
        sim_total = 0.0
        pool = list(range(len(node.children)))
        self._tainted[node.name] = False
        for r in range(self.tau[node.level] if node.level > 0 else 1):
            w_send = w.clone()
            for a in self.attacks:
                if node.name in a.targets:
                    w_send = a.server_broadcast(self._ctx(node, g, r), w_send)
            chosen = self._choose(node, pool, g, r)
            deltas, ns, names, sims = [], [], [], []
            for ch in chosen:
                if ch.is_client:
                    d, n, t_train, sim = self._train_client(ch, w_send, g, r)
                else:
                    w_out, n, sim = self._run_server(ch, w_send, g)
                    d, t_train = w_out - w_send, None
                    for a in self.attacks:
                        if ch.name in a.targets:
                            d = a.server_upload(self._ctx(ch, g, r, parent_weights=w_send), d)
                    sim += 2 * self._comm_time(ch.level)
                    if all(c.is_client for c in ch.children):   # edge = server directly above clients
                        self._edge_models[ch.name] = (w_send + d).clone()
                bad = self._upload_malicious(ch)
                deltas.append(d); ns.append(n); names.append(ch.name); sims.append(sim)
                self.log.log("nodes", global_round=g, local_round=r, level=ch.level, node=ch.name,
                             parent=node.name, role="client" if ch.is_client else "server",
                             malicious=bad, has_attacker=self._subtree_malicious(ch), n_samples=n,
                             train_time_s=t_train, bytes_down=self.bytes_per_model,
                             bytes_up=self.bytes_per_model, update_norm=float(d.norm()))
            ctx = self._ctx(node, g, r, parent_weights=w_send)
            t0 = time.perf_counter()
            agg, info = self.defences[node.level].aggregate(ctx, deltas, ns, names)
            t_agg = time.perf_counter() - t0
            w = w_send + agg
            round_sim = max(sims) + t_agg
            sim_total += round_sim
            flagged = set(info.get("flagged", []))
            mal = {nm for nm, ch in zip(names, chosen) if self._upload_malicious(ch)}
            if mal - flagged:                   # an attacker's update entered this server's model
                self._tainted[node.name] = True
            key = f"g{g}_{node.name}_r{r}"
            self.log.matrices(key, info.get("matrices"))
            for nm, sc in info.get("scores", {}).items():
                self.log.log("scores", global_round=g, local_round=r, level=node.level, server=node.name,
                             defence=self.defences[node.level].name, child=nm,
                             malicious=nm in mal, flagged=nm in flagged, score=float(sc))
            self.log.log("aggregations", global_round=g, local_round=r, level=node.level, server=node.name,
                         defence=self.defences[node.level].name, n_children=len(names),
                         n_malicious=len(mal),
                         n_has_attacker=sum(self._subtree_malicious(ch) for ch in chosen),
                         n_flagged=len(flagged), tp=len(flagged & mal), fp=len(flagged - mal), flagged=";".join(sorted(flagged)),
                         t_agg_s=t_agg, sim_round_time_s=round_sim,
                         **{k: v for k, v in info.items() if k in ("mds_mean",)})
        return w, sum(ns), sim_total

    # ---------- evaluation ----------
    @torch.no_grad()
    def evaluate(self, w):
        self._set(w)
        self.model.eval()
        if not hasattr(self, "_test_x"):
            self._test_x = D.as_float(self.test.tensors[0])     # float [0,1] on CPU, once
        x, y = self._test_x, self.test.tensors[1]
        dev = self.device
        logits = torch.cat([self.model(x[i:i + 512].to(dev)).cpu() for i in range(0, len(x), 512)])
        pred = logits.argmax(1)
        acc = float((pred == y).float().mean())
        res = {"accuracy": acc, "mr": 1.0 - acc,
               "loss": float(torch.nn.functional.cross_entropy(logits, y))}
        for c in range(self.meta["n_classes"]):
            m = y == c
            res[f"recall_{c}"] = float((pred[m] == c).float().mean()) if m.any() else float("nan")
        def predict(xx):
            return torch.cat([self.model(D.as_float(xx[i:i + 512]).to(dev)).argmax(1).cpu()
                              for i in range(0, len(xx), 512)]) \
                if len(xx) else torch.empty(0, dtype=torch.long)
        for a in self.attacks:
            res.update(a.evaluate(predict, x, y))
        for m in self.cfg.get("analysis", {}).get("metrics", []):
            res.update(METRICS[m](predict, x, y, logits=logits, n_classes=self.meta["n_classes"]))
        return res

    def _init_training(self, w):
        """Cloud trains the initial model on its own held-out data."""
        x, y = self.train.tensors[0][self.init_idx], self.train.tensors[1][self.init_idx]
        self.client_data["__cloud_init__"] = (x, y)
        from .topology import Node
        d, *_ = self._train_client(Node("__cloud_init__", 0), w, -1, 0)
        del self.client_data["__cloud_init__"]
        return w + d

    def _observe_mds(self, g):
        """MDS v1 between all edge servers' models at the end of global round g (Alqattan et al. 2025)."""
        a = self.cfg.get("analysis", {}).get("mds", {})
        if not a.get("enabled", False) or len(self._edge_models) < 2:
            return
        from . import mds
        names = sorted(self._edge_models, key=lambda n: [c.name for c in self.root.walk()].index(n))
        # basis "weights": compare edge models as they are; "update": compare each edge's
        # change from the global model it started the round from (w_edge - w_global)
        base = self._round_global if a.get("basis", "weights") == "update" else 0
        M = mds.mds_v1_matrix([(self._edge_models[n] - base).numpy() for n in names],
                              a.get("jsd_transform", "softmax"))
        iu = np.triu_indices(len(names), 1)
        self.log.log("mds", global_round=g, n_edges=len(names),
                     **{f"mean_{k}": float(v[iu].mean()) for k, v in M.items()})
        self.log.matrices(f"mds_g{g}", {**M, "names": np.array(names)})

    def run(self):
        w = self._get()
        if self.init_idx is not None:
            w = self._init_training(w)
        t0 = time.perf_counter()
        for g in range(self.tau[0]):
            self._edge_models = {}
            self._round_global = w.clone()
            if self.centralized:
                d, n, t_train, sim = self._train_client(T.Node("__central__", 0), w, g, 0)
                w, sim = w + d, t_train
            else:
                w, n, sim = self._run_server(self.root, w, g)
            self._observe_mds(g)
            ev = self.evaluate(w)
            self.log.log("global", global_round=g, sim_round_time_s=sim, **ev)
            extra = "".join(f" {k}={v:.3f}" for k, v in ev.items() if k.endswith("asr"))
            print(f"[round {g+1}/{self.tau[0]}] MR={ev['mr']:.4f} acc={ev['accuracy']:.4f}{extra}")
        out = self.log.close(wall_time_s=time.perf_counter() - t0, n_params=self.n_params,
                             device=str(self.device),
                             device_name=(torch.cuda.get_device_name(self.device)
                                          if self.device.type == "cuda" else self.device.type))
        print(f"results: {out}")
        return out, ev
