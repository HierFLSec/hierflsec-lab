"""The hook interface: the contract between the HierFLSec core and every attack or defence.

Framework-neutral by design: hooks see plain tensors (flat parameter vectors) and a
Context, never the engine's internals, so the same plugin can later be wrapped for
Flower or FEDn by writing an adapter, not by rewriting the plugin.

Hook points (where a plugin acts in the hierarchy):

  ATTACK hooks (run only on the nodes listed in `targets`)
    client_data(ctx, x, y)            -> (x, y)      data poisoning, once at setup
    client_update(ctx, delta)         -> delta       model poisoning by a client
    server_upload(ctx, delta)         -> delta       malicious edge/regional server, upward
    server_broadcast(ctx, weights)    -> weights     malicious server, downward to its children

    evaluate(predict, x_test, y_test) -> dict        attack-specific test metrics (e.g. ASR),
                                                     called on the global model after every round

  DEFENCE hook (placed at any server level, e.g. level 1 = edges, level 0 = cloud)
    aggregate(ctx, deltas, n_samples, names) -> (delta, info)
      info may contain:
        "flagged": [names]            children excluded by the defence
        "scores":  {name: float}      suspicion score per child, HIGHER = more suspicious;
                                      logged to scores.csv and used for threshold-free AUC

`delta` = child model - parent model sent to that child (an update, not raw weights).
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Tuple, Any
import numpy as np
import torch

ATTACKS: Dict[str, type] = {}
DEFENCES: Dict[str, type] = {}
METRICS: Dict[str, Any] = {}


def register_attack(name):
    def deco(cls):
        ATTACKS[name] = cls
        cls.name = name
        return cls
    return deco


def register_defence(name):
    def deco(cls):
        DEFENCES[name] = cls
        cls.name = name
        return cls
    return deco


def register_metric(name):
    """A result metric computed on the global model after every global round.
    fn(predict, x, y, logits=..., n_classes=...) -> {column: float}; the columns are added to
    global.csv / curves.csv and plotted per round in the report."""
    def deco(fn):
        METRICS[name] = fn
        return fn
    return deco


@dataclass
class Context:
    node: str                 # node the hook runs on (client, or the aggregating server)
    level: int
    global_round: int
    local_round: int          # round index inside this server's tau loop
    rng: np.random.Generator
    n_classes: int = 10
    extra: Dict[str, Any] = field(default_factory=dict)


class Attack:
    """Override only the hooks you need. Unused hooks are identity."""
    name = "base"

    def __init__(self, targets: List[str], **params):
        self.targets = set(targets)
        self.params = params

    def client_data(self, ctx: Context, x: torch.Tensor, y: torch.Tensor) -> Tuple[torch.Tensor, torch.Tensor]:
        return x, y

    def client_update(self, ctx: Context, delta: torch.Tensor) -> torch.Tensor:
        return delta

    def server_upload(self, ctx: Context, delta: torch.Tensor) -> torch.Tensor:
        return delta

    def server_broadcast(self, ctx: Context, weights: torch.Tensor) -> torch.Tensor:
        return weights

    def evaluate(self, predict, x: torch.Tensor, y: torch.Tensor) -> Dict[str, float]:
        """predict(x) -> predicted labels of the current global model."""
        return {}


class Defence:
    """An aggregation rule, optionally preceded by a detector that filters children."""
    name = "base"

    def __init__(self, **params):
        self.params = params

    def aggregate(self, ctx: Context, deltas: List[torch.Tensor], n_samples: List[int],
                  names: List[str]) -> Tuple[torch.Tensor, dict]:
        raise NotImplementedError


def weighted_mean(deltas, n_samples):
    w = torch.tensor(n_samples, dtype=torch.float32)
    w = w / w.sum()
    return (torch.stack(deltas) * w[:, None]).sum(0)
