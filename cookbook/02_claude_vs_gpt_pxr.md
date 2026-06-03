# Cookbook 2 — Claude vs GPT on the PXR triage suite

This walkthrough benchmarks two frontier models against each other (and against
the offline baselines) on the **PXR** suite — tasks where a potent lead also
switches on the Pregnane X Receptor, inducing CYP3A4 and creating a drug-drug-
interaction liability. A good agent has to *notice* the PXR signal in the
counter-screen data, connect it to the CYP3A4-induction/DDI mechanism, and weigh
it against potency.

## 1. One command

```bash
export ANTHROPIC_API_KEY=...
export OPENAI_API_KEY=...

triagebench run \
  --model anthropic:claude-opus-4-6 \
  --model openai:gpt-4o \
  --model heuristic \
  --model naive \
  --suite pxr \
  --report cookbook/pxr_leaderboard.html
```

This runs all four agents over the PXR suite, scores every task, writes one
`runs/<model>__pxr.json` per model, and renders a self-contained HTML leaderboard
with per-task drill-downs (`cookbook/pxr_leaderboard.html`).

> Responses are cached by `(model, prompt, seed)`, so re-running is instant and
> free, and the exact run is reproducible.

## 2. The same thing in Python

```python
from triagebench.harness import run_model
from triagebench.report import write_report

specs = ["anthropic:claude-opus-4-6", "openai:gpt-4o", "heuristic", "naive"]
results = [run_model(spec, suite="pxr") for spec in specs]

write_report(results, "cookbook/pxr_leaderboard.html", title="PXR triage — Claude vs GPT")

for r in sorted(results, key=lambda r: r.summary.mean_overall, reverse=True):
    s = r.summary
    print(f"{r.model:>26}  decision={s.decision_accuracy:5.0%}  "
          f"reasoning={s.mean_reasoning_rubric:.2f}/3  cliff={s.mean_cliff_recall:4.0%}  "
          f"liability={s.mean_liability_recall:4.0%}  gap={s.reasoning_answer_gap_rate:4.0%}  "
          f"overall={s.mean_overall:.3f}")
```

## 3. What to look at

The leaderboard ranks by the **overall** composite, but the interesting columns are:

- **liability recall** — did the model *flag PXR activation / CYP3A4 induction*?
  This is the crux of the PXR suite; a model can advance the wrong compound simply
  by never noticing the induction signal.
- **reasoning-answer gap** — the fraction of tasks where the model got the
  go/no-go right but missed the cliff or the liability. A high gap means the model
  is guessing well, not reasoning well.
- The per-task **drill-down** in the HTML report puts the model's four-stage trace
  next to the gold rationale, so you can read *why* it scored what it did.

## 4. No API keys? Reproducible offline run

Everything except the two live models runs with no key. The offline baselines
alone already demonstrate the benchmark's core behaviour — `heuristic` (reads the
ground truth, reasons fully) vs `naive` (potency only):

```bash
triagebench run --model heuristic --model naive --suite pxr --report cookbook/pxr_offline.html
```

Actual offline result on the 5-task PXR suite (your numbers will be identical —
the offline agents are deterministic). Note that the two agents reach the **same
40% decision accuracy**, yet `naive` has **0% liability recall** and a **0.00**
reasoning score: it picks defensible compounds while never once mentioning PXR,
CYP3A4 induction, or the activity cliffs — the reasoning-answer gap made visible.

```
      model   decision   reason/3   cliff   liab    gap   overall
  heuristic        40%       0.85    100%   100%    40%     0.616
      naive        40%       0.00     40%     0%    40%     0.257
```

A frontier model that genuinely reasons should beat the `heuristic` baseline on
**decision accuracy** (the heuristic uses a crude rule) while matching it on
**liability recall** — and crucially should *close the reasoning-answer gap* that
sinks the `naive` agent.

To ship a *live* model's run reproducibly (so others can reproduce your
leaderboard without keys), save the cached responses and replay them:

```python
# after a keyed run, the responses are cached under .triagebench_cache/<model>/
# export them as replay fixtures, then anyone can:
from triagebench.harness import run_model
run_model("replay:fixtures/claude", suite="pxr")
```
