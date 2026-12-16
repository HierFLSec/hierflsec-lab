"""Template for your own result metric. It runs on the global model after EVERY global
round; its columns go to global.csv / curves.csv and are plotted per round in the report.
Add  plugins = ["my_metric.py"]  and  [analysis] metrics = ["my_metric"]  to your config.

predict(x) -> predicted labels; x, y = the test set; logits = model outputs on x;
n_classes = number of classes. Return {column_name: float}.
"""
from hierflsec.hooks import register_metric


@register_metric("my_metric")
def my_metric(predict, x, y, logits=None, n_classes=10, **_):
    """Example: accuracy on class 0 only, and the mean confidence of the model."""
    m = y == 0
    acc0 = float((predict(x[m]) == 0).float().mean()) if m.any() else float("nan")
    conf = float(logits.softmax(1).max(1).values.mean())
    return {"acc_class0": acc0, "confidence": conf}
