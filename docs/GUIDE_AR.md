# دليل الاستخدام: تشغيل أي معمارية، مع هجوم أو بدونه، ومع دفاع أو بدونه

## ١. التثبيت

**على Colab:** افتحوا `notebooks/HierFLSec_Colab.ipynb` وشغّلوا خلية التثبيت. ستطلب منكم token من GitHub ما دام المستودع خاصًا.

**على الجهاز:**

```bash
git clone https://github.com/HierFLSec/hierflsec-lab.git
cd hierflsec-lab
pip install -e ".[full]"
```

للتأكد أن كل شيء يعمل (دقيقة تقريبًا، بدون تحميل بيانات):

```bash
python -m hierflsec run configs/examples/quickstart.toml
```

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

لكل تجربة، اكتبوا ملفًا صغيرًا في المجلد الرئيسي للمستودع، يبدأ بسطر `extends` ليرث المعمارية، ثم أضيفوا فقط ما تريدون تغييره.

قبل التشغيل، تأكدوا دائمًا من الملف بأمر `check`. يفحص الأسماء ويعرض من هم المهاجمون، بدون تدريب:

```bash
python -m hierflsec check my_exp.toml
python -m hierflsec run   my_exp.toml
```

### (أ) بدون هجوم وبدون دفاع

```toml
extends = "configs/hfl/3L.toml"      # أو 2L.toml أو 4L.toml
name = "3L_clean"
```

### (ب) مع هجوم، بدون دفاع

```toml
extends = "configs/hfl/3L.toml"
name = "3L_tlf_10pct"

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
extends = "configs/hfl/3L.toml"
name = "3L_krum"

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
extends = "configs/hfl/3L.toml"
name = "3L_tlf_vs_mds"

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
extends = "configs/hfl/4L.toml"
name = "4L_ssf"

[[attacks]]
name = "sign_flip_server"
on = "edges"                   # على edge servers
count = 2

[defence]
level1 = { name = "trimmed_mean", beta = 0.2 }   # في 4L: الخادم الإقليمي يجمع نماذج الـ edges
```

### (و) CML مع هجوم، للمقارنة مع FL وHFL

```toml
extends = "configs/hfl/CML.toml"
name = "CML_tlf_10pct"

[[attacks]]
name = "tlf_backdoor"
on = "clients"
fraction = 0.10
```

شغّلوا نفس قسم `[[attacks]]` مع `2L.toml` و`3L.toml` و`4L.toml` للمقارنة بين الإعدادات الأربعة.

### (ز) معمارية بشكل مختلف

```toml
extends = "configs/hfl/3L.toml"
name = "3L_10x10"

[topology]
shape = [10, 10]               # السحابة ← 10 edges ← 10 عملاء لكل edge
```

`shape = [50]` يعني تعلمًا مسطّحًا بـ 50 عميلًا، و`shape = [4, 5, 5]` يعني أربعة مستويات.

## ٤. تغيير أي إعداد

داخل الملف، أضيفوا القسم المطلوب فقط، مثل:

```toml
[data]
dataset = "fashion-mnist"      # أو "mnist" أو "cifar10" أو "csv"
alpha = 0.1                    # درجة عدم التجانس: الأصغر أكثر اختلافًا بين العملاء

[federated]
rounds = [10, 2]               # 10 جولات عامة، وجولتان عند كل edge

[experiment]
seeds = [0, 1, 2]              # تكرار التجربة 3 مرات للحصول على متوسط وفترة ثقة
```

أو من سطر الأوامر بدون تعديل الملف:

```bash
python -m hierflsec run my_exp.toml --seeds 0 1 2 --set data.alpha=0.1
```

**لتجربة سريعة:** قللوا الجولات، مثلًا `--set federated.rounds=[3,1]`. التشغيل الكامل على MNIST قد يأخذ ربع ساعة أو أكثر على CPU.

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

## ٦. أين النتائج؟

في `results/<name>/`:

| الملف | المحتوى |
|---|---|
| `report.md` | ملخص التجربة، والنتائج النهائية (نظيف مقابل مهاجَم)، وأثر الهجوم |
| `mr_by_round.png` | معدل الخطأ في التصنيف (MR) لكل جولة |
| `asr_by_round.png` | نسبة نجاح الهجوم (ASR) لكل جولة، إن كان للهجوم مقياس |
| `detection.png` | نسبة كشف المهاجمين (TPR/FPR) لكل مستوى، عند وجود دفاع |
| `summary.csv` | الأرقام النهائية مع فترة ثقة 95% |
| `curves.csv` | كل الجولات لكل تشغيل، لرسم أشكالكم الخاصة |
| `runs/` | السجلات الخام لكل تشغيل |

## ٧. أخطاء شائعة

- **اسم خاطئ** لهجوم أو دفاع: يظهر خطأ فيه قائمة الأسماء الصحيحة.
- **عدد مهاجمين أكبر من المتاح:** يظهر خطأ فيه العدد المتاح.
- **مسار `extends`** يُكتب نسبةً إلى مكان ملف التجربة نفسه.
