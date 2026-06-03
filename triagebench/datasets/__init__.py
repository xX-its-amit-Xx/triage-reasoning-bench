"""Dataset loader for curated triage tasks.

Tasks are plain JSON files under ``triagebench/datasets/tasks/`` (one task per
file, validated against :class:`triagebench.schema.TriageTask`). Named *suites*
let you run thematic subsets (``pxr``, ``tox21``, ``chembl``, ``cliffs`` …).

Suites are resolved from two sources, unioned:

* each task's own ``suite`` field (so a task automatically joins its suite), and
* an optional ``suites.json`` manifest for curated, cross-cutting collections
  (e.g. a small ``smoke`` set, or a ``demo`` ordering).

``all`` always resolves to every task.
"""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from pathlib import Path

from ..schema import TriageTask

__all__ = [
    "tasks_dir",
    "list_tasks",
    "load_task",
    "load_all",
    "list_suites",
    "load_suite",
    "iter_task_files",
]


def tasks_dir() -> Path:
    """Directory holding the per-task JSON files."""
    return Path(str(resources.files("triagebench.datasets"))) / "tasks"


def iter_task_files() -> list[Path]:
    d = tasks_dir()
    if not d.is_dir():
        return []
    return sorted(p for p in d.glob("*.json"))


@lru_cache(maxsize=1)
def _load_all_cached() -> tuple[TriageTask, ...]:
    tasks: list[TriageTask] = []
    for path in iter_task_files():
        data = json.loads(path.read_text(encoding="utf-8"))
        task = TriageTask.model_validate(data)
        if task.task_id != path.stem:
            raise ValueError(
                f"task_id {task.task_id!r} does not match filename {path.name!r}"
            )
        tasks.append(task)
    ids = [t.task_id for t in tasks]
    dupes = {i for i in ids if ids.count(i) > 1}
    if dupes:
        raise ValueError(f"duplicate task ids across files: {dupes}")
    return tuple(tasks)


def load_all() -> list[TriageTask]:
    """Every task in the dataset, sorted by task id."""
    return sorted(_load_all_cached(), key=lambda t: t.task_id)


def list_tasks() -> list[str]:
    """All task ids."""
    return [t.task_id for t in load_all()]


def load_task(task_id: str) -> TriageTask:
    for t in load_all():
        if t.task_id == task_id:
            return t
    raise KeyError(f"unknown task: {task_id!r} (have {list_tasks()})")


@lru_cache(maxsize=1)
def _suite_manifest() -> dict[str, list[str]]:
    path = Path(str(resources.files("triagebench.datasets"))) / "suites.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def list_suites() -> dict[str, list[str]]:
    """Mapping of suite name -> ordered list of task ids."""
    suites: dict[str, list[str]] = {}
    for t in load_all():
        suites.setdefault(t.suite, []).append(t.task_id)
    # Curated manifest entries override / extend the field-derived ones.
    for name, ids in _suite_manifest().items():
        suites[name] = list(ids)
    suites["all"] = list_tasks()
    return {k: suites[k] for k in sorted(suites)}


def load_suite(name: str) -> list[TriageTask]:
    """Load every task in a suite, preserving the suite's order."""
    suites = list_suites()
    if name not in suites:
        raise KeyError(f"unknown suite: {name!r} (have {sorted(suites)})")
    return [load_task(tid) for tid in suites[name]]
