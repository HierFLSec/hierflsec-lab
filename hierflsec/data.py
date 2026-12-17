"""Datasets and hierarchical non-IID partitioning.

Partition is hierarchical: at every server, its pool of sample indices is split among
its children class by class, with proportions drawn from Dirichlet(alpha_level).
`alpha = [a0, a1, ...]` gives one concentration per server level, so
[0.5, 0.1] = moderately non-IID across regions/edges, strongly non-IID within an edge
(the "dual-layer non-IID" setting). A single number applies to every level.
"""
from __future__ import annotations
import numpy as np
import torch
from torch.utils.data import TensorDataset


def synthetic(n_train=6000, n_test=2000, n_classes=10, dim=32, sep=2.5, seed=0):
    """Gaussian class blobs. Fast, no download; for tests and smoke runs only."""
    rng = np.random.default_rng(seed)
    means = rng.normal(0, sep, size=(n_classes, dim))

    def make(n):
        y = rng.integers(0, n_classes, n)
        x = means[y] + rng.normal(0, 1.0, size=(n, dim))
        return torch.tensor(x, dtype=torch.float32), torch.tensor(y, dtype=torch.long)

    xtr, ytr = make(n_train)
    xte, yte = make(n_test)
    return TensorDataset(xtr, ytr), TensorDataset(xte, yte), {"n_classes": n_classes, "input": (dim,)}


def torchvision_dataset(name, root):
    """mnist / fashion-mnist / cifar10 via torchvision (downloads on first use).
    Pixels scaled to [0, 1], as is common for these datasets."""
    from torchvision import datasets
    cls = {"mnist": datasets.MNIST, "fashion-mnist": datasets.FashionMNIST,
           "cifar10": datasets.CIFAR10}[name]
    out = []
    for train in (True, False):
        ds = cls(root, train=train, download=True)
        x = torch.as_tensor(np.asarray(ds.data), dtype=torch.float32) / 255.0
        x = x.permute(0, 3, 1, 2).contiguous() if x.dim() == 4 else x.unsqueeze(1)
        y = torch.as_tensor(np.asarray(ds.targets), dtype=torch.long)
        out.append(TensorDataset(x, y))
    shape = (3, 32, 32) if name == "cifar10" else (1, 28, 28)
    return out[0], out[1], {"n_classes": 10, "input": shape}


def csv_dataset(path, label, test_path=None, test_frac=0.2, drop=(), standardize=True,
                seed=0, max_rows=None):
    """Any tabular dataset in CSV (e.g. IoT intrusion data such as N-BaIoT, CICIoT2023, TON_IoT).
    `label` is the label column; text labels are mapped to 0..K-1 (mapping saved in meta).
    Non-numeric feature columns are one-hot encoded; NaN/inf become 0. Features are
    standardised with the TRAIN mean/std. Without test_path, a stratified test_frac split."""
    import pandas as pd
    df = pd.read_csv(path, nrows=max_rows)
    tdf = pd.read_csv(test_path, nrows=max_rows) if test_path else None
    if label not in df.columns:
        raise ValueError(f"label column '{label}' not in {path}; columns: {list(df.columns)[:20]}")
    both = pd.concat([df, tdf], keys=["tr", "te"]) if tdf is not None else df
    both = both.drop(columns=[c for c in drop if c in both.columns])
    classes = sorted(both[label].astype(str).unique())
    yall = both[label].astype(str).map({c: i for i, c in enumerate(classes)}).to_numpy()
    X = pd.get_dummies(both.drop(columns=[label]), dtype="float32")
    X = X.apply(pd.to_numeric, errors="coerce").replace([np.inf, -np.inf], np.nan).fillna(0).to_numpy("float32")
    if tdf is not None:
        n = len(df)
        tr, te = np.arange(n), np.arange(n, len(X))
    else:
        rng = np.random.default_rng(seed)
        te = np.concatenate([rng.permutation(np.where(yall == k)[0])[:int(round(test_frac * (yall == k).sum()))]
                             for k in range(len(classes))])
        tr = np.setdiff1d(np.arange(len(X)), te)
    if standardize:
        mu, sd = X[tr].mean(0), X[tr].std(0) + 1e-6
        X = (X - mu) / sd
    mk = lambda i: TensorDataset(torch.from_numpy(X[i]), torch.from_numpy(yall[i]).long())
    return mk(tr), mk(te), {"n_classes": len(classes), "input": (X.shape[1],), "classes": classes}


MEDMNIST_SIZES = (28, 64, 128, 224)


