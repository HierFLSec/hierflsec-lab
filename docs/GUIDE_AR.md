# دليل الاستخدام: تشغيل أي معمارية، مع هجوم أو بدونه، ومع دفاع أو بدونه

## ١. التثبيت من الصفر

نفّذوا الخطوات من ١.١ إلى ١.٦ مرة واحدة على كل جهاز. أي لابتوب يكفي، والـ GPU اختياري (القسم ٤.٢).

### ١.١ الوصول
المستودع عام (برخصة MIT): لا تحتاجون دعوة ولا حسابًا ولا token لتحميله واستخدامه. صفحته: https://github.com/HierFLSec/hierflsec-lab

### ١.٢ تثبيت Python 3.14
- **Windows:** ثبّتوا **Python install manager** من Microsoft Store (أو من python.org/downloads). ثم **أغلقوا الـ terminal (PowerShell) وافتحوه من جديد**، واكتبوا `python --version`. وافقوا إن عرض تثبيت إصدار أو إضافة مجلد إلى PATH.
- **Mac:** حمّلوا من python.org/downloads ملف تثبيت macOS لأحدث Python 3.14 وشغّلوه. وتأكدوا بأمر `python3 --version`.

يجب أن يظهر `Python 3.14.x` (أي إصدار من 3.14 ما عدا 3.14.1، و3.13 يعمل أيضًا).

### ١.٣ تثبيت Git
- **Windows:** في PowerShell اكتبوا `winget install --id Git.Git -e`، أو حمّلوه من git-scm.com واضغطوا Next بالإعدادات الافتراضية.
- **Mac:** اكتبوا `git --version`، وإن لم يكن مثبّتًا يعرض macOS تثبيته.

أغلقوا الـ terminal وافتحوه من جديد، ثم تأكدوا بأمر `git --version`.

### ١.٤ تحميل المحاكي
ضعوه في **مجلدكم الشخصي** (لا يحتاج صلاحية مدير، وخارج OneDrive):

```bash
cd ~                       # في Windows PowerShell: cd $HOME
git clone https://github.com/HierFLSec/hierflsec-lab.git
cd hierflsec-lab
```

لا يوجد Git؟ استخدموا **Code ← Download ZIP** في صفحة المستودع، وفكّوا الضغط في المجلد الشخصي، وغيّروا اسم المجلد إلى `hierflsec-lab`. (مع Git أو GitHub Desktop يكون التحديث لاحقًا أمر `git pull` أو ضغطة زر، ومع ZIP تحمّلون من جديد.)

### ١.٥ إنشاء البيئة والتثبيت
البيئة الافتراضية (virtual environment) تفصل مكتبات المحاكي عن باقي الجهاز. التثبيت يأخذ بضع دقائق لأنه يحمّل PyTorch.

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

### ١.٦ أول تشغيل (دقيقة تقريبًا)
**Windows:**
```powershell
.venv\Scripts\python -m hierflsec run configs/examples/quickstart.toml
explorer results          # افتحوا أحدث مجلد، مثل 2026-12-16_1314_quickstart
```
**Mac:**
```bash
.venv/bin/python -m hierflsec run configs/examples/quickstart.toml
open results              # افتحوا أحدث مجلد، مثل 2026-12-16_1314_quickstart
```
افتحوا `report.md` والصور.

**في باقي الدليل** `python -m hierflsec ...` تعني `.venv\Scripts\python -m hierflsec ...` في Windows، و`.venv/bin/python -m hierflsec ...` في Mac، من داخل مجلد `hierflsec-lab`. (أو فعّلوا البيئة مرة في كل terminal: `.venv\Scripts\activate` أو `source .venv/bin/activate`، فيعمل `python` مباشرة.)

### ١.٧ تحميل التحديثات
**مع Git:**
```bash
cd ~/hierflsec-lab         # في Windows: cd $HOME\hierflsec-lab
git pull
```
**مع ZIP** (مثلًا عندما يمنع جهاز الجامعة تثبيت Git أو GitHub Desktop): حمّلوا الـ ZIP الجديد وفكّوا ضغطه، ثم **انسخوا محتوياته فوق** مجلد `hierflsec-lab` الموجود، واختاروا *Replace*. تبقى `.venv` و`exp/` و`results/` كما هي، لأنها ليست في الـ ZIP. ثم شغّلوا مرة واحدة، تحسّبًا لإضافة مكتبات جديدة:
```powershell
.venv\Scripts\python -m pip install -e ".[full]"
```

