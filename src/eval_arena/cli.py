"""Command line entry point used by both humans and the GitHub Action."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from .grader import format_report, grade, load_tasks
from .leaderboard import record, write_svg
from .models import Submission

ROOT = Path(__file__).resolve().parents[2]
TASKS_DIR = ROOT / "tasks"
DATA_FILE = ROOT / "docs" / "leaderboard.json"
SVG_FILE = ROOT / "docs" / "leaderboard.svg"

FIELD_PATTERN = re.compile(r"^###\s+(task|model)\s*\n+(.+?)\s*$", re.MULTILINE | re.IGNORECASE)
ANSWER_PATTERN = re.compile(r"^###\s+answer\s*\n+(.*)", re.MULTILINE | re.IGNORECASE | re.DOTALL)


def parse_issue(body: str, author: str) -> Submission:
    """Parse a GitHub issue-form body into a Submission."""
    fields = {key.lower(): value.strip() for key, value in FIELD_PATTERN.findall(body)}
    answer_match = ANSWER_PATTERN.search(body)
    if not answer_match:
        raise ValueError("issue is missing an '### answer' section")
    missing = {"task", "model"} - fields.keys()
    if missing:
        raise ValueError(f"issue is missing section(s): {', '.join(sorted(missing))}")
    return Submission(
        task_id=fields["task"],
        model=fields["model"],
        author=author,
        answer=answer_match.group(1).strip(),
    )


def _cmd_grade(args: argparse.Namespace) -> int:
    tasks = load_tasks(TASKS_DIR)
    body = Path(args.issue_body).read_text(encoding="utf-8")

    try:
        submission = parse_issue(body, args.author)
    except ValueError as exc:
        print(f"Could not read that submission: {exc}", file=sys.stderr)
        return 2

    task = tasks.get(submission.task_id)
    if task is None:
        available = ", ".join(f"`{t}`" for t in sorted(tasks)) or "none"
        print(f"Unknown task `{submission.task_id}`. Available: {available}", file=sys.stderr)
        return 2

    score = grade(task, submission, use_judge=not args.no_judge)
    report = format_report(score)

    entries = record(DATA_FILE, score)
    write_svg(SVG_FILE, entries)

    if args.report:
        Path(args.report).write_text(report, encoding="utf-8")
    print(report)
    return 0


def _cmd_tasks(_: argparse.Namespace) -> int:
    for task in load_tasks(TASKS_DIR).values():
        checks = len(task.checks)
        print(f"{task.id:<20} d{task.difficulty}  {checks} checks  {task.title}")
    return 0


def _cmd_render(_: argparse.Namespace) -> int:
    from .leaderboard import load

    write_svg(SVG_FILE, load(DATA_FILE))
    print(f"wrote {SVG_FILE}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="eval-arena")
    sub = parser.add_subparsers(dest="command", required=True)

    grade_cmd = sub.add_parser("grade", help="grade a submission from an issue body")
    grade_cmd.add_argument("issue_body", help="path to a file containing the issue body")
    grade_cmd.add_argument("--author", required=True)
    grade_cmd.add_argument("--report", help="write the markdown report here")
    grade_cmd.add_argument("--no-judge", action="store_true")
    grade_cmd.set_defaults(func=_cmd_grade)

    sub.add_parser("tasks", help="list tasks").set_defaults(func=_cmd_tasks)
    sub.add_parser("render", help="regenerate the leaderboard SVG").set_defaults(func=_cmd_render)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
