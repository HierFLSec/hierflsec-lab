# User guide: run any architecture, with or without an attack, with or without a defence

## 1. Install, from zero

Do steps 1.1–1.6 once on each computer. A laptop is fine; a GPU is optional (section 4.2).

### 1.1 Access
The repository is public (MIT licence): no invitation, account or token is needed to download and use it. Its page: https://github.com/HierFLSec/hierflsec-lab

### 1.2 Install Python 3.14
- **Windows:** install **Python install manager** from the Microsoft Store (or from python.org/downloads). Then **close and reopen** the terminal (PowerShell) and type `python --version`. Accept if it offers to install a runtime or to add a folder to PATH.
- **Mac:** download the macOS installer of the latest Python 3.14 from python.org/downloads and run it. Check with `python3 --version`.

You should see `Python 3.14.x` (any 3.14 except 3.14.1; 3.13 also works).

### 1.3 Install Git
- **Windows:** in PowerShell, `winget install --id Git.Git -e`, or download it from git-scm.com and click Next with the default options.
- **Mac:** type `git --version`; if Git is missing, macOS offers to install it.

Close and reopen the terminal, then check with `git --version`.

### 1.4 Download the simulator
Put it in your **home folder** (no administrator rights needed, outside OneDrive):

```bash
cd ~                       # Windows PowerShell: cd $HOME
git clone https://github.com/HierFLSec/hierflsec-lab.git
cd hierflsec-lab
```

No Git? Use **Code → Download ZIP** on the repository page, extract it into your home folder and rename the folder to `hierflsec-lab`. (With Git, or GitHub Desktop, later updates are one `git pull` or one click; with a ZIP you download again.)

### 1.5 Create the environment and install
A virtual environment keeps the simulator's packages separate from the rest of your computer. Installation takes a few minutes (it downloads PyTorch).

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[full]"
```

**Mac:**
```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[full]"
```

### 1.6 First run (about a minute)
**Windows:**
```powershell
.venv\Scripts\python -m hierflsec run configs/examples/quickstart.toml
explorer results          # open the newest folder, e.g. 2026-12-16_1314_quickstart
```
**Mac:**
```bash
.venv/bin/python -m hierflsec run configs/examples/quickstart.toml
open results              # open the newest folder, e.g. 2026-12-16_1314_quickstart
```
Open `report.md` and the figures.

**In the rest of this guide** `python -m hierflsec ...` means `.venv\Scripts\python -m hierflsec ...` on Windows and `.venv/bin/python -m hierflsec ...` on Mac, run from the `hierflsec-lab` folder. (Or activate the environment once per terminal: `.venv\Scripts\activate` / `source .venv/bin/activate`, then plain `python` works.)

### 1.7 Getting updates
**With Git:**
```bash
cd ~/hierflsec-lab         # Windows: cd $HOME\hierflsec-lab
git pull
```
**With a ZIP** (e.g. when Git or GitHub Desktop cannot be installed on a managed laptop): download the new ZIP, extract it, and **copy its contents over** your existing `hierflsec-lab` folder, choosing *Replace*. Keep your `.venv`, `exp/` and `results/`: they are not in the ZIP. Then run once, in case new packages were added:
```powershell
.venv\Scripts\python -m pip install -e ".[full]"
```

### 1.8 Setup problems
| What you see | What to do |
|---|---|
| `python --version` prints nothing, or `py` is not recognised (Windows) | Python is not installed yet: that `python` is only a Microsoft Store shortcut. Do step 1.2. |
| `git` is not recognised | Do step 1.3, then close and reopen the terminal. |
| "Access denied" or an administrator prompt | You are writing to `C:\`; use your home folder (step 1.4). |
| "running scripts is disabled" when activating | Use the full path `.venv\Scripts\python ...` instead of activating. |
| `destination path already exists` on `git clone` | A `hierflsec-lab` folder is already there; delete or rename it. |

**On Colab instead:** open the notebook directly from https://colab.research.google.com/github/HierFLSec/hierflsec-lab/blob/main/notebooks/HierFLSec_Colab.ipynb and run its cells from the top. Colab sessions disconnect after a while, so it suits short trials more than full experiments; save `results/` to Google Drive if you want to keep them.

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

For each experiment, write a small file in the **`exp/`** folder (there is an example, `exp/3L_tlf10_fedavg_mnist.toml`). It starts with `extends` to inherit an architecture, then states only what you change. Paths like `configs/hfl/3L.toml` are found from the simulator's main folder, so write them as in the examples below.

Run every command **from the main folder** (`hierflsec-lab`).

**Naming.** The **file name is the experiment's name**. Name the file by *what* it is, in this order: architecture, attack and its percentage, defence, data. For example `exp/3L_tlf10_median_mnist.toml` (3 levels, TLF on 10% of clients, median, MNIST) or `exp/CML_clean_mnist.toml`. The simulator adds *when*: results go to `results/<date>_<time>_<file name>/`, e.g. `results/2026-12-16_1314_3L_tlf10_median_mnist/`. So the settings file and its results carry the same name, folders sort by date, and running the same file again makes a new dated folder instead of overwriting. (`[experiment] timestamp = false` gives plain `results/<file name>/`.)

Always check the file before running. `check` validates every name and shows who the attackers are, without training:

```bash
python -m hierflsec check exp/3L_clean_mnist.toml
python -m hierflsec run   exp/3L_clean_mnist.toml
```

### (a) No attack, no defence

```toml
# file: exp/3L_clean_mnist.toml
extends = "configs/hfl/3L.toml"      # or 2L.toml or 4L.toml
```

### (b) With an attack, no defence

```toml
# file: exp/3L_tlf10_fedavg_mnist.toml
extends = "configs/hfl/3L.toml"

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
# file: exp/3L_clean_krum_mnist.toml
extends = "configs/hfl/3L.toml"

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
# file: exp/3L_tlf10_mds_mnist.toml
extends = "configs/hfl/3L.toml"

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
# file: exp/4L_ssf2_trimmedmean_mnist.toml
extends = "configs/hfl/4L.toml"