### ١.٨ مشاكل التثبيت
| ما يظهر | الحل |
|---|---|
| `python --version` لا يطبع شيئًا، أو `py` غير معروف (Windows) | Python غير مثبّت بعد، وهذا `python` مجرد اختصار لـ Microsoft Store. نفّذوا الخطوة ١.٢. |
| `git` غير معروف | نفّذوا الخطوة ١.٣، ثم أغلقوا الـ terminal وافتحوه من جديد. |
| "Access denied" أو طلب صلاحية مدير | تكتبون في `C:\`؛ استخدموا المجلد الشخصي (الخطوة ١.٤). |
| "running scripts is disabled" عند التفعيل | استخدموا المسار الكامل `.venv\Scripts\python ...` بدل التفعيل. |
| `destination path already exists` عند `git clone` | يوجد مجلد `hierflsec-lab` مسبقًا؛ احذفوه أو غيّروا اسمه. |

**أو على Colab:** افتحوا الـ notebook مباشرة من https://colab.research.google.com/github/HierFLSec/hierflsec-lab/blob/main/notebooks/HierFLSec_Colab.ipynb وشغّلوا خلاياه من الأعلى. جلسات Colab تنفصل بعد فترة، فهو مناسب للتجارب القصيرة أكثر من التجارب الكاملة؛ واحفظوا `results/` في Google Drive إن أردتم الاحتفاظ بها.

## ٢. المعماريات الجاهزة

| الملف | المعمارية |
|---|---|
| `configs/hfl/2L.toml` | تعلم فيدرالي مسطّح: الخادم السحابي ← 100 عميل |
| `configs/hfl/3L.toml` | هرمي بثلاثة مستويات: السحابة ← 20 edge server ← 5 عملاء لكل edge |
| `configs/hfl/4L.toml` | هرمي بأربعة مستويات: السحابة ← خوادم إقليمية ← edge servers ← عملاء |
| `configs/hfl/CML.toml` | تعلم آلي مركزي (CML): نفس عملاء 2L المئة يرسلون بياناتهم للسحابة، فتدرّب نموذجًا واحدًا عليها كلها |

كلها على MNIST، وتُحمَّل البيانات تلقائيًا أول مرة.

فيمكن في دراسة واحدة المقارنة بين **CML ← FL (2L) ← HFL (3L و4L)** بنفس العملاء ونفس تقسيم البيانات ونفس المهاجمين.

**CML والهجمات:** العملاء يرسلون بيانات وليس نماذج، فتنطبق هجمات البيانات فقط (`label_flip_untargeted` و`tlf_backdoor` و`backdoor`): تُسمَّم بيانات العملاء المختارين قبل وصولها للسحابة. وهجمات النماذج تعطي خطأ. ولا توجد دفاعات في CML.

**أرقام المستويات** (نحتاجها لوضع الدفاع):

| المعمارية | level0 | level1 | level2 |
|---|---|---|---|
| 2L | السحابة | — | — |
| 3L | السحابة | edge servers | — |
| 4L | السحابة | الخوادم الإقليمية | edge servers |

## ٣. الطريقة: ملف تجربة صغير

لكل تجربة، اكتبوا ملفًا صغيرًا في مجلد **`exp/`** (فيه مثال جاهز: `exp/3L_tlf10_fedavg_mnist.toml`). يبدأ الملف بسطر `extends` ليرث المعمارية، ثم أضيفوا فقط ما تريدون تغييره. المسارات مثل `configs/hfl/3L.toml` تُقرأ من المجلد الرئيسي للمحاكي، فاكتبوها كما في الأمثلة أدناه.

شغّلوا كل الأوامر **من المجلد الرئيسي** (`hierflsec-lab`).

**التسمية.** **اسم الملف هو اسم التجربة.** سمّوا الملف بما *فيه*، بهذا الترتيب: المعمارية، ثم الهجوم ونسبته، ثم الدفاع، ثم البيانات. مثل `exp/3L_tlf10_median_mnist.toml` (3 مستويات، TLF على 10% من العملاء، دفاع median، بيانات MNIST)، أو `exp/CML_clean_mnist.toml`. والمحاكي يضيف *متى* تلقائيًا: تُحفظ النتائج في `results/<التاريخ>_<الوقت>_<اسم الملف>/`، مثل `results/2026-12-16_1314_3L_tlf10_median_mnist/`. فملف الإعدادات ونتائجه يحملان نفس الاسم، والمجلدات تترتب حسب التاريخ، وإعادة تشغيل نفس الملف تُنشئ مجلدًا جديدًا بتاريخه بدل أن تمسح السابق. (`[experiment] timestamp = false` يعطي `results/<اسم الملف>/` فقط.)

قبل التشغيل، تأكدوا دائمًا من الملف بأمر `check`. يفحص الأسماء ويعرض من هم المهاجمون، بدون تدريب:

```bash
python -m hierflsec check exp/3L_clean_mnist.toml
python -m hierflsec run   exp/3L_clean_mnist.toml
```

### (أ) بدون هجوم وبدون دفاع

```toml
# file: exp/3L_clean_mnist.toml
extends = "configs/hfl/3L.toml"      # أو 2L.toml أو 4L.toml
```

### (ب) مع هجوم، بدون دفاع

```toml
# file: exp/3L_tlf10_fedavg_mnist.toml
extends = "configs/hfl/3L.toml"

