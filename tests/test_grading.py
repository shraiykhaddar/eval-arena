from pathlib import Path

import pytest

from eval_arena.checks import run_checks
from eval_arena.cli import parse_issue
from eval_arena.grader import format_report, grade, load_tasks
from eval_arena.leaderboard import record, render_svg
from eval_arena.models import Check, CheckKind, Score, Submission

TASKS = load_tasks(Path(__file__).resolve().parents[1] / "tasks")

GOOD_JSON = (
    '{"invoice": "INV-2291", "qty": 3, "unit_price": 45.5, '
    '"currency": "EUR", "due": "2026-01-14", "paid": true}'
)


def test_tasks_load():
    assert set(TASKS) == {
        "json-extract",
        "leak-detector",
        "ledger-core",
        "scheduler-issues",
        "spsc-ring",
    }


def test_correct_json_passes_every_check():
    task = TASKS["json-extract"]
    sub = Submission(task_id=task.id, model="m", author="a", answer=GOOD_JSON)
    score = grade(task, sub, use_judge=False)
    assert score.passed_all_checks
    assert score.total == 1.0


def test_wrong_value_loses_weighted_credit():
    task = TASKS["json-extract"]
    bad = GOOD_JSON.replace('"INV-2291"', '"INV-0000"')
    sub = Submission(task_id=task.id, model="m", author="a", answer=bad)
    score = grade(task, sub, use_judge=False)
    assert not score.passed_all_checks
    assert 0 < score.total < 1


def test_answer_inside_code_fence_is_accepted():
    task = TASKS["json-extract"]
    fenced = f"```json\n{GOOD_JSON}\n```"
    sub = Submission(task_id=task.id, model="m", author="a", answer=fenced)
    score = grade(task, sub, use_judge=False)
    assert score.passed_all_checks


def test_prose_only_answer_scores_zero():
    task = TASKS["json-extract"]
    answer = "The invoice is INV-2291 for three widgets."
    sub = Submission(task_id=task.id, model="m", author="a", answer=answer)
    score = grade(task, sub, use_judge=False)
    assert score.total == 0.0


def test_pytest_check_runs_real_code():
    task = TASKS["leak-detector"]
    solution = '''
def contamination(train, eval_set, n=8):
    if not eval_set:
        return 0.0
    grams = set()
    for item in train:
        tokens = item.split()
        for i in range(len(tokens) - n + 1):
            grams.add(tuple(tokens[i : i + n]))
    hits = 0
    for item in eval_set:
        tokens = item.split()
        if any(tuple(tokens[i : i + n]) in grams for i in range(len(tokens) - n + 1)):
            hits += 1
    return hits / len(eval_set)
'''
    sub = Submission(task_id=task.id, model="m", author="a", answer=solution)
    score = grade(task, sub, use_judge=False)
    assert score.passed_all_checks, format_report(score)


def test_broken_solution_fails_pytest_check():
    task = TASKS["leak-detector"]
    sub = Submission(
        task_id=task.id, model="m", author="a", answer="def contamination(a, b, n=8): return 1.0"
    )
    score = grade(task, sub, use_judge=False)
    assert not score.passed_all_checks


def test_negate_inverts_a_check():
    check = Check(kind=CheckKind.CONTAINS, expected="sorry", negate=True, description="no apology")
    assert run_checks([check], "here is the answer")[0].passed
    assert not run_checks([check], "sorry, I cannot")[0].passed


def test_failing_a_check_caps_the_total_below_passing_submissions():
    partial = Score(
        task_id="t",
        model="m",
        author="a",
        checks=[
            {"description": "c1", "weight": 1, "passed": True},
            {"description": "c2", "weight": 1, "passed": False},
        ],
        criteria=[{"name": "r", "weight": 1, "score": 1.0}],
        judge_available=True,
    )
    assert partial.total <= 0.69


def test_parse_issue_reads_the_form():
    body = "### task\n\njson-extract\n\n### model\n\ngpt-x\n\n### answer\n\n{}\n"
    sub = parse_issue(body, "octocat")
    assert (sub.task_id, sub.model, sub.author) == ("json-extract", "gpt-x", "octocat")


def test_parse_issue_rejects_missing_answer():
    with pytest.raises(ValueError, match="answer"):
        parse_issue("### task\n\njson-extract\n", "octocat")


def test_leaderboard_keeps_best_per_model(tmp_path):
    store = tmp_path / "leaderboard.json"
    hit = [{"description": "c", "weight": 1, "passed": True}]
    miss = [{"description": "c", "weight": 1, "passed": False}]
    high = Score(task_id="t", model="m", author="a", checks=hit)
    low = Score(task_id="t", model="m", author="b", checks=miss)
    record(store, high)
    entries = record(store, low)
    assert len(entries) == 1
    assert entries[0]["total"] == 1.0
    assert entries[0]["author"] == "a"


def test_svg_renders_for_empty_and_populated():
    assert "no submissions yet" in render_svg([])
    svg = render_svg([{"task_id": "t", "model": "m", "author": "a", "total": 0.8}])
    assert svg.startswith("<svg") and svg.endswith("</svg>")
