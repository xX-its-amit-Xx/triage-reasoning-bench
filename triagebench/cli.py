"""Command-line interface: ``triagebench <command>``.

Commands
--------
* ``list``      — list available tasks and suites.
* ``features``  — print the RDKit ground-truth feature report for one task.
* ``run``       — run one or more models over a suite, score them, save results
                  (and optionally emit a report).
* ``score``     — aggregate saved run files into a leaderboard table (stdout).
* ``report``    — render an HTML/Markdown leaderboard + drill-downs from run files.

Everything works offline with the ``heuristic`` / ``naive`` / ``replay`` agents;
``anthropic:<model>`` and ``openai:<model>`` need the matching API key.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from . import __version__


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)


def _fmt_table(headers: list[str], rows: list[list[str]]) -> str:
    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))
    line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    sep = "  ".join("-" * widths[i] for i in range(len(headers)))
    out = [line, sep]
    for row in rows:
        out.append("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Commands
# ---------------------------------------------------------------------------


def cmd_list(args) -> int:
    from .datasets import list_suites, load_all

    if args.suites:
        suites = list_suites()
        rows = [[name, str(len(ids))] for name, ids in suites.items()]
        print(_fmt_table(["suite", "tasks"], rows))
        return 0
    rows = []
    for t in load_all():
        rows.append([t.task_id, t.suite, t.difficulty, t.title])
    print(_fmt_table(["task_id", "suite", "difficulty", "title"], rows))
    print(f"\n{len(rows)} tasks. Use `triagebench list --suites` for suites.")
    return 0


def cmd_features(args) -> int:
    import json as _json

    from .datasets import load_task
    from .features import compute_features

    task = load_task(args.task_id)
    rep = compute_features(task)
    if args.json:
        print(rep.model_dump_json(indent=2))
        return 0

    print(f"# {task.task_id} — {task.title}\n")
    rows = []
    for c in rep.compounds:
        rows.append([
            c.id, str(c.mw), str(c.clogp), str(c.tpsa), str(c.hbd), str(c.hba),
            str(c.qed), str(c.esol_logs), str(c.ligand_efficiency or "-"),
            ",".join(l.value for l in c.liabilities) or "-",
        ])
    print(_fmt_table(
        ["id", "MW", "cLogP", "TPSA", "HBD", "HBA", "QED", "ESOL", "LE", "liabilities"], rows))
    print("\nActivity cliffs (SALI):")
    if rep.cliffs:
        for cl in rep.cliffs:
            print(f"  {cl.compound_a} ~ {cl.compound_b} [{cl.assay}]: "
                  f"sim={cl.similarity} dPact={cl.delta_pactivity} SALI={cl.sali}")
    else:
        print("  (none)")
    print("\nTask-level liabilities:", ", ".join(l.value for l in rep.task_liabilities) or "(none)")
    print("\nGold decision:", task.gold.decision.value,
          "| must-flag liabilities:", ", ".join(l.value for l in task.gold.must_flag_liabilities) or "-")
    _ = _json  # keep import meaningful even if --json unused
    return 0


def _summary_rows(results) -> list[list[str]]:
    ranked = sorted(results, key=lambda r: r.summary.mean_overall, reverse=True)
    rows = []
    for i, r in enumerate(ranked, 1):
        s = r.summary
        rows.append([
            str(i), r.model, f"{s.decision_accuracy:.0%}", f"{s.mean_reasoning_rubric:.2f}",
            f"{s.mean_cliff_recall:.0%}", f"{s.mean_liability_recall:.0%}",
            f"{s.reasoning_answer_gap_rate:.0%}", f"{s.mean_overall:.3f}",
        ])
    return rows


_SUMMARY_HEADERS = ["#", "model", "dec.acc", "reason/3", "cliff", "liab", "gap", "overall"]


def cmd_run(args) -> int:
    from .harness import run_model
    from .report import write_report

    out_dir = Path(args.out_dir)
    results = []
    for spec in args.model:
        def _progress(task, decision, card, _spec=spec):
            if not args.quiet:
                mark = "OK " if card.decision_correct else "x  "
                print(f"  [{_spec}] {task.task_id:<28} {mark} "
                      f"dec={card.decision_pred.value:<5} rubric={card.reasoning_rubric_mean:.2f} "
                      f"overall={card.overall:.3f}")
        if not args.quiet:
            print(f"\n=== running {spec} on suite '{args.suite}' ===")
        try:
            result = run_model(
                spec, args.suite, limit=args.limit, on_task=_progress,
                cache=not args.no_cache,
            )
        except Exception as exc:  # surface a clean message rather than a traceback
            print(f"error running {spec!r}: {exc}", file=sys.stderr)
            if args.strict:
                return 2
            continue
        path = out_dir / f"{_safe(spec)}__{args.suite}.json"
        result.save(path)
        results.append(result)
        if not args.quiet:
            print(f"  saved -> {path}")

    if not results:
        print("no successful runs", file=sys.stderr)
        return 1
    print("\n" + _fmt_table(_SUMMARY_HEADERS, _summary_rows(results)))
    if args.report:
        write_report(results, args.report, title=args.title or "TriageBench leaderboard")
        print(f"\nreport -> {args.report}")
    return 0


def cmd_score(args) -> int:
    from .harness import RunResult

    results = [RunResult.load(p) for p in args.run]
    print(_fmt_table(_SUMMARY_HEADERS, _summary_rows(results)))
    # Highlight reasoning-answer-gap cases.
    print("\nReasoning-answer gaps (right call, weak reasoning):")
    any_gap = False
    for r in results:
        for rec in r.records:
            if rec.scorecard.reasoning_answer_gap:
                any_gap = True
                print(f"  {r.model:<26} {rec.task_id:<28} "
                      f"rubric={rec.scorecard.reasoning_rubric_mean:.2f} "
                      f"liab={rec.scorecard.liability_recall:.0%} cliff={rec.scorecard.cliff_awareness_recall:.0%}")
    if not any_gap:
        print("  (none)")
    return 0


def cmd_report(args) -> int:
    from .harness import RunResult
    from .report import write_report

    results = [RunResult.load(p) for p in args.run]
    write_report(results, args.out, title=args.title or "TriageBench leaderboard",
                 drilldown=not args.no_drilldown)
    print(f"report -> {args.out}")
    return 0


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="triagebench", description=__doc__.split("\n")[0])
    p.add_argument("--version", action="version", version=f"triage-reasoning-bench {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    pl = sub.add_parser("list", help="list tasks or suites")
    pl.add_argument("--suites", action="store_true", help="list suites instead of tasks")
    pl.set_defaults(func=cmd_list)

    pf = sub.add_parser("features", help="show RDKit ground-truth features for a task")
    pf.add_argument("task_id")
    pf.add_argument("--json", action="store_true", help="emit the full FeatureReport as JSON")
    pf.set_defaults(func=cmd_features)

    pr = sub.add_parser("run", help="run model(s) over a suite and score them")
    pr.add_argument("--model", action="append", required=True,
                    help="agent spec; repeatable (e.g. heuristic, naive, anthropic:claude-..., openai:gpt-...)")
    pr.add_argument("--suite", default="all", help="suite name (default: all)")
    pr.add_argument("--limit", type=int, default=None, help="cap number of tasks")
    pr.add_argument("--out-dir", default="runs", help="directory for run JSON (default: runs)")
    pr.add_argument("--report", default=None, help="also write a combined report to this path")
    pr.add_argument("--title", default=None)
    pr.add_argument("--no-cache", action="store_true", help="disable LLM response caching")
    pr.add_argument("--strict", action="store_true", help="abort on the first model error")
    pr.add_argument("--quiet", action="store_true")
    pr.set_defaults(func=cmd_run)

    ps = sub.add_parser("score", help="aggregate saved run files into a leaderboard")
    ps.add_argument("run", nargs="+", help="one or more run JSON files")
    ps.set_defaults(func=cmd_score)

    prep = sub.add_parser("report", help="render an HTML/Markdown report from run files")
    prep.add_argument("run", nargs="+", help="one or more run JSON files")
    prep.add_argument("--out", required=True, help="output path (.html or .md)")
    prep.add_argument("--title", default=None)
    prep.add_argument("--no-drilldown", action="store_true")
    prep.set_defaults(func=cmd_report)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