[[attacks]]
name = "tlf_backdoor"          # اسم الهجوم (القائمة في القسم ٥)
on = "clients"                 # على العملاء. أو "edges" لهجوم الخوادم
fraction = 0.10                # 10% منهم. أو count = 5 لعدد محدد
placement = "distributed"      # موزّعون على الـ edges. أو "clustered" مجمّعون، أو "random"
params = { p = 1.0 }           # إعدادات الهجوم
```

يشغّل البرنامج تلقائيًا نسختين: نظيفة ومهاجَمة، ويقارن بينهما في التقرير.

### (ج) بدون هجوم، مع دفاع

```toml
# file: exp/3L_clean_krum_mnist.toml
extends = "configs/hfl/3L.toml"

[defence]
level0 = { name = "krum", f = 2 }       # عند السحابة: تجمع نماذج الـ 20 edge
```

**مهم:** في `3L.toml` يختار كل edge عميلًا واحدًا فقط في كل جولة (`participation = [1.0, 0.1]`). الدفاع يحتاج عدة نماذج ليقارن بينها، فدفاع عند الـ edges (`level1`) لا معنى له إلا إذا رفعتم نسبة المشاركة، مثلًا:

```toml
[federated]
participation = [1.0, 1.0]     # كل عملاء الـ edge يشاركون

[defence]
level1 = { name = "krum", f = 1 }
```

### (د) مع هجوم ومع دفاع

```toml
# file: exp/3L_tlf10_mds_mnist.toml
extends = "configs/hfl/3L.toml"

[[attacks]]
name = "tlf_backdoor"
on = "clients"
fraction = 0.10
placement = "distributed"

[defence]
level0 = { name = "mds_kmeans" }        # أو median أو trimmed_mean ...
```

### (هـ) هجوم على الخوادم في 4L

```toml
# file: exp/4L_ssf2_trimmedmean_mnist.toml
extends = "configs/hfl/4L.toml"

[[attacks]]
name = "sign_flip_server"
on = "edges"                   # على edge servers
count = 2

[defence]
level1 = { name = "trimmed_mean", beta = 0.2 }   # في 4L: الخادم الإقليمي يجمع نماذج الـ edges
```

### (و) CML مع هجوم، للمقارنة مع FL وHFL

```toml
# file: exp/CML_tlf10_mnist.toml
extends = "configs/hfl/CML.toml"

