# User guide: run any architecture, with or without an attack, with or without a defence

## 1. Install

**On Colab:** open `notebooks/HierFLSec_Colab.ipynb` and run the install cell. While the repository is private, it asks for a GitHub token.

**On your computer:**

```bash
git clone https://github.com/HierFLSec/hierflsec-lab.git
cd hierflsec-lab
pip install -e ".[full]"
```

Check that everything works (about a minute, no data download):

```bash
python -m hierflsec run configs/examples/quickstart.toml
```

## 2. Ready-made architectures

| File | Architecture |
|---|---|
| `configs/hfl/2L.toml` | flat FL: cloud → 100 clients |
| `configs/hfl/3L.toml` | 3-level HFL: cloud → 20 edge servers → 5 clients each |
| `configs/hfl/4L.toml` | 4-level HFL: cloud → regional servers → edge servers → clients |
| `configs/hfl/CML.toml` | centralised ML (CML): the same 100 clients as 2L send their data to the cloud, which trains one model on all of it |

All use MNIST; the data downloads automatically the first time.

So one study can compare **CML → FL (2L) → HFL (3L, 4L)** with the same clients, data split and attackers.

**CML and attacks:** the clients send data, not models, so only data attacks apply (`label_flip_untargeted`, `tlf_backdoor`, `backdoor`): the chosen clients' data is poisoned before it reaches the cloud. Model attacks give an error. There are no defences in CML.

**Level numbers** (needed to place a defence):

| Architecture | level0 | level1 | level2 |
|---|---|---|---|
| 2L | cloud | — | — |
| 3L | cloud | edge servers | — |
| 4L | cloud | regional servers | edge servers |

## 3. How: one small experiment file

For each experiment, write a small file in the repository's main folder. It starts with `extends` to inherit an architecture, then states only what you change.

Always check the file before running. `check` validates every name and shows who the attackers are, without training:

```bash
python -m hierflsec check my_exp.toml
python -m hierflsec run   my_exp.toml
```

### (a) No attack, no defence

```toml
extends = "configs/hfl/3L.toml"      # or 2L.toml or 4L.toml
name = "3L_clean"
```

### (b) With an attack, no defence

```toml
extends = "configs/hfl/3L.toml"
name = "3L_tlf_10pct"

[[attacks]]
name = "tlf_backdoor"          # attack name (list in section 5)
on = "clients"                 # on clients; or "edges" to attack servers
fraction = 0.10                # 10% of them; or count = 5 for an exact number
placement = "distributed"      # spread over the edges; or "clustered", or "random"
params = { p = 1.0 }           # attack settings
```

The simulator runs two versions automatically, clean and attacked, and compares them in the report.

### (c) No attack, with a defence

```toml
extends = "configs/hfl/3L.toml"
name = "3L_krum"

[defence]
level0 = { name = "krum", f = 2 }       # at the cloud: aggregates the 20 edge models
```

**Important:** in `3L.toml` each edge picks only one client per round (`participation = [1.0, 0.1]`). A defence needs several models to compare, so a defence at the edges (`level1`) only makes sense if you raise participation, for example:

```toml
[federated]
participation = [1.0, 1.0]     # all clients of an edge take part

[defence]
level1 = { name = "krum", f = 1 }
```

### (d) With an attack and a defence

```toml
extends = "configs/hfl/3L.toml"
name = "3L_tlf_vs_mds"

[[attacks]]
name = "tlf_backdoor"
on = "clients"
fraction = 0.10
placement = "distributed"

[defence]
level0 = { name = "mds_kmeans" }        # or median, trimmed_mean, ...
```

### (e) Attacking servers in 4L

```toml
extends = "configs/hfl/4L.toml"
name = "4L_ssf"

[[attacks]]
name = "sign_flip_server"
on = "edges"                   # on edge servers
count = 2

[defence]
level1 = { name = "trimmed_mean", beta = 0.2 }   # in 4L: the regional server aggregates the edges
```

### (f) CML with an attack, to compare with FL and HFL

```toml
extends = "configs/hfl/CML.toml"
name = "CML_tlf_10pct"

[[attacks]]
name = "tlf_backdoor"
on = "clients"
fraction = 0.10
```

Run the same `[[attacks]]` block with `2L.toml`, `3L.toml` and `4L.toml` to compare the four settings.

### (g) A different shape

```toml
extends = "configs/hfl/3L.toml"
name = "3L_10x10"

[topology]
shape = [10, 10]               # cloud → 10 edges → 10 clients per edge
```

`shape = [50]` is flat FL with 50 clients; `shape = [4, 5, 5]` gives four levels.

## 4. Changing any setting

In the file, add only the section you need, for example:

```toml
[data]
dataset = "fashion-mnist"      # or "mnist", "cifar10", "csv"
alpha = 0.1                    # non-IID degree: smaller = clients differ more

[federated]
rounds = [10, 2]               # 10 global rounds, 2 rounds at each edge

[experiment]
seeds = [0, 1, 2]              # repeat 3 times for a mean and a confidence interval
```

Or from the command line, without editing the file:

```bash
python -m hierflsec run my_exp.toml --seeds 0 1 2 --set data.alpha=0.1
```

**For a quick try:** reduce the rounds, e.g. `--set federated.rounds=[3,1]`. A full MNIST run can take a quarter of an hour or more on a CPU.

## 5. Available names

For the full list with a description of each:

```bash
python -m hierflsec list
```

| Kind | Names |
|---|---|
| Data attacks | `label_flip_untargeted` (ULF), `tlf_backdoor` (TLF), `backdoor` |
| Client model attacks | `sign_flip_client` (CSF), `scaling`, `gaussian_client` |
| Server attacks | `sign_flip_server` (SSF), `gaussian_server`, `broadcast_tamper` |
| Defences | `fedavg` (no defence), `mds_kmeans`, `median`, `trimmed_mean`, `krum`, `multi_krum`, `bulyan`, `norm_clip`, `geomed`, `foolsgold` |

## 6. Where are the results?

In `results/<name>/`:

| File | Contents |
|---|---|
| `report.md` | summary of the experiment, final results (clean vs attacked), effect of the attack |
| `mr_by_round.png` | misclassification rate (MR) per round |
| `asr_by_round.png` | attack success rate (ASR) per round, when the attack defines one |
| `detection.png` | attacker detection (TPR/FPR) per level, when a defence is used |
| `summary.csv` | final numbers with 95% confidence intervals |
| `curves.csv` | every round of every run, for your own plots |
| `runs/` | the raw logs of every run |

## 7. Common errors

- **Wrong attack or defence name:** the error lists the valid names.
- **More attackers than available:** the error gives the number available.
- **The `extends` path** is relative to the experiment file itself.
