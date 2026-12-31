"""Tests for the v2 research interface: config loading, attacker placement, defences,
CSV data, plugins and the one-command experiment runner."""
import os, shutil, subprocess, sys, textwrap
import numpy as np
import pandas as pd
import pytest
import torch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from hierflsec.config import load_config, check_and_expand, ConfigError   # noqa: E402
from hierflsec.hooks import Context, DEFENCES                               # noqa: E402
from hierflsec import defences as _d, attacks as _a                         # noqa: E402,F401

HFL3 = os.path.join(ROOT, "configs", "hfl", "3L.toml")


def _targets(cfg, **spec):
    c = dict(cfg)
    c["attacks"] = [{"name": "tlf_backdoor", **spec}]
    return check_and_expand(c)["attacks"][0]["targets"]


def test_distributed_alternates_regions():
    t = _targets(load_config(HFL3), on="clients", fraction=0.05, placement="distributed")
    assert t == ["client1", "client26", "client51", "client76", "client6"]


def test_clustered_fills_one_edge_first():
    t = _targets(load_config(HFL3), on="clients", count=6, placement="clustered")
    assert t == ["client1", "client2", "client3", "client4", "client5", "client6"]


def test_within_regions_takes_all_their_clients():
    t = _targets(load_config(HFL3), on="clients", within=["region1", "region2"])
    assert len(t) == 50 and set(t) == {f"client{i}" for i in range(1, 51)}


def test_edges_by_fraction():
    t = _targets(load_config(HFL3), on="edges", fraction=0.5, placement="clustered")
    assert len(t) == 10 and all(x.startswith("server") for x in t)


def test_unknown_names_give_helpful_errors():
    cfg = load_config(HFL3)
    with pytest.raises(ConfigError, match="available"):
        check_and_expand({**cfg, "attacks": [{"name": "no_such_attack", "count": 1}]})
    with pytest.raises(ConfigError, match="only 100 candidates"):
        _targets(cfg, on="clients", count=101)


def test_extends_and_overrides(tmp_path):
    f = tmp_path / "child.toml"
    f.write_text(f"extends = '{HFL3}'\nname = \"child\"\n[federated]\nrounds = [3, 1]\n")   # literal string: Windows backslashes
    c = load_config(str(f), {"local.lr": 0.5})
    assert c["name"] == "child" and c["federated"]["rounds"] == [3, 1]
    assert c["federated"]["participation"] == [1.0, 0.1]      # inherited
    assert c["local"]["lr"] == 0.5 and c["data"]["dataset"] == "mnist"


def _ctx():
    return Context("s", 1, 0, 0, np.random.default_rng(0), 10, {"parent_weights": torch.zeros(20)})


@pytest.mark.parametrize("name", ["median", "trimmed_mean", "krum", "multi_krum", "bulyan",
                                  "norm_clip", "geomed", "foolsgold", "mds_kmeans", "fedavg"])
def test_robust_defences_resist_one_outlier(name):
    g = torch.Generator().manual_seed(0)
    benign = [torch.ones(20) + 0.05 * torch.randn(20, generator=g) for _ in range(9)]
    deltas = benign + [torch.full((20,), -50.0)]
    names = [f"c{i}" for i in range(10)]
    agg, info = DEFENCES[name](f=1).aggregate(_ctx(), deltas, [1] * 10, names)
    assert agg.shape == (20,)
    if name == "fedavg":
        assert agg.mean() < 0              # FedAvg is pulled away by the outlier
    elif name != "foolsgold":              # FoolsGold targets Sybils, not single outliers
        assert (agg - 1).abs().max() < 1.0, name
    if "scores" in info and name not in ("foolsgold",):
        assert max(info["scores"], key=info["scores"].get) == "c9", name


def test_csv_dataset(tmp_path):
    from hierflsec.data import csv_dataset
    rng = np.random.default_rng(0)
    df = pd.DataFrame(rng.normal(size=(300, 5)), columns=list("abcde"))
    df["proto"] = rng.choice(["tcp", "udp"], 300)
    df["label"] = rng.choice(["benign", "mirai", "gafgyt"], 300)
    p = tmp_path / "iot.csv"; df.to_csv(p, index=False)
    tr, te, meta = csv_dataset(str(p), "label", test_frac=0.2)
    assert meta["n_classes"] == 3 and meta["classes"] == ["benign", "gafgyt", "mirai"]
    assert meta["input"] == (7,)                           # 5 numeric + 2 one-hot
    assert len(tr) + len(te) == 300 and abs(len(te) - 60) <= 3
    assert abs(tr.tensors[0].mean()) < 0.1                 # standardised