[[attacks]]
name = "tlf_backdoor"
on = "clients"
fraction = 0.10
```

شغّلوا نفس قسم `[[attacks]]` مع `2L.toml` و`3L.toml` و`4L.toml` للمقارنة بين الإعدادات الأربعة.

### (ز) معمارية بشكل مختلف

```toml
# file: exp/3L10x10_clean_mnist.toml
extends = "configs/hfl/3L.toml"

[topology]
shape = [10, 10]               # السحابة ← 10 edges ← 10 عملاء لكل edge
```

`shape = [50]` يعني تعلمًا مسطّحًا بـ 50 عميلًا، و`shape = [4, 5, 5]` يعني أربعة مستويات.

### (ح) خمسة أو ستة مستويات أو أكثر

```toml
# file: exp/6L_clean_mnist.toml
extends = "configs/hfl/3L.toml"

[topology]
shape = [2, 3, 3, 3, 4]        # 6 مستويات: السحابة ← 2 ← 3 ← 3 ← 3 ← 4 عملاء لكل خادم

[federated]
rounds = [10, 1, 1, 1, 2]      # قيمة لكل مستوى خوادم (عدد المستويات - 1)
participation = [1.0, 1.0, 1.0, 1.0, 0.5]
```

### (ط) أعماق مختلفة في مناطق مختلفة

اكتبوا الشجرة بالأسماء. هنا المنطقة A بأربعة مستويات، والـ edge B بثلاثة مستويات، في نفس النظام:

```toml
# file: exp/mixed_clean_mnist.toml
extends = "configs/hfl/3L.toml"

[federated]
rounds = [10, 2, 1]
participation = [1.0, 1.0, 1.0]

[topology]                     # يستبدل شجرة 3L

[topology.cloud]
edgeB = ["c6", "c7", "c8"]     # 3 مستويات: السحابة ← edgeB ← العملاء

[topology.cloud.regionA]       # 4 مستويات: السحابة ← regionA ← edges ← العملاء
edgeA1 = ["c1", "c2", "c3"]
edgeA2 = ["c4", "c5"]
```

إعدادات `[federated]` و`[defence]` تُحدَّد حسب **رقم المستوى**: edgeB في المستوى 1 يأخذ قيم المستوى 1 مثل regionA، وedgeA1 وedgeA2 في المستوى 2 يأخذان قيم المستوى 2. و`on = "edges"` تعني كل خادم فوق العملاء مباشرة، في أي عمق. مثال كامل في `configs/examples/mixed_depth.toml`.

## ٤. تغيير أي إعداد

داخل الملف، أضيفوا القسم المطلوب فقط، مثل:

```toml
[data]
dataset = "fashion-mnist"      # أو "mnist" أو "cifar10" أو "csv" أو "medmnist" (٤.١)
alpha = 0.1                    # درجة عدم التجانس: الأصغر أكثر اختلافًا بين العملاء

[federated]
rounds = [10, 2]               # 10 جولات عامة، وجولتان عند كل edge

[experiment]
seeds = [0, 1, 2]              # تكرار التجربة 3 مرات للحصول على متوسط وفترة ثقة
```

أو من سطر الأوامر بدون تعديل الملف:

```bash
python -m hierflsec run exp/3L_clean_mnist.toml --seeds 0 1 2 --set data.alpha=0.1
```

**لتجربة سريعة:** قللوا الجولات، مثلًا `--set federated.rounds=[3,1]`. التشغيل الكامل على MNIST قد يأخذ ربع ساعة أو أكثر على CPU.

### ٤.١ الصور الطبية: MedMNIST

[MedMNIST](https://medmnist.com) مجموعة من قواعد بيانات الصور الطبية الموحّدة. يقرؤها المحاكي عبر مكتبة `medmnist` الرسمية، وتُثبَّت مع `".[full]"`.

```toml
# file: exp/3L_tlf10_fedavg_pathmnist64.toml   (جاهز في exp/)
extends = "configs/hfl/3L.toml"

