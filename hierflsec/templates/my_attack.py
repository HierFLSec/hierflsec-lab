"""Template for a new attack. Rename the file and the name in @register_attack, fill in ONE
or more hooks, then add  plugins = ["my_attack.py"]  to your config and use
  [[attacks]]
  name = "my_attack"
  on = "clients"          # or "edges", "servers", a level number
  fraction = 0.1          # or count = 5, or targets = [...]
  placement = "distributed"
  params = { strength = 2.0 }

Hooks (delete the ones you do not need; unused hooks change nothing):
  client_data(ctx, x, y)        once, before training: poison the client's data
  client_update(ctx, delta)     every round: change what a client sends up
  server_upload(ctx, delta)     every round: a malicious edge/regional server, upward
  server_broadcast(ctx, w)      every round: a malicious server, downward to its children
  evaluate(predict, x, y)       after every global round: your own metric, e.g. ASR

`delta` is a flat tensor = child model - model it received. ctx.extra["parent_weights"]
holds the received model. ctx.rng is a seeded numpy Generator: use it for randomness so
runs are reproducible. self.params holds the params from the config.
"""
import torch
from hierflsec.hooks import Attack, register_attack


@register_attack("my_attack")
class MyAttack(Attack):
    """One line describing the attack (shown by `python -m hierflsec list`)."""

    def client_update(self, ctx, delta):
        strength = self.params.get("strength", 2.0)
        return -strength * delta            # example: send the reversed, boosted update

    # def client_data(self, ctx, x, y):
    #     return x, y
    #
    # def evaluate(self, predict, x, y):
    #     return {"my_asr": float((predict(x) == 0).float().mean())}