def test_template_plugins_load_and_run(tmp_path):
    for kind in ("attack", "defence"):
        r = subprocess.run([sys.executable, "-m", "hierflsec", "new", kind, f"student_{kind}"],
                           cwd=tmp_path, env={**os.environ, "PYTHONPATH": ROOT}, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    cfg = tmp_path / "exp.toml"
    cfg.write_text(textwrap.dedent('''
        name = "plug"
        plugins = ["student_attack.py", "student_defence.py"]
        [experiment]
        seeds = [0]
        [data]
        dataset = "synthetic"
        partition = "iid"
        [topology]
        shape = [2, 3]
        [federated]
        rounds = [2, 1]
        participation = [1.0, 1.0]
        [local]
        optimizer = "sgd"
        lr = 0.05
        [[attacks]]
        name = "student_attack"
        on = "clients"
        count = 1
        [defence]
        level1 = { name = "student_defence" }
    '''))
    r = subprocess.run([sys.executable, "-m", "hierflsec", "run", str(cfg), "--out", str(tmp_path / "res")],
                       cwd=tmp_path, env={**os.environ, "PYTHONPATH": ROOT}, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    out = next((tmp_path / "res").glob("*_plug"))
    s = pd.read_csv(out / "summary.csv")
    assert list(s.variant) == ["clean", "attacked"]
    assert (out / "report.md").exists() and (out / "mr_by_round.png").exists()


def test_centralized_mode_pools_all_client_data_and_applies_data_attacks():
    from hierflsec.engine import Simulator
    base = {"seed": 0, "data": {"dataset": "synthetic", "partition": "iid",
                                "synthetic": {"n_train": 1200, "n_test": 300}},
            "topology": {"shape": [10]}, "federated": {"mode": "centralized", "rounds": [2]},
            "local": {"optimizer": "sgd", "lr": 0.05}}
    sim = Simulator({**base, "attacks": [{"name": "label_flip_untargeted", "on": "clients", "count": 3}]})
    assert list(sim.client_data) == ["__central__"] and len(sim.client_data["__central__"][1]) == 1200
    _, ev = sim.run()
    assert 0 <= ev["mr"] <= 1
    with pytest.raises(ConfigError, match="only data attacks"):
        check_and_expand({**base, "attacks": [{"name": "sign_flip_client", "on": "clients", "count": 1}]})


def test_cml_config_matches_2l_clients():
    c = check_and_expand(load_config(os.path.join(ROOT, "configs", "hfl", "CML.toml")))
    assert c["federated"]["mode"] == "centralized" and c["federated"]["rounds"] == [20]
    from hierflsec.topology import build_topology
    assert len(build_topology(c).clients()) == 100


def test_mixed_depth_and_six_levels_run(tmp_path):
    from hierflsec.engine import Simulator
    cfg = load_config(os.path.join(ROOT, "configs", "examples", "mixed_depth.toml"))
    c = check_and_expand(cfg)
    assert set(c["attacks"][0]["targets"]) <= {"edgeB", "edgeA1", "edgeA2"}     # edges at two depths
    c["output"] = {"dir": str(tmp_path)}
    _, ev = Simulator(c).run()
    assert "f1_macro" in ev and "balanced_accuracy" in ev
    six = {**cfg, "attacks": [], "topology": {"shape": [2, 2, 2, 2, 2]}, "output": {"dir": str(tmp_path)},
           "federated": {"rounds": [1, 1, 1, 1, 1], "participation": [1, 1, 1, 1, 1]}}
    sim = Simulator(six)
    assert sim.depth == 6
    sim.run()


def test_user_metric_plugin_is_logged_and_plotted(tmp_path):
    r = subprocess.run([sys.executable, "-m", "hierflsec", "new", "metric", "conf_metric"],
                       cwd=tmp_path, env={**os.environ, "PYTHONPATH": ROOT}, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    cfg = tmp_path / "m.toml"
    cfg.write_text(textwrap.dedent('''
        name = "m"
        plugins = ["conf_metric.py"]
        [experiment]
        seeds = [0]
        [analysis]
        metrics = ["conf_metric"]
        [data]
        dataset = "synthetic"
        partition = "iid"
        [topology]
        shape = [2, 2]
        [federated]
        rounds = [2, 1]
        participation = [1.0, 1.0]
        [local]
        optimizer = "sgd"
        lr = 0.05
    '''))
    r = subprocess.run([sys.executable, "-m", "hierflsec", "run", str(cfg), "--out", str(tmp_path / "res")],
                       cwd=tmp_path, env={**os.environ, "PYTHONPATH": ROOT}, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-1500:]
    m = next((tmp_path / "res").glob("*_m"))
    cur = pd.read_csv(m / "curves.csv")
    assert {"acc_class0", "confidence"} <= set(cur.columns)
    assert (m / "confidence_by_round.png").exists()


def test_example_plugin_backdoor_runs(tmp_path):
    r = subprocess.run([sys.executable, "-m", "hierflsec", "run",
                        os.path.join(ROOT, "configs", "examples", "plugin_backdoor.toml"),
                        "--seeds", "0", "--set", "federated.rounds=[3,1]", "--out", str(tmp_path)],
                       env={**os.environ, "PYTHONPATH": ROOT}, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-1500:]
    s = pd.read_csv(next(tmp_path.glob("*_plugin_backdoor")) / "summary.csv").set_index("variant")
    assert s.loc["attacked", "final_my_asr"] > s.loc["clean", "final_my_asr"]


def test_exp_folder_paths_resolve_from_main_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(ROOT)
    c = check_and_expand(load_config(os.path.join(ROOT, "exp", "3L_tlf10_fedavg_mnist.toml")))
    assert c["name"] == "3L_tlf10_fedavg_mnist" and c["data"]["dataset"] == "mnist"
    assert len(c["attacks"][0]["targets"]) == 10



def test_result_folder_has_date_and_never_overwrites(tmp_path):
    import re
    from hierflsec.experiment import _result_dir
    a = _result_dir(str(tmp_path), "3L_tlf10")
    b = _result_dir(str(tmp_path), "3L_tlf10")
    assert a != b and re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{4,6}_3L_tlf10", os.path.basename(a))
    assert os.path.basename(_result_dir(str(tmp_path), "fixed", timestamp=False)) == "fixed"


def test_experiment_name_is_the_file_name_not_the_parent(tmp_path):
    f = tmp_path / "3L_tlf10_median_mnist.toml"
    f.write_text(f"extends = '{HFL3}'\n")
    assert load_config(str(f))["name"] == "3L_tlf10_median_mnist"      # not "3L" from the parent
    g = tmp_path / "other.toml"
    g.write_text(f"extends = '{HFL3}'\nname = 'explicit'\n")
    assert load_config(str(g))["name"] == "explicit"


# ---------- MedMNIST (offline: a fake .npz with the official file name and layout) ----------
def _fake_medmnist(root, subset, size, ch, n_classes, n=(120, 20, 40)):
    rng = np.random.default_rng(0)
    arrs = {}
    for split, k in zip(("train", "val", "test"), n):
        shape = (k, size, size) if ch == 1 else (k, size, size, 3)
        arrs[f"{split}_images"] = rng.integers(0, 256, shape, dtype=np.uint8)
        arrs[f"{split}_labels"] = rng.integers(0, n_classes, (k, 1))
    name = f"{subset}{'' if size == 28 else f'_{size}'}.npz"
    np.savez(os.path.join(root, name), **arrs)


@pytest.mark.parametrize("subset,size,ch,k", [("pathmnist", 64, 3, 9), ("pneumoniamnist", 28, 1, 2)])
def test_medmnist_loader_channels_sizes_and_model(tmp_path, subset, size, ch, k):
    pytest.importorskip("medmnist")
    from hierflsec.data import medmnist_dataset
    from hierflsec.models import build
    _fake_medmnist(str(tmp_path), subset, size, ch, k)
    tr, te, meta = medmnist_dataset(subset, size, root=str(tmp_path))
    assert meta["input"] == (ch, size, size) and meta["n_classes"] == k and len(meta["classes"]) == k
    assert tr.tensors[0].dtype == torch.uint8 and tuple(tr.tensors[0].shape[1:]) == (ch, size, size)
    assert len(tr) == 120 and len(te) == 40 and len(meta["val"]) == 20      # official splits kept
    m = build(meta)
    assert type(m).__name__ == "CNNAdaptive"
    assert m(tr.tensors[0][:2].float() / 255).shape == (2, k)


def test_medmnist_refuses_multilabel_and_3d():
    pytest.importorskip("medmnist")
    base = {"seed": 0, "topology": {"shape": [2]}, "federated": {"rounds": [1]}, "local": {}}
    for sub, word in [("chestmnist", "multi-label"), ("organmnist3d", "3D")]:
        with pytest.raises(ConfigError, match=word):
            check_and_expand({**base, "data": {"name": "medmnist", "subset": sub}})


def test_medmnist_end_to_end_with_patch_backdoor_and_recall(tmp_path):
    pytest.importorskip("medmnist")
    pytest.importorskip("art")
    from hierflsec.experiment import run_experiment
    _fake_medmnist(str(tmp_path), "pathmnist", 64, 3, 9, n=(300, 30, 90))
    cfg = {"name": "mm", "seed": 0,
           "data": {"name": "medmnist", "subset": "pathmnist", "size": 64, "root": str(tmp_path),
                    "partition": "client_dirichlet", "alpha": 0.5},
           "topology": {"shape": [2, 3]}, "federated": {"rounds": [2, 1], "participation": [1.0, 1.0]},
           "local": {"optimizer": "sgd", "lr": 0.05, "batch_size": 16},
           "attacks": [{"name": "tlf_backdoor", "on": "clients", "count": 1}],
           "experiment": {"seeds": [0], "device": "cpu"}}
    out, summary = run_experiment(cfg, out=str(tmp_path / "res"))
    assert {"final_recall_0", "final_recall_8", "final_asr", "wall_time_s"} <= set(summary.columns)
    rep = open(os.path.join(out, "report.md"), encoding="utf-8").read()
    assert "Recall per class" in rep and "Device: `cpu`" in rep
    assert "adipose" in rep.lower() or "0:" in rep                  # class names from MedMNIST INFO


def test_device_resolution():
    from hierflsec.engine import resolve_device
    assert resolve_device("cpu").type == "cpu"
    assert resolve_device("auto").type in ("cpu", "cuda", "mps")
    if not torch.cuda.is_available():
        with pytest.raises(RuntimeError, match="no CUDA"):
            resolve_device("cuda")


def test_data_name_overrides_inherited_dataset():
    pytest.importorskip("medmnist")
    c = check_and_expand(load_config(os.path.join(ROOT, "exp", "3L_tlf10_fedavg_pathmnist64.toml")))
    assert c["data"]["dataset"] == "medmnist" and c["data"]["subset"] == "pathmnist" and "name" not in c["data"]


def test_sign_flip_and_holm():
    from hierflsec.analysis import sign_flip_test, holm
    assert sign_flip_test([0.1, 0.2, 0.3]) == 0.25            # floor 2/2^3
    assert abs(sign_flip_test([1, 2, 3, 4, 5, 6]) - 2 / 64) < 1e-12
    assert sign_flip_test([0, 0, 0]) == 1.0
    h = holm([0.01, 0.04, 0.03])
    assert np.allclose(h, [0.03, 0.06, 0.06])


def test_compare_command(tmp_path):
    import pandas as pd
    from hierflsec.__main__ import main
    for name, shift in (("A", 0.0), ("B", 0.05)):
        d = tmp_path / name; d.mkdir()
        rows = [{"variant": "attacked", "seed": s, "final_mr": 0.2 + shift + 0.001 * s,
                 "final_accuracy": 0.8 - shift - 0.001 * s} for s in range(6)]
        pd.DataFrame(rows).to_csv(d / "per_run.csv", index=False)
    main(["compare", str(tmp_path / "A"), str(tmp_path / "B")])
    t = pd.read_csv(tmp_path / "B" / "compare.csv")
    r = t.set_index("metric").loc["final_mr"]
    assert abs(r["diff_mean"] - 0.05) < 1e-9 and abs(r["p_signflip"] - 2 / 64) < 1e-12
    assert "Holm" in (tmp_path / "B" / "compare.md").read_text(encoding="utf-8")


# ---------- detection ground truth ----------
def _detection_run(tmp_path, participation, defence, attack, seed=0):
    from hierflsec.engine import Simulator
    cfg = {"name": "truth", "seed": seed,
           "data": {"dataset": "synthetic", "partition": "iid", "synthetic": {"n_train": 600, "n_test": 100}},
           "topology": {"shape": [4, 5]},
           "federated": {"rounds": [4, 2], "participation": participation},
           "local": {"epochs": 1, "batch_size": 32, "lr": 0.01, "optimizer": "sgd"},
           "attacks": [attack], "defence": defence,
           "output": {"dir": str(tmp_path)}}
    out, _ = Simulator(cfg).run()
    return pd.read_csv(os.path.join(out, "nodes.csv")), pd.read_csv(os.path.join(out, "aggregations.csv"))


def test_edge_is_malicious_only_when_its_attacker_took_part(tmp_path):
    atk = {"name": "label_flip_untargeted", "targets": ["client1"]}     # under edge1_1
    nodes, agg = _detection_run(tmp_path, [1.0, 0.2], {"level0": {"name": "multi_krum", "f": 1}}, atk)
    sampled = set(nodes[(nodes.role == "client") & (nodes.node == "client1")].global_round)
    assert 0 < len(sampled) < 4                            # the attacker sits out some rounds
    e = nodes[nodes.node == "edge1_1"].set_index("global_round")
    assert set(e.index[e.malicious]) == sampled            # malicious exactly in those rounds
    assert e.has_attacker.all()                            # the static label is still logged
    cloud = agg[agg.level == 0].set_index("global_round")
    assert {g for g, n in cloud.n_malicious.items() if n == 1} == sampled
    assert (cloud.n_has_attacker == 1).all()
    assert ((cloud.tp + cloud.fp) == cloud.n_flagged).all()


def test_attacker_removed_at_the_edge_does_not_taint_the_upload(tmp_path):
    atk = {"name": "scaling", "targets": ["client1"], "params": {"factor": 1000.0}}
    nodes, agg = _detection_run(tmp_path, [1.0, 1.0], {"level1": {"name": "krum", "f": 1}}, atk)
    edge = agg[agg.server == "edge1_1"]
    assert (edge.tp == 1).all()                            # the huge update is always rejected
    assert not nodes[nodes.node == "edge1_1"].malicious.any()
    assert (agg[agg.level == 0].n_malicious == 0).all()


def test_malicious_server_is_always_malicious(tmp_path):
    atk = {"name": "sign_flip_server", "targets": ["edge1_2"]}
    nodes, _ = _detection_run(tmp_path, [1.0, 0.2], {}, atk)
    assert nodes[nodes.node == "edge1_2"].malicious.all()
    assert not nodes[nodes.node == "edge1_1"].malicious.any()


def _detection_run_4l(tmp_path, defence):
    from hierflsec.engine import Simulator
    cfg = {"name": "truth4", "seed": 0,
           "data": {"dataset": "synthetic", "partition": "iid", "synthetic": {"n_train": 600, "n_test": 100}},
           "topology": {"shape": [2, 3, 4]},                # cloud -> 2 regional -> 3 edges each -> 4 clients
           "federated": {"rounds": [3, 1, 2], "participation": [1.0, 1.0, 1.0]},
           "local": {"epochs": 1, "batch_size": 32, "lr": 0.01, "optimizer": "sgd"},
           "attacks": [{"name": "scaling", "targets": ["client1"], "params": {"factor": 1000.0}}],
           "defence": defence, "output": {"dir": str(tmp_path)}}
    out, _ = Simulator(cfg).run()
    n = pd.read_csv(os.path.join(out, "nodes.csv"))
    s = n[(n.role == "server") & n.has_attacker]          # the attacker's edge and regional server
    return {lvl: d.malicious.to_numpy() for lvl, d in s.groupby("level")}


def test_ground_truth_propagates_through_four_levels(tmp_path):
    """The label follows the attack up the tree and stops where a defence removes it."""
    r = _detection_run_4l(tmp_path / "a", {})                                    # no defence
    assert r[1].all() and r[2].all()
    r = _detection_run_4l(tmp_path / "b", {"level2": {"name": "krum", "f": 1}})  # removed at the edge
    assert not r[1].any() and not r[2].any()
    r = _detection_run_4l(tmp_path / "c", {"level1": {"name": "krum", "f": 1}})  # removed at the regional server
    assert r[2].all() and not r[1].any()
