"""Storage access: processing_state_db.py"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Iterable, Sequence

from .schema_core import SCHEMA_VERSION, ArticleRow, ChunkRow, utc_now

# ---------------------------------------------------------------------------


def load_processing_state(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    rows = conn.execute("SELECT * FROM processing_state").fetchall()
    return {
        row["path"]: {
            "content_hash": row["content_hash"],
            "stages_completed": json.loads(row["stages_completed"]),
            "schema_version": row["schema_version"],
            "model_version": row["model_version"],
            "processing_version": row["processing_version"],
            "updated_at": row["updated_at"],
        }
        for row in rows
    }


def record_processing_state(
    conn: sqlite3.Connection,
    path: str,
    content_hash: str,
    stages_completed: Sequence[str],
    model_version: str,
    processing_version: str,
) -> None:
    conn.execute(
        """
        INSERT INTO processing_state (
            path, content_hash, stages_completed, schema_version,
            model_version, processing_version, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(path) DO UPDATE SET
            content_hash = excluded.content_hash,
            stages_completed = excluded.stages_completed,
            schema_version = excluded.schema_version,
            model_version = excluded.model_version,
            processing_version = excluded.processing_version,
            updated_at = excluded.updated_at
        """,
        (
            path,
            content_hash,
            json.dumps(list(stages_completed)),
            SCHEMA_VERSION,
            model_version,
            processing_version,
            utc_now(),
        ),
    )
    conn.commit()


def append_processing_stages(
    conn: sqlite3.Connection,
    paths: Sequence[str],
    stages: Sequence[str],
    content_hashes: dict[str, str],
    model_version: str,
    processing_version: str,
) -> None:
    """Merge global pipeline stages (5–7) into per-article processing_state."""
    state = load_processing_state(conn)
    for path in paths:
        prior = state.get(path, {})
        completed = list(prior.get("stages_completed", []))
        for stage in stages:
            if stage not in completed:
                completed.append(stage)
        completed.sort(key=int)
        content_hash = content_hashes.get(path, prior.get("content_hash", ""))
        conn.execute(
            """
            INSERT INTO processing_state (
                path, content_hash, stages_completed, schema_version,
                model_version, processing_version, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(path) DO UPDATE SET
                content_hash = excluded.content_hash,
                stages_completed = excluded.stages_completed,
                schema_version = excluded.schema_version,
                model_version = excluded.model_version,
                processing_version = excluded.processing_version,
                updated_at = excluded.updated_at
            """,
            (
                path,
                content_hash,
                json.dumps(completed),
                SCHEMA_VERSION,
                model_version,
                processing_version,
                utc_now(),
            ),
        )
