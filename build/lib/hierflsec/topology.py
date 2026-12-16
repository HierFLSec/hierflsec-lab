"""Hierarchy of nodes: cloud (level 0) -> ... -> clients (leaves).

Two ways to describe a topology in the TOML config:
  1. explicit:
       [topology.cloud0]
       server10 = ["client1", "client2"]
  2. generated from a shape:  shape = [4, 5, 5]
       -> cloud with 4 children, each with 5 children, each with 5 clients.
A flat-FL baseline is simply shape = [N] (cloud -> N clients).
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Node:
    name: str
    level: int
    parent: Optional["Node"] = None
    children: List["Node"] = field(default_factory=list)

    @property
    def is_client(self) -> bool:
        return not self.children

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()

    def clients(self):
        return [n for n in self.walk() if n.is_client]

    def __repr__(self):
        return f"Node({self.name}, L{self.level}, {len(self.children)} children)"


def from_dict(d: dict) -> Node:
    """Build from the explicit nested-dict format. The single top key is the cloud."""
    if len(d) != 1:
        raise ValueError("topology must have exactly one root (the cloud)")
    (root_name, sub), = d.items()

    def build(name, sub, level, parent):
        n = Node(name, level, parent)
        if isinstance(sub, dict):
            for k, v in sub.items():
                n.children.append(build(k, v, level + 1, n))
        elif isinstance(sub, list):
            for c in sub:
                n.children.append(Node(str(c), level + 1, n))
        else:
            raise ValueError(f"bad topology entry under {name}")
        return n

    return build(root_name, sub, 0, None)


def from_shape(shape: List[int]) -> Node:
    """shape[i] = number of children per node at level i."""
    counter = {"client": 0, "server": 0}
    names_at_level = {}

    def build(level, parent):
        if level == len(shape):
            counter["client"] += 1
            return Node(f"client{counter['client']}", level, parent)
        if level == 0:
            name = "cloud"
        else:
            names_at_level[level] = names_at_level.get(level, 0) + 1
            name = f"edge{level}_{names_at_level[level]}" if level < len(shape) else None
        n = Node(name, level, parent)
        for _ in range(shape[level]):
            n.children.append(build(level + 1, n))
        return n

    return build(0, None)


def build_topology(cfg: dict) -> Node:
    t = cfg.get("topology", {})
    if "shape" in t:
        return from_shape(list(t["shape"]))
    tree = {k: v for k, v in t.items() if k != "shape"}
    return from_dict(tree)


def depth(root: Node) -> int:
    return max(n.level for n in root.walk()) + 1
