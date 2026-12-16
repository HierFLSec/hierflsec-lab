"""Template for a new defence (aggregation rule). Rename the file and the name in
@register_defence, then add  plugins = ["my_defence.py"]  to your config and use
  [defence]
  level1 = { name = "my_defence", threshold = 2.0 }   # level1 = edges in 3 levels; level0 = cloud

aggregate(ctx, deltas, n_samples, names) gets the children's updates (flat tensors) and
returns (combined_update, info). Fill info so the simulator can score your defence:
  "flagged": [names]          children you excluded       -> TPR / FPR per level
  "scores":  {name: float}    suspicion, HIGHER = worse   -> threshold-free AUC
ctx.extra["parent_weights"] is the model the server sent down; ctx.node is the server name.
"""
import torch
from hierflsec.hooks import Defence, register_defence, weighted_mean


@register_defence("my_defence")
class MyDefence(Defence):
    """One line describing the defence (shown by `python -m hierflsec list`)."""

    def aggregate(self, ctx, deltas, n_samples, names):
        X = torch.stack(deltas)
        dist = (X - X.median(0).values).norm(dim=1)          # distance from the median update
        cut = self.params.get("threshold", 2.0) * dist.median()
        keep = [i for i in range(len(deltas)) if dist[i] <= cut] or list(range(len(deltas)))
        agg = weighted_mean([deltas[i] for i in keep], [n_samples[i] for i in keep])
        flagged = [names[i] for i in range(len(deltas)) if i not in keep]
        return agg, {"flagged": flagged, "scores": dict(zip(names, dist.tolist()))}
