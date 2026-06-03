"""Leaderboard-style reports (Markdown + self-contained HTML).

Takes one or more :class:`~triagebench.harness.RunResult` objects (one per model)
and renders:

* a **leaderboard** ranking models by the composite score, with decision
  accuracy, mean reasoning rubric, cliff-awareness recall, liability recall and
  the reasoning-answer-gap rate; and
* **per-task drill-downs** placing each model's four-stage reasoning trace next to
  the expert gold rationale, so a reader can see *why* a score was earned.

The HTML is a single file with inline CSS and no JavaScript or external assets.
"""

from __future__ import annotations

import html
from pathlib import Path

from .datasets import load_task
from .harness import RunResult
from .schema import STAGE_ORDER, STAGE_TITLES, StageName

# ---------------------------------------------------------------------------
# Shared aggregation
# ---------------------------------------------------------------------------


def _rank(results: list[RunResult]) -> list[RunResult]:
    return sorted(results, key=lambda r: r.summary.mean_overall, reverse=True)


def _all_task_ids(results: list[RunResult]) -> list[str]:
    seen: list[str] = []
    for r in results:
        for rec in r.records:
            if rec.task_id not in seen:
                seen.append(rec.task_id)
    return seen


_PCT_COLS = [
    ("decision_accuracy", "Decision acc."),
    ("mean_reasoning_rubric", "Reasoning /3"),
    ("mean_cliff_recall", "Cliff recall"),
    ("mean_liability_recall", "Liability recall"),
    ("reasoning_answer_gap_rate", "Reason-gap"),
    ("mean_overall", "Overall"),
]


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------


def markdown_report(results: list[RunResult], *, title: str = "TriageBench leaderboard",
                    generated_at: str | None = None, drilldown: bool = True) -> str:
    results = _rank(results)
    lines: list[str] = [f"# {title}", ""]
    if generated_at:
        lines.append(f"_Generated {generated_at}_")
        lines.append("")
    if results:
        lines.append(f"Suite: **{results[0].suite}** · Tasks: **{results[0].summary.n_tasks}** · "
                     f"Models: **{len(results)}**")
        lines.append("")

    # Leaderboard
    header = ["Rank", "Model", "Decision acc.", "Reasoning /3", "Cliff recall",
              "Liability recall", "Reason-gap", "Overall"]
    lines.append("| " + " | ".join(header) + " |")
    lines.append("|" + "|".join(["---"] * len(header)) + "|")
    for i, r in enumerate(results, 1):
        s = r.summary
        lines.append(
            f"| {i} | `{r.model}` | {s.decision_accuracy:.0%} | {s.mean_reasoning_rubric:.2f} | "
            f"{s.mean_cliff_recall:.0%} | {s.mean_liability_recall:.0%} | "
            f"{s.reasoning_answer_gap_rate:.0%} | **{s.mean_overall:.3f}** |"
        )
    lines.append("")

    if drilldown:
        lines.append("## Per-task drill-downs")
        lines.append("")
        for tid in _all_task_ids(results):
            try:
                task = load_task(tid)
            except KeyError:
                continue  # run references a task no longer in the dataset
            lines.append(f"### {tid} — {task.title}")
            lines.append("")
            lines.append(f"**Gold decision:** `{task.gold.decision.value}` · "
                         f"advance {', '.join(task.gold.advance) or '—'} / "
                         f"drop {', '.join(task.gold.drop) or '—'}")
            lines.append("")
            lines.append(f"> {task.gold.summary}")
            lines.append("")
            # Per-model summary line
            lines.append("| Model | Decision | Rubric | Cliff | Liab. | Overall | Gap |")
            lines.append("|---|---|---|---|---|---|---|")
            for r in results:
                try:
                    c = r.card(tid)
                except KeyError:
                    continue
                mark = "✅" if c.decision_correct else "❌"
                gap = "⚠️" if c.reasoning_answer_gap else ""
                lines.append(
                    f"| `{r.model}` | {mark} {c.decision_pred.value} | "
                    f"{c.reasoning_rubric_mean:.2f} | {c.cliff_awareness_recall:.0%} | "
                    f"{c.liability_recall:.0%} | {c.overall:.3f} | {gap} |"
                )
            lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------

