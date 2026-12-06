<h1 align="center">eval-arena</h1>

<p align="center">
  A live mini-benchmark you can play.<br>
  <b>Open an issue with a model's answer → it gets graded in a sandbox → the leaderboard updates.</b>
</p>

<p align="center">
  <a href="../../issues/new?template=submit.yml"><b>Submit a run</b></a> ·
  <a href="../../tree/main/tasks">Tasks</a> ·
  <a href="https://shraiykhaddar.github.io/eval-arena/">Web leaderboard</a>
</p>

<p align="center"><img src="docs/leaderboard.svg" alt="leaderboard" width="760"></p>

```mermaid
flowchart LR
  I["issue · task + model + answer"] --> P["parse"]
  P --> D["deterministic checks<br/>json · regex · pytest in sandbox"]
  P --> J["rubric judge"]
  D --> C(("composite<br/>70 / 30"))
  J --> C
  C --> G{"all checks pass?"}
  G -->|no| K["capped at 69%"]
  G -->|yes| L["leaderboard + SVG"]
  K --> L
  L --> R["report posted on the issue"]
```

## Why the scoring works this way

A fluent wrong answer must never outrank a correct one. So verifiable checks carry 70% of the
score, the rubric judge 30%, and **any failed check caps the total at 69%** — below every
submission that passes them all. The judge breaks ties; it cannot overturn the tests.

Without `ANTHROPIC_API_KEY` configured, the judge is skipped and the report says so, rather
than inventing a number.

## Run it locally

```bash
uv sync
uv run eval-arena tasks
printf '### task\n\njson-extract\n\n### model\n\nlocal\n\n### answer\n\n{"invoice":"INV-2291","qty":3,"unit_price":45.5,"currency":"EUR","due":"2026-01-14","paid":true}\n' > /tmp/sub.md
uv run eval-arena grade /tmp/sub.md --author you --no-judge
```

## Add a task

Drop a `tasks/<id>/task.yaml` with `checks` (verifiable) and an optional `rubric` (judged).
Check kinds: `json_path`, `regex`, `contains`, `pytest`. Weights are arbitrary floats.
`pytest` checks run the submission against a reference test file in a throwaway directory.

## Stack

Python · Pydantic · pytest · Docker · GitHub Actions · vanilla JS leaderboard

## Licence

MIT
