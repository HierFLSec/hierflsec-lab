"""Models: MLP for vectors / tabular data, small CNNs for MNIST-like and CIFAR-like images."""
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


def build(meta, name=None):
    shape = meta["input"]
    if name in (None, "auto"):
        name = "mlp" if len(shape) == 1 else ("cnn_cifar" if shape[0] == 3 else "cnn_mnist")
    if name == "mlp":
        return MLP(shape[0], meta["n_classes"])
    if name == "cnn_mnist":
        return CNNMnist(shape[0], meta["n_classes"])
    if name == "cnn_cifar":
        return CNNCifar(meta["n_classes"])
    raise ValueError(name)
