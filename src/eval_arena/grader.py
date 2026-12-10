"""Compose deterministic checks and the rubric judge into one score."""

from __future__ import annotations

from pathlib import Path

import yaml

from . import judge as judge_module
from .checks import run_checks
from .models import Score, Submission, Task


def load_task(path: Path) -> Task:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    task = Task.model_validate(data)
    # Resolve sandboxed check paths relative to the task file so tasks are portable.
    for check in task.checks:
        if check.kind.value in {"pytest", "cargo"} and check.path:
            check.path = str((path.parent / check.path).resolve())
    return task


def load_tasks(directory: Path) -> dict[str, Task]:
    tasks = {}
    for path in sorted(directory.glob("*/task.yaml")):
        task = load_task(path)
        tasks[task.id] = task
    return tasks


def grade(task: Task, submission: Submission, *, use_judge: bool = True) -> Score:
    checks = run_checks(task.checks, submission.answer)

    criteria = []
    judge_available = False
    if use_judge and task.rubric and judge_module.is_available():
        try:
            criteria = judge_module.judge(task, submission.answer)
            judge_available = True
        except judge_module.JudgeUnavailableError:
            judge_available = False

    return Score(
        task_id=task.id,
        model=submission.model,
        author=submission.author,
        checks=checks,
        criteria=criteria,
        judge_available=judge_available,
    )


def format_report(score: Score) -> str:
    """A markdown report suitable for posting back on a GitHub issue."""
    lines = [
        f"### `{score.task_id}` — **{score.total:.0%}**",
        "",
        f"model: `{score.model}` · submitted by @{score.author}",
        "",
        "| check | weight | result |",
        "| --- | --- | --- |",
    ]
    for check in score.checks:
        mark = "pass" if check.passed else "**fail**"
        lines.append(f"| {check.description} | {check.weight:g} | {mark} |")

    if score.criteria:
        lines += ["", "| rubric criterion | weight | score |", "| --- | --- | --- |"]
        for criterion in score.criteria:
            label = f"{criterion.name} *(process)*" if criterion.process_only else criterion.name
            lines.append(f"| {label} | {criterion.weight:g} | {criterion.score:.2f} |")
    else:
        lines += ["", "> Rubric judge not configured; scored on verifiable checks only."]

    if score.checks and not score.passed_all_checks:
        lines += ["", "> Failed at least one verifiable check, so the total is capped at 69%."]

    return "\n".join(lines)
