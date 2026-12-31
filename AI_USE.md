# Record of AI assistance (for the journal AI-use declaration)

Elsevier's policy (which applies to SoftwareX) asks that AI used for writing or editing code, as part of the research methods, be described in the Methods section: tool or model name, version and developer. Keep this log up to date.

| Date | Tool | What it did | Human review |
|---|---|---|---|
| 2026-12 | Claude Opus 5.5 (Anthropic), via claude.ai | Drafted the code: engine, hooks, config loader, experiment runner and report, attacks, defences, MDS, data loaders, tests, Colab notebook. | **Pending:** Dr. Duaa Alqattan to review every module and run the tests. |
| 2026-12-30 | Claude Opus 5.6 (Anthropic), via claude.ai | Changed the detection ground truth (TPR, FPR, AUC) in `engine.py`: a server counts as malicious only in rounds where an attacker's update reached its upload. Added three tests. | **Reviewed:** Dr. Duaa Alqattan reviewed and merged it (PR #1, 2026-12-30). On 2026-12-31 all 62 tests passed on Linux and a 4-level check confirmed the label propagates correctly; CI passed on Windows and Linux (Python 3.13, 3.14). |
| 2026-12-21 | Claude Opus 5.5 (Anthropic), via claude.ai | Added paired statistics: attacked vs clean paired test in the report and `paired.csv` (difference, 95% CI, dz, exact sign-flip p, Holm), the `hierflsec compare` command, two tests and guide section 6.1. | **Pending:** Dr. Duaa Alqattan to review the code and run the tests. |
| 2026-12-31 | Claude Opus 5.5 (Anthropic), via claude.ai | Added a test that the detection label propagates correctly through four levels (no defence; Krum at the edge; Krum at the regional server). | **Pending:** Dr. Duaa Alqattan to review the test. |

Add a row whenever AI-assisted code is changed or added, and say what you verified.
