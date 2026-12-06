"""Rubric judge.

The judge is optional and pluggable. With no API key configured the grader runs
on deterministic checks alone and says so, rather than inventing a score.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from .models import CriterionResult, RubricCriterion, Task

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
MODEL = os.environ.get("ARENA_JUDGE_MODEL", "claude-sonnet-4-5")
TIMEOUT_SECONDS = 60


class JudgeUnavailableError(RuntimeError):
    """Raised when no judge backend is configured."""


def is_available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def _build_prompt(task: Task, answer: str) -> str:
    criteria = "\n".join(
        f"- {c.name} (weight {c.weight}): {c.guidance}" for c in task.rubric
    )
    return (
        "You are grading one submission against a fixed rubric.\n"
        "Score each criterion from 0.0 to 1.0. Be strict and consistent.\n"
        "A fluent answer that is wrong scores 0 on correctness.\n\n"
        f"## Task\n{task.prompt}\n\n"
        f"## Rubric\n{criteria}\n\n"
        f"## Submission\n{answer}\n\n"
        "Reply with JSON only, no prose: "
        '{"scores": {"<criterion name>": <float 0-1>}}'
    )


def _call_anthropic(prompt: str, api_key: str) -> str:
    payload = json.dumps(
        {
            "model": MODEL,
            "max_tokens": 1024,
            "messages": [{"role": "user", "content": prompt}],
        }
    ).encode()
    request = urllib.request.Request(
        ANTHROPIC_URL,
        data=payload,
        headers={
            "content-type": "application/json",
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        body = json.loads(response.read())
    return "".join(block.get("text", "") for block in body.get("content", []))


def _parse_scores(raw: str, rubric: list[RubricCriterion]) -> list[CriterionResult]:
    start, end = raw.find("{"), raw.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("judge did not return JSON")
    scores = json.loads(raw[start : end + 1]).get("scores", {})

    results = []
    for criterion in rubric:
        value = scores.get(criterion.name, 0.0)
        try:
            clamped = min(1.0, max(0.0, float(value)))
        except (TypeError, ValueError):
            clamped = 0.0
        results.append(
            CriterionResult(
                name=criterion.name,
                weight=criterion.weight,
                score=clamped,
                process_only=criterion.process_only,
            )
        )
    return results


def judge(task: Task, answer: str) -> list[CriterionResult]:
    """Grade `answer` against the task rubric. Raises if no backend is configured."""
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise JudgeUnavailableError("ANTHROPIC_API_KEY is not set")
    if not task.rubric:
        return []
    try:
        raw = _call_anthropic(_build_prompt(task, answer), api_key)
    except (urllib.error.URLError, TimeoutError) as exc:
        raise JudgeUnavailableError(f"judge backend unreachable: {exc}") from exc
    return _parse_scores(raw, task.rubric)