[[attacks]]
name = "sign_flip_server"
on = "edges"                   # on edge servers
count = 2

[defence]
level1 = { name = "trimmed_mean", beta = 0.2 }   # in 4L: the regional server aggregates the edges
```

### (f) CML with an attack, to compare with FL and HFL

```toml
# file: exp/CML_tlf10_mnist.toml
extends = "configs/hfl/CML.toml"

[[attacks]]
name = "tlf_backdoor"
on = "clients"
fraction = 0.10
```

Run the same `[[attacks]]` block with `2L.toml`, `3L.toml` and `4L.toml` to compare the four settings.

### (g) A different shape

```toml
# file: exp/3L10x10_clean_mnist.toml
extends = "configs/hfl/3L.toml"

[topology]
shape = [10, 10]               # cloud → 10 edges → 10 clients per edge
```

`shape = [50]` is flat FL with 50 clients; `shape = [4, 5, 5]` gives four levels.

### (h) Five, six or more levels

```toml
# file: exp/6L_clean_mnist.toml
extends = "configs/hfl/3L.toml"

[topology]
shape = [2, 3, 3, 3, 4]        # 6 levels: cloud -> 2 -> 3 -> 3 -> 3 -> 4 clients each

[federated]
rounds = [10, 1, 1, 1, 2]      # one value per server level (number of levels - 1)
participation = [1.0, 1.0, 1.0, 1.0, 0.5]
```

### (i) Different depths in different regions

Write the tree by name. Here region A has 4 levels and edge B is 3 levels deep, in the same federation:

```toml
# file: exp/mixed_clean_mnist.toml
extends = "configs/hfl/3L.toml"

[federated]
rounds = [10, 2, 1]
participation = [1.0, 1.0, 1.0]

[topology]                     # replaces the 3L tree

[topology.cloud]
edgeB = ["c6", "c7", "c8"]     # 3 levels: cloud -> edgeB -> clients

[topology.cloud.regionA]       # 4 levels: cloud -> regionA -> edges -> clients
edgeA1 = ["c1", "c2", "c3"]
edgeA2 = ["c4", "c5"]
```

Settings in `[federated]` and `[defence]` are per **level number**: edgeB (level 1) uses the level-1 values, like regionA; edgeA1 and edgeA2 (level 2) use the level-2 values. `on = "edges"` means every server directly above clients, at any depth. A full example: `configs/examples/mixed_depth.toml`.

## 4. Changing any setting

In the file, add only the section you need, for example:

```toml
[data]
dataset = "fashion-mnist"      # or "mnist", "cifar10", "csv", "medmnist" (4.1)
alpha = 0.1                    # non-IID degree: smaller = clients differ more

[federated]
rounds = [10, 2]               # 10 global rounds, 2 rounds at each edge

