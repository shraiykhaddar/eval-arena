"""Core data model: tasks, submissions and scores."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field, field_validator


class CheckKind(StrEnum):
    REGEX = "regex"
    CONTAINS = "contains"
    JSON_PATH = "json_path"
    PYTEST = "pytest"
    CARGO = "cargo"


class Check(BaseModel):
    """A deterministic, verifiable check. No model in the loop."""

    kind: CheckKind
    weight: float = Field(default=1.0, gt=0)
    pattern: str | None = None
    path: str | None = None
    expected: str | None = None
    negate: bool = False
    description: str = ""


class RubricCriterion(BaseModel):
    """One dimension a judge scores, 0..1, multiplied by its weight."""

    name: str
    weight: float = Field(gt=0)
    guidance: str
    process_only: bool = False


class Task(BaseModel):
    """A single arena task."""

    id: str
    title: str
    difficulty: int = Field(ge=1, le=5)
    prompt: str
    checks: list[Check] = Field(default_factory=list)
    rubric: list[RubricCriterion] = Field(default_factory=list)

    @field_validator("id")
    @classmethod
    def _slug(cls, v: str) -> str:
        if not v.replace("-", "").isalnum():
            raise ValueError("task id must be alphanumeric with dashes")
        return v

    @property
    def has_verifiable_checks(self) -> bool:
        return bool(self.checks)


class Submission(BaseModel):
    """What a participant submits, parsed out of a GitHub issue."""

    task_id: str
    model: str
    author: str
    answer: str


class CheckResult(BaseModel):
    description: str
    weight: float
    passed: bool


class CriterionResult(BaseModel):
    name: str
    weight: float
    score: float = Field(ge=0, le=1)
    process_only: bool = False


class Score(BaseModel):
    """Composite result. Verifiable checks dominate; the judge breaks ties."""

    task_id: str
    model: str
    author: str
    checks: list[CheckResult] = Field(default_factory=list)
    criteria: list[CriterionResult] = Field(default_factory=list)
    judge_available: bool = False

    @property
    def check_score(self) -> float:
        if not self.checks:
            return 0.0
        total = sum(c.weight for c in self.checks)
        earned = sum(c.weight for c in self.checks if c.passed)
        return earned / total

    @property
    def solution_score(self) -> float:
        graded = [c for c in self.criteria if not c.process_only]
        if not graded:
            return 0.0
        total = sum(c.weight for c in graded)
        return sum(c.weight * c.score for c in graded) / total

    @property
    def process_score(self) -> float:
        graded = [c for c in self.criteria if c.process_only]
        if not graded:
            return 0.0
        total = sum(c.weight for c in graded)
        return sum(c.weight * c.score for c in graded) / total

    @property
    def passed_all_checks(self) -> bool:
        return bool(self.checks) and all(c.passed for c in self.checks)

    @property
    def total(self) -> float:
        """Deterministic checks are 70% of the score, the rubric judge 30%.

        A submission that fails any verifiable check is capped below any
        submission that passes them all, so a persuasive wrong answer cannot
        outrank a correct one.
        """
        if not self.judge_available:
            return round(self.check_score, 4)
        combined = 0.7 * self.check_score + 0.3 * self.solution_score
        if not self.passed_all_checks:
            combined = min(combined, 0.69)
        return round(combined, 4)