def medmnist_info():
    """{subset: (task, n_channels, n_classes)} for every MedMNIST subset; None if not installed."""
    try:
        from medmnist import INFO
    except ImportError:
        return None
    return {k: (v["task"], v["n_channels"], len(v["label"])) for k, v in INFO.items()}


def medmnist_subsets():
    """Single-label 2D subsets that HierFLSec accepts."""
    info = medmnist_info() or {}
    return sorted(k for k, (task, _, _) in info.items() if task != "multi-label, binary-class" and not k.endswith("3d"))


def medmnist_dataset(subset, size=64, root="./data/medmnist"):
    """MedMNIST v2/v3 (Yang et al., Scientific Data 2023) through the official `medmnist`
    package (downloads the .npz from Zenodo on first use).

    Official splits: train -> partitioned among clients; test -> evaluation; val -> kept in
    meta["val"] (not used for training). Single-label 2D subsets only.
    Images are kept as uint8 NCHW to save memory (PathMNIST-64 train is 1.1 GB as uint8,
    4.4 GB as float); the engine converts each batch to float in [0, 1]."""
    import os
    try:
        import medmnist
        from medmnist import INFO
    except ImportError as e:
        raise ImportError("dataset = 'medmnist' needs the medmnist package: pip install -e \".[full]\"") from e
    if subset not in INFO:
        raise ValueError(f"unknown MedMNIST subset {subset!r}; single-label 2D subsets: {medmnist_subsets()}")
    info = INFO[subset]
    if info["task"] == "multi-label, binary-class":
        raise ValueError(f"MedMNIST subset {subset!r} is multi-label (several labels per image); only "
                         f"single-label subsets are supported for now: {medmnist_subsets()}")
    if subset.endswith("3d"):
        raise ValueError(f"MedMNIST subset {subset!r} is 3D (volumes); only 2D subsets are supported: "
                         f"{medmnist_subsets()}")
    if int(size) not in MEDMNIST_SIZES:
        raise ValueError(f"MedMNIST size must be one of {MEDMNIST_SIZES}, got {size}")
    size = int(size)
    os.makedirs(root, exist_ok=True)
    path = os.path.join(root, f"{subset}{'' if size == 28 else f'_{size}'}.npz")
    if not os.path.exists(path):                                       # download once (from Zenodo)
        getattr(medmnist, info["python_class"])(split="train", download=True, root=root, size=size)
    npz = np.load(path)

    def split(s):
        img = npz[f"{s}_images"]                                       # (N,H,W) or (N,H,W,3) uint8
        x = torch.from_numpy(np.ascontiguousarray(img))
        x = x.unsqueeze(1) if x.dim() == 3 else x.permute(0, 3, 1, 2).contiguous()
        y = torch.from_numpy(npz[f"{s}_labels"].reshape(-1).astype(np.int64))
        return TensorDataset(x, y)

    tr, va, te = split("train"), split("val"), split("test")
    ch = info["n_channels"]
    names = [info["label"][str(i)] for i in range(len(info["label"]))]
    return tr, te, {"n_classes": len(names), "input": (ch, size, size), "classes": names,
                    "model": "cnn_adaptive", "val": va, "source": f"medmnist {medmnist.__version__}"}


def as_float(x):
    """uint8 images (MedMNIST) -> float in [0, 1]; other tensors unchanged."""
    return x.float().div_(255.0) if x.dtype == torch.uint8 else x


def as_stored(x_float, like):
    """Back to the storage dtype after a data attack (uint8 images are re-quantised)."""
    return (x_float * 255.0).round_().clamp_(0, 255).to(torch.uint8) if like.dtype == torch.uint8 else x_float


def load(cfg):
    d = cfg["data"]
    name = d.get("name", d.get("dataset", "synthetic"))
    if name == "medmnist":
        if "subset" not in d:
            raise ValueError(f"dataset = 'medmnist' needs subset = one of {medmnist_subsets()}")
        return medmnist_dataset(d["subset"], d.get("size", 64), d.get("root", "./data/medmnist"))
    if name == "synthetic":
        return synthetic(seed=cfg["seed"], **d.get("synthetic", {}))
    if name == "csv":
        c = dict(d.get("csv", {}))
        if "path" not in c or "label" not in c:
            raise ValueError("dataset = 'csv' needs [data.csv] with at least path and label")
        return csv_dataset(seed=cfg["seed"], **c)
    return torchvision_dataset(name, d.get("root", "./data"))


