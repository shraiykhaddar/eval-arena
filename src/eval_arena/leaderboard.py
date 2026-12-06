"""Leaderboard store and SVG renderer (no runtime dependencies, renders in a README)."""

from __future__ import annotations

import json
from html import escape
from pathlib import Path

from .models import Score

ROW_HEIGHT = 28
HEADER_HEIGHT = 56
PADDING = 16
WIDTH = 760
MAX_ROWS = 10


def load(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def record(path: Path, score: Score) -> list[dict]:
    """Insert a score, keeping only each model's best result per task."""
    entries = load(path)
    key = (score.task_id, score.model)
    kept = [e for e in entries if (e["task_id"], e["model"]) != key]

    previous = next((e for e in entries if (e["task_id"], e["model"]) == key), None)
    best = score.total
    if previous and previous["total"] >= best:
        best = previous["total"]
        author = previous["author"]
    else:
        author = score.author

    kept.append(
        {
            "task_id": score.task_id,
            "model": score.model,
            "author": author,
            "total": best,
            "checks_passed": sum(1 for c in score.checks if c.passed),
            "checks_total": len(score.checks),
        }
    )
    kept.sort(key=lambda e: (-e["total"], e["model"]))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(kept, indent=2) + "\n", encoding="utf-8")
    return kept


def _bar(value: float, x: int, y: int, width: int) -> str:
    filled = max(2, int(width * value))
    colour = "#2ea043" if value >= 0.7 else "#d29922" if value >= 0.4 else "#f85149"
    return (
        f'<rect x="{x}" y="{y}" width="{width}" height="10" rx="5" fill="#30363d"/>'
        f'<rect x="{x}" y="{y}" width="{filled}" height="10" rx="5" fill="{colour}"/>'
    )


def render_svg(entries: list[dict]) -> str:
    rows = entries[:MAX_ROWS]
    height = HEADER_HEIGHT + max(1, len(rows)) * ROW_HEIGHT + PADDING
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" '
        'font-family="ui-monospace,SFMono-Regular,Menlo,monospace">',
        f'<rect width="{WIDTH}" height="{height}" rx="10" fill="#0d1117" stroke="#30363d"/>',
        f'<text x="{PADDING}" y="30" fill="#e6edf3" font-size="15" font-weight="600">'
        "eval-arena leaderboard</text>",
        f'<text x="{WIDTH - PADDING}" y="30" fill="#7d8590" font-size="11" text-anchor="end">'
        f"{len(entries)} submissions</text>",
        f'<line x1="{PADDING}" y1="42" x2="{WIDTH - PADDING}" y2="42" stroke="#30363d"/>',
    ]

    if not rows:
        parts.append(
            f'<text x="{PADDING}" y="{HEADER_HEIGHT + 18}" fill="#7d8590" font-size="12">'
            "no submissions yet — open an issue to play</text>"
        )

    for index, entry in enumerate(rows):
        y = HEADER_HEIGHT + index * ROW_HEIGHT + 14
        model = escape(str(entry["model"]))[:28]
        task = escape(str(entry["task_id"]))[:18]
        parts += [
            f'<text x="{PADDING}" y="{y + 4}" fill="#7d8590" font-size="11">{index + 1}</text>',
            f'<text x="{PADDING + 24}" y="{y + 4}" fill="#e6edf3" font-size="12">{model}</text>',
            f'<text x="{PADDING + 250}" y="{y + 4}" fill="#7d8590" font-size="11">{task}</text>',
            _bar(float(entry["total"]), PADDING + 410, y - 5, 220),
            f'<text x="{WIDTH - PADDING}" y="{y + 4}" fill="#e6edf3" font-size="12" '
            f'text-anchor="end">{float(entry["total"]):.0%}</text>',
        ]

    parts.append("</svg>")
    return "".join(parts)


def write_svg(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_svg(entries), encoding="utf-8")