[data]
name = "medmnist"
subset = "pathmnist"           # الباقي في `hierflsec list`
size = 64                      # 28 أو 64 أو 128 أو 224
```

- **المجموعات:** المجموعات ثنائية الأبعاد ذات الـ label الواحد فقط، مثل `pathmnist` (9 أصناف أنسجة، ملوّنة)، و`dermamnist` (7 آفات جلدية، ملوّنة)، و`bloodmnist` (8 خلايا دم، ملوّنة)، و`pneumoniamnist` (صنفان، رمادية)، و`octmnist` و`organamnist` و`tissuemnist`. أما متعددة الـ labels (`chestmnist`) والثلاثية الأبعاد فتُرفض برسالة واضحة.
- **القنوات والحجم:** الصور الرمادية (قناة واحدة) والملوّنة (3 قنوات) تعمل كلها، والنموذج يتكيّف مع الحجم وعدد القنوات تلقائيًا.
- **التقسيم:** يُستخدم تقسيم MedMNIST الرسمي: *train* يُوزَّع على العملاء بـ `partition` و`alpha` المعتادين، و*test* للتقييم، و*val* محفوظ جانبًا.
- **التحميل:** أول تشغيل يحمّل البيانات مرة واحدة في `data/medmnist/` (PathMNIST بحجم 64×64 حوالي 1 GB). ولمشاركة نسخة واحدة، اكتبوا `root = "مسار/المجلد"` تحت `[data]`.
- **الأصناف النادرة:** في `report.md` جدول **recall لكل صنف** في آخر جولة، للحالة النظيفة والمهاجَمة، مع أسماء الأصناف.
- **الـ backdoor بنمط (patch):** استخدموا `size = 64` أو أكبر، لأن النمط في صورة 28×28 يغطي جزءًا كبيرًا من الصورة الصغيرة.
- **الوقت:** الصور الأكبر تحتاج حسابًا أكثر؛ انظروا القياس في ٤.٢.

### ٤.٢ GPU

```toml
[experiment]
device = "auto"                # الافتراضي: cuda (NVIDIA)، ثم mps (Apple)، ثم cpu
```
أو `hierflsec run exp/<file>.toml --device cpu` (والخيارات: `auto` و`cpu` و`cuda` و`mps`).

- نفس الملف يعمل على لابتوب بدون GPU، وعلى GPU (مثل Colab: *Runtime ← Change runtime type ← GPU*) بدون أي تعديل.
- يذكر `report.md` الجهاز المستخدم ووقت التشغيل الفعلي لكل run.
- الـ GPU يُستخدم للتدريب والتقييم فقط، والنتائج بنفس الملفات والشكل على أي جهاز.
- **قابلية التكرار:** نفس الـ seed على نفس الجهاز يعطي نفس النتائج. لكن حسابات الـ GPU لا تطابق حسابات الـ CPU حتى آخر رقم، فقد تختلف النتائج قليلًا بينهما؛ اذكروا الجهاز في تقاريركم.
- **الوقت المقاس** (3L، هجوم TLF على 10% من العملاء، FedAvg، PathMNIST بحجم 64×64، 20 جولة عامة، seed واحد): حوالي **50 دقيقة لكل run على معالج سحابي بنواتين (2 cores)** (قِيس 2,989 ثانية لـ run واحد، ببيانات بنفس أحجام وأبعاد PathMNIST بالضبط، لأن الملفات الحقيقية لم يمكن تحميلها على جهاز القياس؛ ووقت التدريب يعتمد على الأحجام لا على قيم البكسلات). أمر `run` يدرّب نسخة نظيفة ونسخة مهاجَمة، فالـ seed الواحد يأخذ حوالي **ساعة و40 دقيقة** على مثل هذا المعالج. اللابتوب بعدد نوى أكبر قد يكون أسرع (لم يُقَس). ولم يتوفر GPU لهذا القياس. للتجارب السريعة على CPU استخدموا `size = 28` أو جولات أقل؛ وللتجارب الكاملة بحجم 64×64 أو أكبر يُنصح بـ GPU (مثل Colab).

## ٥. الأسماء المتاحة

لعرض القائمة الكاملة مع وصف كل اسم:

```bash
python -m hierflsec list
```

| النوع | الأسماء |
|---|---|
| هجمات على البيانات | `label_flip_untargeted` (ULF)، `tlf_backdoor` (TLF)، `backdoor` |
| هجمات على النموذج من العميل | `sign_flip_client` (CSF)، `scaling`، `gaussian_client` |
| هجمات من الخوادم | `sign_flip_server` (SSF)، `gaussian_server`، `broadcast_tamper` |
| دفاعات | `fedavg` (بدون دفاع)، `mds_kmeans`، `median`، `trimmed_mean`، `krum`، `multi_krum`، `bulyan`، `norm_clip`، `geomed`، `foolsgold` |
| بيانات | `mnist`، `fashion-mnist`، `cifar10`، `medmnist` (مع `subset` و`size`)، `csv`، `synthetic` |

## ٦. أين النتائج؟

في `results/<التاريخ>_<الوقت>_<name>/`:

| الملف | المحتوى |
|---|---|
| `report.md` | ملخص التجربة، والنتائج النهائية (نظيف مقابل مهاجَم)، وأثر الهجوم |
| `mr_by_round.png` و`accuracy_by_round.png` و`loss_by_round.png` | لكل جولة، النظيف مقابل المهاجَم (المتوسط ± الانحراف على قيم seed): يبيّن التحسن أو التدهور خلال التدريب |
| `attack_effect_by_round.png` | الفرق بين المهاجَم والنظيف في كل جولة، لـ MR وASR: فوق الصفر يعني أن الهجوم يضر في تلك الجولة |
| `asr_by_round.png` | نسبة نجاح الهجوم (ASR) لكل جولة، إن كان للهجوم مقياس |
| `detection.png` | نسبة كشف المهاجمين (TPR/FPR) لكل مستوى، عند وجود دفاع |
| `summary.csv` | الأرقام النهائية مع فترة ثقة 95% |
| `paired.csv` | المهاجَم مقابل النظيف، مقترنين بقيمة seed: الفرق، وفترة الثقة 95%، وحجم الأثر dz، وقيمة p |
| `curves.csv` | كل الجولات لكل تشغيل، لرسم أشكالكم الخاصة |
| `runs/` | السجلات الخام لكل تشغيل |

### ٦.١ هل الفرق حقيقي؟ الاختبارات المقترنة

كل مقارنة **مقترنة بقيمة seed**: يُقارن seed 0 في التجربة A مع seed 0 في التجربة B، لأن نفس
الـ seed يعطي الطرفين نفس تقسيم البيانات والأوزان الأولى واختيار العملاء. يعرض التقرير لكل من
MR والدقة وASR: متوسط الفرق مع فترة ثقة 95%، وحجم الأثر `dz`، وقيمة p من اختبار sign-flip
permutation دقيق بطرفين، وقيمة p بعد تصحيح Holm على هذه المقاييس.

**كم seed نحتاج؟** مع n من قيم seed أصغر قيمة p ممكنة هي 2 / 2^n: ثلاثة seeds تعطي 0.25 (لا
يمكن أن يكون الفرق دالًّا)، وخمسة تعطي 0.0625، و**ستة تعطي 0.031**. لادعاء فرق دال استخدموا ستة
على الأقل، مثل `seeds = [0, 1, 2, 3, 4, 5]`. وإن كانت أقل فاعرضوا فترة الثقة وقولوا إن النتيجة
وصفية.

**مقارنة تجربتين** (مثلًا نفس الهجوم مع FedAvg ومع Krum): شغّلوا الاثنتين بنفس قيم seed، ثم

```
hierflsec compare results/<مجلد FedAvg> results/<مجلد Krum>
```

الفروق تُحسب B − A. يكتب الأمر `compare.md` و`compare.csv` في مجلد B (أو في `--out`). استخدموا
`--variant clean` لمقارنة التشغيلات النظيفة، و`--metrics final_mr final_f1_macro` لأعمدة أخرى من
`per_run.csv`. تأكدوا أن A وB لا يختلفان إلا فيما تختبرونه.

## ٧. هجومكم أو دفاعكم الخاص

كل هجوم أو دفاع هو ملف Python مستقل خاص بكم، ولا تحتاجون لتعديل كود المحاكي.

**١. ولّدوا القالب** (فيه شرح كل hook):

```bash
python -m hierflsec new attack my_attack       # أو: new defence my_defence
```

**٢. اكتبوا المنطق في الـ hook المناسب:**

| نوع الهجوم | الـ hook |
|---|---|
| تسميم البيانات (backdoor، label flipping) | `client_data(ctx, x, y)` ← يُرجع `x, y` |
| تعديل ما يرسله العميل (sign flip، scaling) | `client_update(ctx, delta)` ← يُرجع `delta` |
| خادم خبيث يرسل للأعلى | `server_upload(ctx, delta)` |
| خادم خبيث يرسل للأسفل | `server_broadcast(ctx, w)` |
| مقياس نجاح الهجوم | `evaluate(predict, x, y)` ← يُرجع `{"اسم": قيمة}` |

والدفاع يكتب `aggregate(ctx, deltas, n_samples, names)`، ويُرجع التحديث المجمّع و`{"flagged": [...], "scores": {...}}`، فتُحسب نسب الكشف لكل مستوى تلقائيًا.

استخدموا `ctx.rng` لأي عشوائية (حتى تبقى النتائج قابلة للتكرار)، و`self.params` للإعدادات المكتوبة في ملف التجربة.

**٣. اربطوه بملف التجربة:**

```toml
plugins = ["my_attack.py"]          # بجانب ملف التجربة في exp/، أو في المجلد الرئيسي

