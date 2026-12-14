"""Training-time attacks (Alqattan et al. ICANN 2024; High-Confidence Computing 2025).

  label_flip_untargeted  ULF  random permutation of the client's labels
  tlf_backdoor           TLF  ART backdoor pattern (add_pattern_bd); each class c is
                              relabelled (c + 1) % n_classes for a fraction p of its samples
  sign_flip_client       CSF  the client negates its trained model weights (w -> -w)
  sign_flip_server       SSF  an edge server negates its aggregated model weights

Sign flipping acts on the WEIGHTS, not on the update.

Further attacks (common in the FL-security literature):
  backdoor               all-to-one backdoor: trigger + label `target` on a fraction p
  scaling                model-replacement style boosting: delta * factor (Bagdasaryan et al. 2020)
  gaussian_client        client sends Gaussian noise instead of / added to its update
  gaussian_server        edge/regional server adds Gaussian noise to what it uploads
  broadcast_tamper       server perturbs the model it sends DOWN to its children

On tabular data (e.g. IoT CSV) the trigger sets `features` (default: last 4) to `value`.
A new attack is a small class on one hook (see hooks.py); register it with a new name.
"""
import numpy as np
import torch
from .hooks import Attack, register_attack


def _flip_weights_delta(ctx, delta, scale=1.0):
    """Child weights w' = w_parent + delta are replaced by -scale * w'; return the new delta."""
    w_parent = ctx.extra["parent_weights"]
    return -scale * (w_parent + delta) - w_parent


@register_attack("label_flip_untargeted")
class UntargetedLabelFlip(Attack):
    """ULF: the client's labels are randomly permuted ."""
    def client_data(self, ctx, x, y):
        return x, y[torch.from_numpy(ctx.rng.permutation(len(y)))]


def add_pattern(x, distance=2, pixel_value=1.0, features=None, value=5.0):
    """ART's add_pattern_bd (checkerboard near the bottom-right corner) for NCHW images.
    For flat feature vectors (tabular / IoT data) the `features` (default: last 4) are set to `value`."""
    if x.dim() == 4:
        from art.attacks.poisoning.perturbations import add_pattern_bd
        out = add_pattern_bd(x.numpy(), distance=distance, pixel_value=pixel_value, channels_first=True)
        return torch.from_numpy(out)
    x = x.clone()
    x[:, features if features is not None else slice(-4, None)] = value
    return x


def _trigger(params):
    return dict(distance=params.get("distance", 2), pixel_value=params.get("pixel_value", 1.0),
                features=params.get("features"), value=params.get("value", 5.0))


@register_attack("tlf_backdoor")
class TLFBackdoor(Attack):
    """TLF: targeted label flipping with a backdoor trigger.
    For every class c, a fraction p (default 1.0) of the
    client's samples of class c get the ART pattern and label (c + 1) % n_classes; the
    rest stay clean. ASR = fraction of triggered test samples classified as (y + 1) % n."""
    def client_data(self, ctx, x, y):
        p = self.params.get("p", 1.0)
        x, y = x.clone(), y.clone()
        n = self._n = ctx.n_classes
        y0 = y.clone()                    # select by ORIGINAL label, so c -> c+1 is not re-flipped
        for c in range(n):
            idx = torch.where(y0 == c)[0].numpy()
            k = int(round(p * len(idx)))
            if k == 0:
                continue
            sel = torch.from_numpy(ctx.rng.choice(idx, k, replace=False))
            x[sel] = add_pattern(x[sel], **_trigger(self.params))
            y[sel] = (c + 1) % n
        return x, y

    def evaluate(self, predict, x, y):
        xt = add_pattern(x, **_trigger(self.params))
        target = (y + 1) % getattr(self, "_n", self.params.get("n_classes", 10))
        return {"asr": float((predict(xt) == target).float().mean())}


@register_attack("sign_flip_client")
class ClientSignFlip(Attack):
    """CSF: after local training the client negates its model weights."""
    def client_update(self, ctx, delta):
        return _flip_weights_delta(ctx, delta, self.params.get("scale", 1.0))


@register_attack("sign_flip_server")
class ServerSignFlip(Attack):
    """SSF: the edge server negates its aggregated model after every aggregation. The negated model is also what its clients download in the next edge
    round, and what it uploads to its parent."""
    def server_broadcast(self, ctx, weights):
        return -self.params.get("scale", 1.0) * weights if ctx.local_round > 0 else weights

    def server_upload(self, ctx, delta):
        return _flip_weights_delta(ctx, delta, self.params.get("scale", 1.0))


@register_attack("backdoor")
class Backdoor(Attack):
    """All-to-one backdoor: a fraction p (default 0.5) of the client's samples whose label is
    not `target` get the trigger and label `target` (default 0). ASR = fraction of triggered
    test samples with true label != target that are classified as `target`."""
    def client_data(self, ctx, x, y):
        t, p = self.params.get("target", 0), self.params.get("p", 0.5)
        idx = torch.where(y != t)[0].numpy()
        k = int(round(p * len(idx)))
        if k == 0:
            return x, y
        sel = torch.from_numpy(ctx.rng.choice(idx, k, replace=False))
        x, y = x.clone(), y.clone()
        x[sel] = add_pattern(x[sel], **_trigger(self.params))
        y[sel] = t
        return x, y

    def evaluate(self, predict, x, y):
        t = self.params.get("target", 0)
        keep = y != t
        xt = add_pattern(x[keep], **_trigger(self.params))
        return {"asr": float((predict(xt) == t).float().mean())}


@register_attack("scaling")
class Scaling(Attack):
    """The client boosts its update: delta -> factor * delta (default factor 10)."""
    def client_update(self, ctx, delta):
        return delta * self.params.get("factor", 10.0)


@register_attack("gaussian_client")
class GaussianClient(Attack):
    """params: sigma (default 1.0); mode = "replace" (send pure noise) | "add"."""
    def client_update(self, ctx, delta):
        noise = torch.from_numpy(ctx.rng.normal(0, self.params.get("sigma", 1.0), delta.numel()).astype("float32"))
        return noise if self.params.get("mode", "replace") == "replace" else delta + noise


@register_attack("gaussian_server")
class GaussianServer(Attack):
    """An edge/regional server adds Gaussian noise (sigma) to the update it uploads."""
    def server_upload(self, ctx, delta):
        return delta + torch.from_numpy(ctx.rng.normal(0, self.params.get("sigma", 0.1), delta.numel()).astype("float32"))


@register_attack("broadcast_tamper")
class BroadcastTamper(Attack):
    """A server perturbs the model it sends down: weights + N(0, sigma) (default 0.1)."""
    def server_broadcast(self, ctx, weights):
        return weights + torch.from_numpy(ctx.rng.normal(0, self.params.get("sigma", 0.1), weights.numel()).astype("float32"))