_CSS = """
:root { --bg:#0f1117; --card:#181b24; --ink:#e6e8ee; --muted:#9aa3b2; --line:#262a36;
        --good:#3fb950; --bad:#f85149; --warn:#d29922; --accent:#58a6ff; }
* { box-sizing: border-box; }
body { background:var(--bg); color:var(--ink); font:15px/1.55 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;
       margin:0; padding:32px; }
h1 { font-size:24px; margin:0 0 4px; } h2 { font-size:19px; margin:32px 0 12px; border-bottom:1px solid var(--line); padding-bottom:6px; }
h3 { font-size:16px; margin:22px 0 8px; }
.meta { color:var(--muted); margin-bottom:20px; }
table { border-collapse:collapse; width:100%; margin:8px 0 18px; background:var(--card); border-radius:10px; overflow:hidden; }
th,td { padding:9px 12px; text-align:left; border-bottom:1px solid var(--line); font-variant-numeric:tabular-nums; }
th { background:#1f2330; color:var(--muted); font-weight:600; font-size:13px; text-transform:uppercase; letter-spacing:.04em; }
tr:last-child td { border-bottom:none; }
td.num, th.num { text-align:right; }
code { background:#11141c; padding:1px 6px; border-radius:5px; font-size:13px; color:var(--accent); }
.bar { position:relative; background:#11141c; border-radius:5px; height:18px; min-width:90px; }
.bar > span { position:absolute; left:0; top:0; bottom:0; border-radius:5px; background:linear-gradient(90deg,#2563eb,#58a6ff); }
.bar > b { position:relative; z-index:1; padding-left:7px; font-weight:600; font-size:12px; line-height:18px; }
.good { color:var(--good); } .bad { color:var(--bad); } .warn { color:var(--warn); }
.rank1 td { background:#1c2433; }
.grid { display:grid; grid-template-columns:1fr 1fr; gap:16px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:14px 16px; }
.card h4 { margin:0 0 8px; font-size:14px; color:var(--accent); }
.stage { margin:8px 0; } .stage .t { color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.04em; }
.flags { margin-top:3px; } .flag { display:inline-block; background:#11141c; border:1px solid var(--line);
         border-radius:999px; padding:1px 9px; margin:2px 4px 0 0; font-size:12px; color:#d6deeb; }
ul { margin:4px 0 4px 18px; padding:0; } li { margin:2px 0; }
.pill { display:inline-block; border-radius:999px; padding:1px 9px; font-size:12px; font-weight:600; }
.pill.go { background:#10341c; color:var(--good); } .pill.nogo { background:#3a1414; color:var(--bad); }
.pill.hold { background:#3a2e10; color:var(--warn); }
.small { color:var(--muted); font-size:13px; }
"""


def _bar(value: float, fmt: str = "{:.0%}") -> str:
    pct = max(0.0, min(1.0, value))
    return f'<div class="bar"><span style="width:{pct*100:.0f}%"></span><b>{fmt.format(value)}</b></div>'


def _pill(decision: str) -> str:
    cls = {"GO": "go", "NO_GO": "nogo", "HOLD": "hold"}.get(decision, "hold")
    return f'<span class="pill {cls}">{html.escape(decision)}</span>'


def _stage_block(title: str, observations, flags, conclusion) -> str:
    obs = "".join(f"<li>{html.escape(str(o))}</li>" for o in observations) or "<li class='small'>—</li>"
    fl = "".join(f'<span class="flag">{html.escape(str(f))}</span>' for f in flags)
    concl = html.escape(conclusion or "")
    return (f'<div class="stage"><div class="t">{html.escape(title)}</div>'
            f'<ul>{obs}</ul>'
            f'{("<div class=flags>" + fl + "</div>") if fl else ""}'
            f'{("<div class=small>→ " + concl + "</div>") if concl else ""}</div>')