[[attacks]]
name = "my_attack"
on = "clients"
fraction = 0.1
params = { target = 7 }
```

**٤. شغّلوا** بأمر `python -m hierflsec run exp/3L_clean_mnist.toml`. يظهر مقياس هجومكم (من `evaluate`) في التقرير، للحالة النظيفة والمهاجَمة، مع رسم لكل جولة.

**مثال كامل للبدء منه:** `examples/plugins/my_backdoor.py` (هجوم backdoor بنمط خاص، يعمل على الصور والبيانات الجدولية)، وملف إعداداته `configs/examples/plugin_backdoor.toml`. ولاستخدام أداة مثل ART، استوردوها داخل ملفكم، مثل `from art.attacks.poisoning.perturbations import add_pattern_bd`.

## ٨. نتائجكم الخاصة

**مقاييس إضافية جاهزة،** تُحسب بعد كل جولة وتُرسم لكل جولة:

```toml
[analysis]
metrics = ["f1_macro", "precision_macro", "balanced_accuracy"]
```

**مقياسكم الخاص:**

```bash
python -m hierflsec new metric my_metric     # يكتب my_metric.py مع مثال
```

عدّلوا الدالة (تستقبل تنبؤات النموذج العام على بيانات الاختبار، وتُرجع `{اسم_العمود: قيمة}`)، ثم أضيفوا للإعدادات:

```toml
plugins = ["my_metric.py"]

