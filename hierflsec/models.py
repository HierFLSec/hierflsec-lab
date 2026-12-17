"""Models: MLP for vectors / tabular data, small CNNs for MNIST-like and CIFAR-like images,
and an adaptive CNN for any image size and number of channels (e.g. MedMNIST 28-224)."""
import math
import torch.nn as nn


class MLP(nn.Module):
    def __init__(self, dim, n_classes, hidden=64):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(dim, hidden), nn.ReLU(), nn.Linear(hidden, n_classes))

    def forward(self, x):
        return self.net(x)


class CNNMnist(nn.Module):
    def __init__(self, in_ch=1, n_classes=10):
        super().__init__()
        self.f = nn.Sequential(
            nn.Conv2d(in_ch, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2), nn.Flatten(),
            nn.Linear(64 * 7 * 7, 512), nn.ReLU(), nn.Dropout(0.5), nn.Linear(512, n_classes))

    def forward(self, x):
        return self.f(x)


class CNNCifar(nn.Module):
    def __init__(self, n_classes=10):
        super().__init__()
        self.f = nn.Sequential(
            nn.Conv2d(3, 32, 3, padding=1), nn.ReLU(), nn.Conv2d(32, 32, 3), nn.ReLU(),
            nn.MaxPool2d(2), nn.Dropout(0.25),
            nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(), nn.Conv2d(64, 64, 3), nn.ReLU(),
            nn.MaxPool2d(2), nn.Dropout(0.25), nn.Flatten(),
            nn.Linear(64 * 6 * 6, 512), nn.ReLU(), nn.Dropout(0.5), nn.Linear(512, n_classes))

    def forward(self, x):
        return self.f(x)


class CNNAdaptive(nn.Module):
    """Conv blocks (conv-BN-ReLU, max-pool) until the feature map is at most 8x8, then
    global-ish pooling to 4x4 and a small classifier. Works for any channels and size:
    28 -> 2 blocks, 64 -> 3, 128 -> 4, 224 -> 5. GroupNorm, not BatchNorm: the simulator
    aggregates parameters only, and GroupNorm has no running statistics to go stale."""
    def __init__(self, in_ch, n_classes, size):
        super().__init__()
        n_blocks = max(2, math.ceil(math.log2(size / 8)))
        layers, c = [], in_ch
        for i in range(n_blocks):
            out = min(32 * 2 ** i, 128)
            layers += [nn.Conv2d(c, out, 3, padding=1), nn.GroupNorm(8, out), nn.ReLU(), nn.MaxPool2d(2)]
            c = out
        self.features = nn.Sequential(*layers, nn.AdaptiveAvgPool2d(4), nn.Flatten())
        self.head = nn.Sequential(nn.Linear(c * 16, 256), nn.ReLU(), nn.Dropout(0.3), nn.Linear(256, n_classes))

    def forward(self, x):
        return self.head(self.features(x))


def build(meta, name=None):
    shape = meta["input"]
    if name in (None, "auto"):
        name = meta.get("model") or ("mlp" if len(shape) == 1 else
                                     "cnn_mnist" if tuple(shape) == (1, 28, 28) else
                                     "cnn_cifar" if tuple(shape) == (3, 32, 32) else "cnn_adaptive")
    if name == "cnn_adaptive":
        return CNNAdaptive(shape[0], meta["n_classes"], shape[-1])
    if name == "mlp":
        return MLP(shape[0], meta["n_classes"])
    if name == "cnn_mnist":
        return CNNMnist(shape[0], meta["n_classes"])
    if name == "cnn_cifar":
        return CNNCifar(meta["n_classes"])
    raise ValueError(name)
