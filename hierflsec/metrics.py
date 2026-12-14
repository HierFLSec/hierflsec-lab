"""Result metrics, computed on the global model after every global round.

Always logged: accuracy, mr (misclassification rate), loss, recall_<class>, and each
attack's own metric (e.g. asr). Add more with
    [analysis]
    metrics = ["f1_macro", "precision_macro", "balanced_accuracy"]
or write your own (python -m hierflsec new metric NAME) and list it the same way.
"""
import torch
from .hooks import register_metric


def _confusion(pred, y, k):
    return torch.bincount(y * k + pred, minlength=k * k).reshape(k, k).float()


def _prf(predict, x, y, n_classes):
    C = _confusion(predict(x), y, n_classes)
    tp = C.diag()
    prec = tp / C.sum(0).clamp_min(1)
    rec = tp / C.sum(1).clamp_min(1)
    f1 = 2 * prec * rec / (prec + rec).clamp_min(1e-12)
    present = C.sum(1) > 0
    return prec[present], rec[present], f1[present]


@register_metric("f1_macro")
def f1_macro(predict, x, y, n_classes=10, **_):
    """Macro-averaged F1 over the classes present in the test set."""
    return {"f1_macro": float(_prf(predict, x, y, n_classes)[2].mean())}


@register_metric("precision_macro")
def precision_macro(predict, x, y, n_classes=10, **_):
    """Macro-averaged precision."""
    return {"precision_macro": float(_prf(predict, x, y, n_classes)[0].mean())}


@register_metric("balanced_accuracy")
def balanced_accuracy(predict, x, y, n_classes=10, **_):
    """Mean recall over classes (robust to class imbalance, e.g. IoT attack traffic)."""
    return {"balanced_accuracy": float(_prf(predict, x, y, n_classes)[1].mean())}