[experiment]
seeds = [0, 1, 2]              # repeat 3 times for a mean and a confidence interval
```

Or from the command line, without editing the file:

```bash
python -m hierflsec run exp/3L_clean_mnist.toml --seeds 0 1 2 --set data.alpha=0.1
```

**For a quick try:** reduce the rounds, e.g. `--set federated.rounds=[3,1]`. A full MNIST run can take a quarter of an hour or more on a CPU.

### 4.1 Medical images: MedMNIST

[MedMNIST](https://medmnist.com) is a collection of standardised medical image datasets. HierFLSec reads them through the official `medmnist` package (installed with `".[full]"`).

```toml
# file: exp/3L_tlf10_fedavg_pathmnist64.toml   (ready in exp/)
extends = "configs/hfl/3L.toml"

[data]
name = "medmnist"
subset = "pathmnist"           # see `hierflsec list` for the others
size = 64                      # 28, 64, 128 or 224
```

- **Subsets:** single-label 2D subsets only, e.g. `pathmnist` (9 tissue classes, colour), `dermamnist` (7 skin lesions, colour), `bloodmnist` (8 blood cells, colour), `pneumoniamnist` (2 classes, grey), `octmnist`, `organamnist`, `tissuemnist`. Multi-label (`chestmnist`) and 3D subsets are refused with a clear message.
- **Channels and size:** grey (1 channel) and colour (3 channels) both work; the model adapts to the size and channels by itself.
- **Splits:** MedMNIST's official split is used. *train* is divided among the clients with the usual `partition` and `alpha`; *test* is used for evaluation; *val* is kept aside.
- **Download:** the first run downloads the data once into `data/medmnist/` (PathMNIST at 64x64 is about 1 GB). To share one copy, set `root = "path/to/folder"` under `[data]`.
- **Rare classes:** `report.md` has a table of **recall per class** at the last round, clean against attacked, with the class names.
- **Backdoors with a patch trigger:** use `size = 64` or more. At 28x28 the trigger covers a large share of a small image.
- **Time:** larger images need more computing; see the timing in 4.2.

### 4.2 GPU

```toml
[experiment]
device = "auto"                # default: cuda (NVIDIA), then mps (Apple), then cpu
```
or `hierflsec run exp/<file>.toml --device cpu` (`auto`, `cpu`, `cuda`, `mps`).

- The same file runs on a CPU-only laptop and on a GPU (e.g. Colab: *Runtime → Change runtime type → GPU*) without changes.
- `report.md` states the device used and the wall time per run.
- Only training and evaluation use the GPU; results have the same files and format on any device.
- **Reproducibility:** the same seed on the same device gives the same results. GPU arithmetic is not bit-for-bit identical to CPU arithmetic, so GPU and CPU results can differ slightly; report the device in your write-up.
- **Measured time** (3L, TLF on 10% of clients, FedAvg, PathMNIST 64x64, 20 global rounds, 1 seed): about **50 minutes per run on a 2-core cloud CPU** (measured 2,989 s for one run, with arrays of PathMNIST's exact sizes and shapes because the real files could not be downloaded on the measuring machine; training time depends on sizes, not pixel values). `run` trains a clean and an attacked version, so one seed takes about **1 h 40 min** on such a CPU. A laptop with more cores may be faster (not measured). No GPU was available for this measurement. For quick tries on a CPU use `size = 28` or fewer rounds; for full experiments at 64x64 or more, a GPU (e.g. Colab) is recommended.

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
| Datasets | `mnist`, `fashion-mnist`, `cifar10`, `medmnist` (+ `subset`, `size`), `csv`, `synthetic` |

## 6. Where are the results?

In `results/<date>_<time>_<name>/`:

| File | Contents |
|---|---|
| `report.md` | summary of the experiment, final results (clean vs attacked), effect of the attack |
| `mr_by_round.png`, `accuracy_by_round.png`, `loss_by_round.png` | per round, clean vs attacked (mean ± SD over seeds): shows improvement or degradation over training |
| `attack_effect_by_round.png` | attacked minus clean, per round, for MR and ASR: above 0 = the attack is hurting at that round |
| `asr_by_round.png` | attack success rate (ASR) per round, when the attack defines one |
| `detection.png` | attacker detection (TPR/FPR) per level, when a defence is used |
| `summary.csv` | final numbers with 95% confidence intervals |
| `paired.csv` | attacked vs clean, paired by seed: difference, 95% CI, effect size dz, p-value |
| `curves.csv` | every round of every run, for your own plots |
| `runs/` | the raw logs of every run |

### 6.1 Is the difference real? Paired tests

Every comparison is **paired by seed**: seed 0 of A is compared with seed 0 of B, because the
same seed gives both the same data split, starting weights and client sampling. The report shows,
for MR, accuracy and ASR: the mean difference with its 95% CI, the effect size `dz`, an exact
two-sided sign-flip permutation p-value, and the Holm-adjusted p-value across these metrics.

**How many seeds?** With n seeds the smallest possible p is 2 / 2^n: 3 seeds → 0.25 (never
significant), 5 → 0.0625, **6 → 0.031**. For a claim of a significant difference use at least
6 seeds, e.g. `seeds = [0, 1, 2, 3, 4, 5]`. With fewer, report the CI and say it is descriptive.

**Comparing two experiments** (e.g. the same attack with FedAvg and with Krum): run both with
the same seeds, then

```
hierflsec compare results/<FedAvg folder> results/<Krum folder>
```

Differences are B − A. It writes `compare.md` and `compare.csv` into B's folder (or `--out`).
Use `--variant clean` to compare the clean runs, and `--metrics final_mr final_f1_macro` for
other columns of `per_run.csv`. Make sure A and B differ only in what you are testing.

## 7. Your own attack or defence

Each attack or defence is a separate Python file of yours; the simulator's code stays untouched.

**1. Generate a template** (every hook is explained inside):

```bash
python -m hierflsec new attack my_attack       # or: new defence my_defence
```

**2. Write the logic in the right hook:**

| Kind of attack | Hook |
|---|---|
| data poisoning (backdoor, label flipping) | `client_data(ctx, x, y)` → returns `x, y` |
| changing what a client sends (sign flip, scaling) | `client_update(ctx, delta)` → returns `delta` |
| a malicious server sending up | `server_upload(ctx, delta)` |
| a malicious server sending down | `server_broadcast(ctx, w)` |
| the attack's success metric | `evaluate(predict, x, y)` → returns `{"name": value}` |

A defence writes `aggregate(ctx, deltas, n_samples, names)` and returns the combined update and `{"flagged": [...], "scores": {...}}`; detection rates per level then come automatically.

Use `ctx.rng` for any randomness (runs stay reproducible) and `self.params` for the settings given in the config.

**3. Link it in the experiment file:**

```toml
plugins = ["my_attack.py"]          # next to the experiment file in exp/, or in the main folder

