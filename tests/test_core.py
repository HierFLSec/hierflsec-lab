import copy, tomllib
import numpy as np, torch, pytest
from hierflsec.engine import Simulator
from hierflsec import topology as T, mds
from hierflsec.analysis import auc, summarize_run, ci95, mds_analysis
from hierflsec.sweep import run_sweep
from hierflsec.attacks import add_pattern

BASE = {
    "name": "t", "seed": 0,
    "topology": {"shape": [4, 3]},
    "data": {"dataset": "synthetic", "partition": "client_dirichlet", "alpha": 1.0,
             "synthetic": {"n_train": 1200, "n_test": 400}},
    "local": {"optimizer": "adam", "lr": 0.01, "epochs": 1, "batch_size": 32},
    "federated": {"rounds": [3, 2], "participation": [1.0, 1.0]},
    "output": {"dir": "/tmp/hierflsec_test_runs"},
}


def cfg(**kw):
    c = copy.deepcopy(BASE)
    for k, v in kw.items():
        c[k] = v
    return c


# ---------- structure and regressions ----------
def test_topology_children_all_kept():
    r = T.from_dict({"cloud0": {"s1": ["c1", "c2", "c3"], "s2": ["c4", "c5"]}})
    assert [len(s.children) for s in r.children] == [3, 2]
    assert len(r.clients()) == 5


@pytest.mark.parametrize("f,depth", [("2L", 2), ("3L", 3), ("4L", 4)])
def test_hfl_configs_parse(f, depth):
    c = tomllib.load(open(f"configs/hfl/{f}.toml", "rb"))
    r = T.build_topology(c)
    assert T.depth(r) == depth and len(r.clients()) == 100
    assert len(c["federated"]["rounds"]) == depth - 1


def test_edges_train_every_global_round():
    sim = Simulator(cfg())
    sim.run()
    aggs = [r for r in sim.log.rows["aggregations"] if r["level"] == 1]
    assert len(aggs) == 3 * 4 * 2


def test_deterministic():
    _, a = Simulator(cfg()).run()
    _, b = Simulator(cfg()).run()
    assert a["accuracy"] == b["accuracy"]


def test_fedavg_learns():
    _, ev = Simulator(cfg()).run()
    assert ev["accuracy"] > 0.5 and abs(ev["mr"] - (1 - ev["accuracy"])) < 1e-9


def test_partition_covers_all_samples():
    sim = Simulator(cfg())
    assert sum(len(v[1]) for v in sim.client_data.values()) == 1200   # 12 clients x 100


def test_init_training_holds_out_cloud_data():
    sim = Simulator(cfg(federated={"rounds": [2, 1], "init_training": {"samples": 100}}))
    assert 1100 - 12 <= sum(len(v[1]) for v in sim.client_data.values()) <= 1100   # 1100 // 12 each
    sim.run()


def test_client_updates_nonzero_and_independent():
    sim = Simulator(cfg())
    w = sim._get()
    d1, *_ = sim._train_client(sim.root.clients()[0], w, 0, 0)
    w_before = w.clone()
    d2, *_ = sim._train_client(sim.root.clients()[1], w, 0, 0)
    assert d1.norm() > 0 and d2.norm() > 0
    assert torch.equal(w, w_before)


def test_rotate_sampling_without_repeats():
    # 10% of 5 children -> ceil -> 1 per round; 2 rounds -> 2 different children
    sim = Simulator(cfg(topology={"shape": [2, 5]}, federated={"rounds": [1, 2], "participation": [1.0, 0.1]}))
    sim.run()
    rows = [r for r in sim.log.rows["nodes"] if r["role"] == "client" and r["parent"] == "edge1_1"]
    assert len(rows) == 2 and rows[0]["node"] != rows[1]["node"]


# ---------- attacks ----------
def test_ulf_is_a_permutation():
    sim = Simulator(cfg(attacks=[{"name": "label_flip_untargeted", "targets": ["client1"]}]))
    clean = Simulator(cfg())
    y_att, y_cln = sim.client_data["client1"][1], clean.client_data["client1"][1]
    assert sorted(y_att.tolist()) == sorted(y_cln.tolist()) and not torch.equal(y_att, y_cln)


def test_art_pattern_positions():
    x = torch.zeros(1, 1, 28, 28)
    p = add_pattern(x)[0, 0]
    assert {(int(i), int(j)) for i, j in zip(*torch.where(p == 1))} == {(26, 26), (25, 25), (26, 24), (24, 26)}


def test_tlf_relabels_c_to_c_plus_1():
    c = cfg(attacks=[{"name": "tlf_backdoor", "targets": ["client1"], "params": {"p": 1.0}}])
    y_att = Simulator(c).client_data["client1"][1]
    y_cln = Simulator(cfg()).client_data["client1"][1]
    assert torch.equal(y_att, (y_cln + 1) % 10)


def test_csf_negates_client_weights():
    sim = Simulator(cfg(attacks=[{"name": "sign_flip_client", "targets": ["client1"]}]))
    w = sim._get()
    d, *_ = sim._train_client(sim.root.clients()[0], w, 0, 0)
    honest = Simulator(cfg())
    d0, *_ = honest._train_client(honest.root.clients()[0], w, 0, 0)
    assert torch.allclose(w + d, -(w + d0), atol=1e-6)