[analysis]
metrics = ["my_metric"]
```

تُضاف أعمدته إلى `curves.csv`، ولكل عمود رسم خاص `<column>_by_round.png`.

**رسم أي عمود مسجَّل لكل جولة،** مثل recall لكلاس معيّن:

```toml
[experiment]
plots = ["recall_3"]
```

**تحليلكم الخاص:** يمكن قراءة `curves.csv` (كل جولة لكل تشغيل) و`per_run.csv` والسجلات الخام في `runs/` (لكل عقدة: `nodes.csv`، ولكل تجميع: `aggregations.csv` و`scores.csv`) بمكتبة pandas لعمل أي رسم أو جدول.

## ٩. أخطاء شائعة

- **اسم خاطئ** لهجوم أو دفاع: يظهر خطأ فيه قائمة الأسماء الصحيحة.
- **عدد مهاجمين أكبر من المتاح:** يظهر خطأ فيه العدد المتاح.
- **مسار `extends`** يُكتب نسبةً إلى مكان ملف التجربة نفسه. اكتبوا المسارات بـ `/` مثل `configs/hfl/3L.toml`، حتى في Windows: علامة `\` داخل علامات تنصيص مزدوجة تعطي الخطأ `Unescaped '\' in a string`. وللمسار الكامل في Windows استخدموا علامات تنصيص مفردة: `extends = 'C:\Users\me\hierflsec-lab\configs\hfl\3L.toml'`.