[[attacks]]
name = "my_attack"
on = "clients"
fraction = 0.1
params = { target = 7 }
```

**4. Run** with `python -m hierflsec run exp/3L_clean_mnist.toml`. Your attack's metric (from `evaluate`) appears in the report, for clean and attacked, with a figure per round.

**A complete example to start from:** `examples/plugins/my_backdoor.py` (a backdoor with its own trigger; works on images and tabular data) and its config `configs/examples/plugin_backdoor.toml`. To use a tool such as ART, import it inside your file, e.g. `from art.attacks.poisoning.perturbations import add_pattern_bd`.

## 8. Your own results

**More built-in metrics,** computed after every round and plotted per round:

```toml
[analysis]
metrics = ["f1_macro", "precision_macro", "balanced_accuracy"]
```

**Your own metric:**

```bash
python -m hierflsec new metric my_metric     # writes my_metric.py with an example
```

Edit the function (it receives the global model's predictions on the test set and returns `{column: value}`), then add to the config:

```toml
plugins = ["my_metric.py"]

[analysis]
metrics = ["my_metric"]
```

Its columns go to `curves.csv`, and each gets its own `<column>_by_round.png`.

**Plot any logged column per round**, e.g. the recall of one class:

```toml
[experiment]
plots = ["recall_3"]
```

**Your own analysis:** `curves.csv` (every round of every run), `per_run.csv` and the raw logs in `runs/` (per node: `nodes.csv`; per aggregation: `aggregations.csv`, `scores.csv`) can be read with pandas for any figure or table.

## 9. Common errors

- **Wrong attack or defence name:** the error lists the valid names.
- **More attackers than available:** the error gives the number available.
- **The `extends` path** is relative to the experiment file itself. Write paths with `/` (`configs/hfl/3L.toml`), also on Windows: a `\` inside "double quotes" gives `Unescaped '\' in a string`. For a full Windows path use single quotes: `extends = 'C:\Users\me\hierflsec-lab\configs\hfl\3L.toml'`.
