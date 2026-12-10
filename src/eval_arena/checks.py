"""Deterministic verifiers. Every function here is model-free and reproducible."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .models import Check, CheckKind, CheckResult

PYTEST_TIMEOUT_SECONDS = 30
CARGO_TIMEOUT_SECONDS = 900
RUST_IMAGE = "eval-arena-rust:latest"


def _run_regex(check: Check, answer: str) -> bool:
    if not check.pattern:
        return False
    return re.search(check.pattern, answer, re.MULTILINE | re.DOTALL) is not None


def _run_contains(check: Check, answer: str) -> bool:
    if check.expected is None:
        return False
    return check.expected in answer


def _run_json_path(check: Check, answer: str) -> bool:
    """Parse the answer as JSON and compare a dotted path against `expected`."""
    if not check.path:
        return False
    try:
        data = json.loads(_strip_code_fence(answer))
    except (json.JSONDecodeError, TypeError):
        return False

    cursor = data
    for part in check.path.split("."):
        if isinstance(cursor, list):
            try:
                cursor = cursor[int(part)]
            except (ValueError, IndexError):
                return False
        elif isinstance(cursor, dict):
            if part not in cursor:
                return False
            cursor = cursor[part]
        else:
            return False

    if check.expected is None:
        return True
    return str(cursor) == check.expected


def _run_pytest(check: Check, answer: str) -> bool:
    """Write the answer to a module and run the task's test file against it."""
    if not check.path:
        return False
    test_file = Path(check.path)
    if not test_file.is_file():
        return False

    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        (workdir / "solution.py").write_text(_strip_code_fence(answer), encoding="utf-8")
        (workdir / "test_solution.py").write_text(test_file.read_text(encoding="utf-8"), "utf-8")
        try:
            proc = subprocess.run(
                ["python", "-m", "pytest", "-q", "test_solution.py"],
                cwd=workdir,
                capture_output=True,
                timeout=PYTEST_TIMEOUT_SECONDS,
                check=False,
            )
        except (subprocess.TimeoutExpired, OSError):
            return False
        return proc.returncode == 0


def _run_cargo(check: Check, answer: str) -> bool:
    """Run a cargo command against the submission inside a disposable container.

    `check.path` is a crate skeleton (Cargo.toml plus tests); the submission is
    written to src/lib.rs. Nothing executes on the host.
    """
    if not check.path or not check.expected:
        return False
    skeleton = Path(check.path)
    if not skeleton.is_dir() or shutil.which("docker") is None:
        return False

    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp) / "crate"
        shutil.copytree(skeleton, workdir)
        src = workdir / "src"
        src.mkdir(exist_ok=True)
        (src / "lib.rs").write_text(_strip_code_fence(answer), encoding="utf-8")
        try:
            proc = subprocess.run(
                [
                    "docker", "run", "--rm",
                    "--network", "none",
                    "--memory", "2g",
                    "--pids-limit", "256",
                    "-v", f"{workdir}:/work",
                    "-w", "/work",
                    RUST_IMAGE,
                    check.expected,
                ],
                capture_output=True,
                timeout=CARGO_TIMEOUT_SECONDS,
                check=False,
            )
        except (subprocess.TimeoutExpired, OSError):
            return False
        return proc.returncode == 0


def _strip_code_fence(text: str) -> str:
    """Pull the first fenced code block out of a model answer, if present."""
    match = re.search(r"```(?:[a-zA-Z0-9_+-]*)\n(.*?)```", text, re.DOTALL)
    return match.group(1) if match else text.strip()


_RUNNERS = {
    CheckKind.REGEX: _run_regex,
    CheckKind.CONTAINS: _run_contains,
    CheckKind.JSON_PATH: _run_json_path,
    CheckKind.PYTEST: _run_pytest,
    CheckKind.CARGO: _run_cargo,
}


def run_check(check: Check, answer: str) -> CheckResult:
    passed = _RUNNERS[check.kind](check, answer)
    if check.negate:
        passed = not passed
    return CheckResult(
        description=check.description or f"{check.kind.value} check",
        weight=check.weight,
        passed=passed,
    )


def run_checks(checks: list[Check], answer: str) -> list[CheckResult]:
    return [run_check(c, answer) for c in checks]
