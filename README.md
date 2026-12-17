# HierFLSec

*A security testbed for hierarchical federated learning (HFL).*

PyTorch, centralised ML, flat FL and HFL of any depth (5, 6 or more levels, or different depths in different regions), attacks and defences as plug-ins at any level of the hierarchy, any dataset (images or any tabular/IoT CSV), and one command from a config file to a report.

## Quick start (laptop or Colab)

[Open in Colab](https://colab.research.google.com/github/HierFLSec/hierflsec-lab/blob/main/notebooks/HierFLSec_Colab.ipynb) · full guides: `docs/GUIDE_EN.md` (English), `docs/GUIDE_AR.md` (العربية)

```bash
pip install -e ".[full]"                                    # or open notebooks/HierFLSec_Colab.ipynb
python -m hierflsec run configs/examples/quickstart.toml     # clean vs attacked, about a minute
```

The results folder `results/<date>_<time>_quickstart/` holds `report.md` (setting, final metrics clean vs attacked with 95% CI, the attack's effect), figures per round (MR, ASR, detection), `summary.csv`, `per_run.csv`, `curves.csv` and the raw logs of every run.

## 1. Anyone writes a config, runs it, gets results

```toml
extends = "../hfl/3L.toml"          # start from an existing setting; state only what changes
name = "tlf_10pct"

[experiment]
seeds = [0, 1, 2]
compare_clean = true                # also run without attacks, to measure the effect

[[attacks]]
name = "tlf_backdoor"
on = "clients"                      # "clients" | "edges" | "servers" | a level number
fraction = 0.10                     # or count = 10, or targets = ["client1", ...]
placement = "distributed"           # "distributed" | "clustered" | "random"
# within = ["region1", "region2"]   # only under these regions / servers
params = { p = 1.0 }

[defence]
level1 = { name = "trimmed_mean", beta = 0.2 }   # edges
level0 = { name = "mds_kmeans" }                 # cloud
```

| Command | What it does |
|---|---|
| `python -m hierflsec check CFG` | validates every name and prints who the attackers are, without training |
| `python -m hierflsec run CFG [--seeds 0 1 2] [--set key=value]` | runs, writes the report |
| `python -m hierflsec list` | every attack, defence, dataset and partition |
| `python -m hierflsec new attack NAME` / `new defence NAME` | a commented plug-in template |

Overrides need no file edit: `--set data.alpha=0.1 --set attacks.0.fraction=0.3`.

## 2. Anyone writes an attack or a defence and tests it

```bash
python -m hierflsec new attack my_attack      # writes my_attack.py with every hook explained
```

Add `plugins = ["my_attack.py"]` to the config and use `name = "my_attack"`. An attack overrides only the hooks it needs (`client_data`, `client_update`, `server_upload`, `server_broadcast`, and `evaluate` for its own metric such as ASR). A defence implements `aggregate` and returns the combined update with `flagged` children and suspicion `scores`, so TPR, FPR and AUC per level are computed for it automatically.

## Built in

| Kind | Names |
|---|---|
| Attacks (Alqattan et al. 2024, 2025) | `label_flip_untargeted` (ULF), `tlf_backdoor` (TLF), `sign_flip_client` (CSF), `sign_flip_server` (SSF) |
| Attacks, other | `backdoor` (all-to-one), `scaling`, `gaussian_client`, `gaussian_server`, `broadcast_tamper` |
| Defences | `fedavg`, `mds_kmeans` (MDS of Alqattan et al. 2025 + PCA + k-means filter); MDS analysis via `[analysis.mds]` |
| Robust aggregation | `median`, `trimmed_mean`, `krum`, `multi_krum`, `bulyan`, `norm_clip`, `geomed` (RFA), `foolsgold` |
| Data | `mnist`, `fashion-mnist`, `cifar10`, `medmnist` (MedMNIST single-label 2D subsets, sizes 28–224: `[data] name = "medmnist", subset, size`), `synthetic`, `csv` (any tabular / IoT file: `[data.csv] path, label`) |
| Device | `[experiment] device = "auto"` (cuda, then mps, then cpu) or `--device`; the same file runs on a laptop CPU or a GPU |
| Metrics (`[analysis] metrics`) | `f1_macro`, `precision_macro`, `balanced_accuracy`, or your own (`python -m hierflsec new metric NAME`); accuracy, MR, loss, per-class recall and attack metrics are always logged |
| Partitions | `iid`, `client_dirichlet`, `class_dirichlet`, `hierarchical` (one alpha per level), `fedartml` |

**Planned:** inference-time attacks (AP, FGM, PGD, JSMA, ST, SA via ART), adversarial training, Neural Cleanse, clients in the overlap of two edges, real-device backends (Flower / FEDn).

## Ready-made settings

| File | Setting |
|---|---|
| `configs/hfl/2L.toml`, `3L.toml`, `4L.toml` | flat FL, 3-level and 4-level HFL with 100 clients (MNIST); `3L` defines 4 regions of 5 edges |
| `configs/hfl/CML.toml` | centralised ML: the same 100 clients send their data to the cloud, which trains one model (`federated.mode = "centralized"`) |
| `configs/examples/quickstart.toml` | synthetic data, runs in about a minute |
| `configs/examples/tlf_10pct.toml` | 3L with 10% TLF clients, distributed |
| `configs/examples/regional_mds.toml` | regional attack with the MDS filter at the cloud |
| `configs/examples/iot_csv.toml` | any tabular / IoT CSV file |
| `configs/examples/plugin_backdoor.toml` | a user-written attack (`examples/plugins/my_backdoor.py`) |

**User guide / دليل الاستخدام:** `docs/GUIDE_EN.md` (English), `docs/GUIDE_AR.md` (العربية)

## Config sections

| Section | What it sets |
|---|---|
| `[data]` | `dataset`, `partition`, `alpha` (one value, or one per level for `hierarchical`), `[data.csv]` for tabular files |
| `[topology]` | `shape = [10, 5]` (cloud → 10 edges → 5 clients each; `[50]` is flat FL) or an explicit tree of names |
| `[federated]` | `rounds = [T_global, tau_edge, ...]`, `participation` per level, `sampling`, `init_training` |
| `[local]` | `optimizer`, `lr`, `epochs`, `batch_size` |
| `[[attacks]]` | `name`, who (`on`, `count` / `fraction` / `targets`, `placement`, `within`), `params`; several attacks can be combined |
| `[defence]` | `level0` = cloud, `level1` = next level down, ... |
| `[analysis]` | `mds` (MDS between edge servers every round), `regions` (groups of edges for spatial analysis and `within`) |
| `[system]` | `bandwidth_mbps` per link level and `compute_factor` per client, for the latency model |
| `[experiment]` | `seeds`, `compare_clean`, `out` |

**Detection AUC** is threshold-free: it uses each defence's suspicion scores against the ground truth, per aggregation, then averaged. AUC = 0.5 is chance.

## Hook points

| Hook | Runs on | Typical use |
|---|---|---|
| `client_data(ctx, x, y)` | target clients, once | label flipping, backdoor data |
| `client_update(ctx, delta)` | target clients, every round | sign flip, scaling, noise |
| `server_upload(ctx, delta)` | target edge/regional servers | malicious edge, upward |
| `server_broadcast(ctx, w)` | target servers | malicious edge, downward to its clients (no flat-FL equivalent) |
| `evaluate(predict, x, y)` | each attack, after every global round | attack-specific metrics such as ASR |
| `aggregate(ctx, deltas, n, names)` | the defence at a server level | robust aggregation rules. It may return `info["scores"]`, a suspicion score per child where higher means more suspicious, which is used for AUC |

`delta` is the child's model minus the model it received, as a flat tensor. Plug-ins never touch engine internals, so the same plug-in can later be wrapped for Flower or FEDn.

## Citation and licence

HierFLSec is released under the MIT licence (`LICENSE`). If you use it, please cite the simulator (`CITATION.cff`; DOI to be added on release) and, for the attacks and the MDS metric:

- D. S. Alqattan et al., "Security Assessment of Hierarchical Federated Deep Learning", ICANN 2024, doi:10.1007/978-3-031-72347-6_14.
- D. S. Alqattan et al., "Analysis of deep learning under adversarial attacks in hierarchical federated learning", High-Confidence Computing 5(4) 100321, 2025, doi:10.1016/j.hcc.2025.100321.

AI assistance in writing the code is recorded in `AI_USE.md`.