def client_dirichlet(labels: np.ndarray, clients, alpha, rng, n_per_client=None):
    """Label-skew partition, non-IID degree alpha:
    every client gets the same number of samples (default: all data / number of clients),
    drawn with class proportions q ~ Dir(alpha * uniform) (Hsu, Qi & Brown, 2019).
    Small alpha -> each client holds only one or a few classes. Sampling is without
    replacement; when a class runs out, the client's proportions are renormalised over
    the classes that are left. Returns {client_name: indices}."""
    classes = np.unique(labels)
    pools = {c: list(rng.permutation(np.where(labels == c)[0])) for c in classes}
    n = n_per_client or len(labels) // len(clients)
    out = {}
    for cl in clients:
        q = rng.dirichlet([alpha] * len(classes))
        want = rng.multinomial(n, q)
        got = []
        deficit = 0
        for c, k in zip(classes, want):
            take = min(k, len(pools[c]))
            got += [pools[c].pop() for _ in range(take)]
            deficit += k - take
        while deficit > 0:                      # renormalise over classes still available
            left = [c for c in classes if pools[c]]
            if not left:
                break
            p = np.array([q[list(classes).index(c)] for c in left]) + 1e-12
            c = left[int(rng.choice(len(left), p=p / p.sum()))]
            got.append(pools[c].pop())
            deficit -= 1
        out[cl] = np.array(got, dtype=int)
    return out


def fedartml_split(labels: np.ndarray, clients, method="dirichlet", random_state=0, **kw):
    """Partition with the FedArtML library (SplitAsFederatedData.create_clients).
    Pass the parameter that belongs to the method: method="dirichlet" uses `alpha`
    (library default 1000, i.e. close to IID); method="percent_noniid" uses
    `percent_noniid` (0-100). The other parameter is ignored by the library."""
    from fedartml import SplitAsFederatedData
    fed = SplitAsFederatedData(random_state=random_state)
    idx_as_feature = np.arange(len(labels)).reshape(-1, 1)
    out, *_ = fed.create_clients(image_list=idx_as_feature, label_list=labels, num_clients=len(clients),
                                 prefix_cli="Local_node", method=method, **kw)
    parts = list(out["without_class_completion"].values())
    return {cl: np.array([int(row[0][0]) for row in part], dtype=int) for cl, part in zip(clients, parts)}


def class_dirichlet(labels: np.ndarray, clients, alpha, rng, min_size=1):
    """Alternative partition: each CLASS is split among clients with proportions ~ Dir(alpha).
    With very small alpha this also skews QUANTITY (most clients get almost nothing)."""
    k = len(clients)
    parts = [[] for _ in range(k)]
    for c in np.unique(labels):
        ic = np.where(labels == c)[0]
        rng.shuffle(ic)
        p = rng.dirichlet([alpha] * k)
        cuts = (np.cumsum(p) * len(ic)).astype(int)[:-1]
        for j, chunk in enumerate(np.split(ic, cuts)):
            parts[j].extend(chunk.tolist())
    for j in range(k):
        while len(parts[j]) < min_size:
            big = int(np.argmax([len(p) for p in parts]))
            parts[j].append(parts[big].pop())
    return {cl: np.array(p, dtype=int) for cl, p in zip(clients, parts)}


def hierarchical_dirichlet(labels: np.ndarray, root, alpha, rng, min_size=1):
    """Return {client_name: np.ndarray of indices}."""
    n_levels = max(n.level for n in root.walk())
    alphas = alpha if isinstance(alpha, (list, tuple)) else [alpha] * n_levels
    if len(alphas) < n_levels:
        alphas = list(alphas) + [alphas[-1]] * (n_levels - len(alphas))
    out = {}

    def split(node, idx):
        if node.is_client:
            out[node.name] = idx
            return
        k = len(node.children)
        a = alphas[node.level]
        parts = [[] for _ in range(k)]
        for c in np.unique(labels[idx]):
            ic = idx[labels[idx] == c]
            rng.shuffle(ic)
            p = rng.dirichlet([a] * k)
            cuts = (np.cumsum(p) * len(ic)).astype(int)[:-1]
            for j, chunk in enumerate(np.split(ic, cuts)):
                parts[j].extend(chunk.tolist())
        # guarantee every child has data (move samples from the largest child)
        for j in range(k):
            while len(parts[j]) < min_size:
                big = int(np.argmax([len(p) for p in parts]))
                parts[j].append(parts[big].pop())
        for child, p in zip(node.children, parts):
            split(child, np.array(p, dtype=int))

    split(root, np.arange(len(labels)))
    return out
