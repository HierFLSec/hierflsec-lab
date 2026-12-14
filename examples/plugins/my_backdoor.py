"""Example of a user-written attack: a backdoor with its own trigger.

Use it from a config:
    plugins = ["examples/plugins/my_backdoor.py"]     # path relative to the config file

    [[attacks]]
    name = "my_backdoor"
    on = "clients"
    fraction = 0.1
    params = { target = 7, p = 0.5 }

Hooks used:
    client_data  poisons the chosen clients' data once, before training
    evaluate     after every global round: share of triggered test samples classified as `target`
"""
import torch
from hierflsec.hooks import Attack, register_attack


@register_attack("my_backdoor")
class MyBackdoor(Attack):
    """Backdoor with a white 4x4 square in the corner (images) -> class `target`."""

    def trigger(self, x):
        x = x.clone()
        if x.dim() == 4:                       # images: (batch, channels, height, width)
            x[:, :, -4:, -4:] = 1.0            # white 4x4 square, bottom-right corner
        else:                                  # tabular / IoT: set the last 3 features
            x[:, -3:] = self.params.get("value", 5.0)
        return x

    def client_data(self, ctx, x, y):
        t, p = self.params.get("target", 0), self.params.get("p", 0.5)
        idx = torch.where(y != t)[0]
        k = int(p * len(idx))
        if k == 0:
            return x, y
        sel = idx[torch.from_numpy(ctx.rng.permutation(len(idx))[:k])]   # ctx.rng: seeded, reproducible
        x, y = x.clone(), y.clone()
        x[sel] = self.trigger(x[sel])
        y[sel] = t
        return x, y

    def evaluate(self, predict, x, y):
        t = self.params.get("target", 0)
        keep = y != t
        return {"my_asr": float((predict(self.trigger(x[keep])) == t).float().mean())}
