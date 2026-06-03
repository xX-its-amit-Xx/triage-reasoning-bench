from __future__ import annotations

from triagebench.agents import HeuristicAgent, NaiveAgent
from triagebench.harness import RunResult, run_suite
from triagebench.report import html_report, markdown_report


def test_run_suite_and_summary(sample_task):
    result = run_suite(HeuristicAgent(), [sample_task], suite="unit")
    assert result.summary.n_tasks == 1
    assert result.records[0].task_id == sample_task.task_id
    assert 0.0 <= result.summary.mean_overall <= 1.0


def test_run_result_roundtrip(tmp_path, sample_task):
    result = run_suite(HeuristicAgent(), [sample_task], suite="unit")
    path = result.save(tmp_path / "run.json")
    loaded = RunResult.load(path)
    assert loaded.model == result.model
    assert loaded.card(sample_task.task_id).overall == result.records[0].scorecard.overall


def test_reports_render(sample_task):
    results = [
        run_suite(HeuristicAgent(), [sample_task], suite="unit"),
        run_suite(NaiveAgent(), [sample_task], suite="unit"),
    ]
    md = markdown_report(results, drilldown=False)
    assert "Leaderboard" in md or "leaderboard" in md
    assert "heuristic" in md and "naive" in md

    html = html_report(results, drilldown=False)
    assert html.startswith("<!doctype html>")
    assert "Overall" in html
    # the better-reasoning model should be ranked first (appears before the other)
    assert html.index("heuristic") < html.index("naive")
