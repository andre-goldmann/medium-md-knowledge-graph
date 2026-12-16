"""The file layout of the idea artifacts.

One successful ideas run writes the report, the Ideas from that run, and the
Idea history as three separate artifacts, plus the Article-brief store and
the idea-run state the next run reads to decide staleness. All five live in
the configured output directory, never in the articles directory.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPORT_NAME = "idea-report.md"
IDEAS_NAME = "ideas.json"
HISTORY_NAME = "idea-history.json"
BRIEFS_NAME = "article-briefs.json"
RUN_STATE_NAME = "idea-run-state.json"

ARTIFACT_NAMES = (
    REPORT_NAME,
    IDEAS_NAME,
    HISTORY_NAME,
    BRIEFS_NAME,
    RUN_STATE_NAME,
)


def report_path(output_dir: Path) -> Path:
    return output_dir / REPORT_NAME


def ideas_path(output_dir: Path) -> Path:
    return output_dir / IDEAS_NAME


def history_path(output_dir: Path) -> Path:
    return output_dir / HISTORY_NAME


def briefs_path(output_dir: Path) -> Path:
    return output_dir / BRIEFS_NAME


def run_state_path(output_dir: Path) -> Path:
    return output_dir / RUN_STATE_NAME


def write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=False) + "\n",
        encoding="utf-8",
    )


def read_json(path: Path) -> Any | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None