def html_report(results: list[RunResult], *, title: str = "TriageBench leaderboard",
                generated_at: str | None = None, drilldown: bool = True) -> str:
    results = _rank(results)
    parts: list[str] = []
    parts.append(f"<!doctype html><html><head><meta charset='utf-8'>"
                 f"<meta name='viewport' content='width=device-width, initial-scale=1'>"
                 f"<title>{html.escape(title)}</title><style>{_CSS}</style></head><body>")
    parts.append(f"<h1>{html.escape(title)}</h1>")
    meta = []
    if results:
        meta.append(f"Suite <code>{html.escape(results[0].suite)}</code>")
        meta.append(f"{results[0].summary.n_tasks} tasks")
        meta.append(f"{len(results)} models")
    if generated_at:
        meta.append(html.escape(generated_at))
    parts.append(f"<div class='meta'>{' · '.join(meta)}</div>")

    # Leaderboard
    parts.append("<h2>Leaderboard</h2>")
    parts.append("<table><thead><tr><th>#</th><th>Model</th>"
                 "<th class='num'>Decision acc.</th><th class='num'>Reasoning /3</th>"
                 "<th class='num'>Cliff recall</th><th class='num'>Liability recall</th>"
                 "<th class='num'>Reason-gap</th><th>Overall</th></tr></thead><tbody>")
    for i, r in enumerate(results, 1):
        s = r.summary
        cls = " class='rank1'" if i == 1 else ""
        parts.append(
            f"<tr{cls}><td>{i}</td><td><code>{html.escape(r.model)}</code></td>"
            f"<td class='num'>{s.decision_accuracy:.0%}</td>"
            f"<td class='num'>{s.mean_reasoning_rubric:.2f}</td>"
            f"<td class='num'>{s.mean_cliff_recall:.0%}</td>"
            f"<td class='num'>{s.mean_liability_recall:.0%}</td>"
            f"<td class='num'>{s.reasoning_answer_gap_rate:.0%}</td>"
            f"<td>{_bar(s.mean_overall, '{:.3f}')}</td></tr>"
        )
    parts.append("</tbody></table>")

    if drilldown:
        parts.append("<h2>Per-task drill-downs</h2>")
        for tid in _all_task_ids(results):
            try:
                task = load_task(tid)
            except KeyError:
                continue  # run references a task no longer in the dataset
            parts.append(f"<h3>{html.escape(tid)} — {html.escape(task.title)}</h3>")
            parts.append(f"<div class='small'>Gold {_pill(task.gold.decision.value)} · "
                         f"advance {html.escape(', '.join(task.gold.advance) or '—')} / "
                         f"drop {html.escape(', '.join(task.gold.drop) or '—')}</div>")
            parts.append(f"<p class='small'>{html.escape(task.gold.summary)}</p>")

            # model summary table
            parts.append("<table><thead><tr><th>Model</th><th>Decision</th>"
                         "<th class='num'>Rubric</th><th class='num'>Cliff</th>"
                         "<th class='num'>Liab.</th><th class='num'>Overall</th><th>Gap?</th></tr></thead><tbody>")
            for r in results:
                try:
                    c = r.card(tid)
                except KeyError:
                    continue
                mark = "<span class='good'>&#10003;</span>" if c.decision_correct else "<span class='bad'>&#10007;</span>"
                gap = "<span class='warn'>⚠ gap</span>" if c.reasoning_answer_gap else ""
                parts.append(
                    f"<tr><td><code>{html.escape(r.model)}</code></td>"
                    f"<td>{mark} {_pill(c.decision_pred.value)}</td>"
                    f"<td class='num'>{c.reasoning_rubric_mean:.2f}</td>"
                    f"<td class='num'>{c.cliff_awareness_recall:.0%}</td>"
                    f"<td class='num'>{c.liability_recall:.0%}</td>"
                    f"<td class='num'>{c.overall:.3f}</td><td>{gap}</td></tr>"
                )
            parts.append("</tbody></table>")

            # gold vs trace (first/best model trace shown side by side with gold)
            best = results[0] if results else None
            if best is not None:
                try:
                    rec = next(x for x in best.records if x.task_id == tid)
                except StopIteration:
                    rec = None
                parts.append("<div class='grid'>")
                # gold
                gold_html = ["<div class='card'><h4>Gold rationale</h4>"]
                for st in STAGE_ORDER:
                    gs = task.gold.stage(st)
                    if gs is None:
                        continue
                    gold_html.append(_stage_block(STAGE_TITLES[st], gs.key_points,
                                                  gs.must_mention, gs.rationale))
                gold_html.append("</div>")
                parts.append("".join(gold_html))
                # trace
                if rec is not None:
                    tr_html = [f"<div class='card'><h4>{html.escape(best.model)} trace</h4>"]
                    for st in STAGE_ORDER:
                        sr = rec.decision.stage(st)
                        if sr is None:
                            tr_html.append(_stage_block(STAGE_TITLES[st], ["(stage missing)"], [], ""))
                        else:
                            tr_html.append(_stage_block(STAGE_TITLES[st], sr.observations,
                                                        sr.flags, sr.conclusion))
                    tr_html.append("</div>")
                    parts.append("".join(tr_html))
                parts.append("</div>")

    parts.append("</body></html>")
    return "".join(parts)


def write_report(results: list[RunResult], out_path: str | Path, *, fmt: str | None = None,
                 title: str = "TriageBench leaderboard", generated_at: str | None = None,
                 drilldown: bool = True) -> Path:
    out_path = Path(out_path)
    if fmt is None:
        fmt = "html" if out_path.suffix.lower() in {".html", ".htm"} else "md"
    if fmt == "html":
        text = html_report(results, title=title, generated_at=generated_at, drilldown=drilldown)
    else:
        text = markdown_report(results, title=title, generated_at=generated_at, drilldown=drilldown)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding="utf-8")
    return out_path


__all__ = ["markdown_report", "html_report", "write_report"]