def test_ssf_negates_edge_weights():
    c = cfg(topology={"shape": [2, 2]}, federated={"rounds": [1, 1]},
            attacks=[{"name": "sign_flip_server", "targets": ["edge1_1"]}])
    sim = Simulator(c)
    w0 = sim._get()
    sim._run_server(sim.root, w0, 0)
    honest = Simulator(cfg(topology={"shape": [2, 2]}, federated={"rounds": [1, 1]}))
    w_h, *_ = honest._run_server(honest.root.children[0], w0, 0)
    assert torch.allclose(sim._edge_models["edge1_1"], -w_h, atol=1e-5)


def test_client_sign_flip_has_effect():
    hard = {"dataset": "synthetic", "partition": "client_dirichlet", "alpha": 1.0,
            "synthetic": {"n_train": 1200, "n_test": 400, "sep": 0.4}}
    # one edge round: with two edge rounds a fully malicious edge flips twice and the
    # weight negation cancels out (a property of weight-level sign flipping)
    fed = {"rounds": [3, 1], "participation": [1.0, 1.0]}
    _, clean = Simulator(cfg(data=hard, federated=fed)).run()
    atk = cfg(data=hard, federated=fed, attacks=[{"name": "sign_flip_client", "targets": [f"client{i}" for i in range(1, 10)]}])
    _, ev = Simulator(atk).run()
    assert ev["accuracy"] < clean["accuracy"] - 0.05


# ---------- MDS ----------
def test_pearson_hides_sign_flip_but_cosine_does_not():
    v = np.random.default_rng(0).normal(size=1000)
    M = mds.mds_v1_matrix([v, -v])
    assert M["pearson"][0, 1] < 1e-9 and M["cosine"][0, 1] > 0.999


def test_mds_observer_and_three_analyses():
    c = cfg(topology={"shape": [6, 2]}, analysis={"mds": {"enabled": True},
                                                  "regions": {"r1": ["edge1_1", "edge1_2", "edge1_3"],
                                                              "r2": ["edge1_4", "edge1_5", "edge1_6"]}},
            output={"dir": "/tmp/hierflsec_test_runs", "save_matrices": True})
    out, _ = Simulator(c).run()
    a = mds_analysis(out)
    assert len(a["temporal"]) == 3
    assert set(a["spatial"]["kind"]) == {"intra", "inter"} and len(a["spatial"]) == 15
    assert len(a["clustering"]) == 6 and -1 <= a["silhouette"] <= 1


# ---------- evaluation tools ----------
def test_auc_and_ci():
    assert auc([0.9, 0.8, 0.1, 0.2], [1, 1, 0, 0]) == 1.0
    m, h = ci95([1.0, 2.0, 3.0])
    assert m == 2.0 and abs(h - 2.4841) < 1e-3


def test_sweep_runs(tmp_path):
    per, summ = run_sweep(cfg(federated={"rounds": [2, 1]}), [0, 1],
                          {"data.alpha": [1.0, 0.5]}, str(tmp_path))
    assert len(per) == 4 and len(summ) == 2 and "final_mr" in summ.columns


def test_client_dirichlet_equal_sizes_and_label_skew():
    from hierflsec.data import client_dirichlet
    labels = np.repeat(np.arange(10), 600)
    rng = np.random.default_rng(0)
    parts = client_dirichlet(labels, [f"c{i}" for i in range(100)], 0.01, rng)
    sizes = [len(v) for v in parts.values()]
    assert min(sizes) == max(sizes) == 60
    n_classes = [len(np.unique(labels[v])) for v in parts.values()]
    assert np.median(n_classes) <= 2                    # alpha 0.01: one or two classes per client
    allidx = np.concatenate(list(parts.values()))
    assert len(allidx) == len(np.unique(allidx)) == 6000


def test_init_from_extra_partition():
    sim = Simulator(cfg(federated={"rounds": [1, 1], "init_training": {"source": "extra_partition"}}))
    n = len(sim.init_idx)
    assert n == 1200 // 13                       # 12 clients + 1 cloud part, equal sizes
    assert sum(len(v[1]) for v in sim.client_data.values()) == 12 * n
    sim.run()


def test_iid_partition_and_single_client_cml():
    sim = Simulator(cfg(topology={"cloud0": ["client1"]}, federated={"rounds": [2]},
                        data={"dataset": "synthetic", "partition": "iid", "synthetic": {"n_train": 600, "n_test": 200}}))
    assert len(sim.client_data["client1"][1]) == 600
    _, ev = sim.run()
    assert ev["accuracy"] > 0.8


def test_fedartml_split():
    pytest.importorskip("fedartml")
    from hierflsec.data import fedartml_split
    labels = np.repeat(np.arange(10), 300)
    names = [f"c{i}" for i in range(11)]
    wide = fedartml_split(labels, names, method="dirichlet", alpha=1000, random_state=0)
    allidx = np.concatenate(list(wide.values()))
    assert len(allidx) == len(np.unique(allidx)) == 3000
    assert np.median([len(np.unique(labels[v])) for v in wide.values()]) == 10
    skew = fedartml_split(labels, names, method="dirichlet", alpha=0.01, random_state=0)
    assert np.median([len(np.unique(labels[v])) for v in skew.values() if len(v)]) <= 3
