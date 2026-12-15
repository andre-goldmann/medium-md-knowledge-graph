"""Storage access: embedding_cache_db.py"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Iterable, Sequence

from .schema_core import SCHEMA_VERSION, ArticleRow, ChunkRow, utc_now

# ---------------------------------------------------------------------------


def load_cached_vectors(
    conn: sqlite3.Connection,
    model_version: str,
    input_hashes: Sequence[str],
) -> dict[str, bytes]:
    """Fetch cached raw float32 vectors for the requested input hashes."""
    if not input_hashes:
        return {}
    placeholders = ",".join("?" * len(input_hashes))
    rows = conn.execute(
        f"SELECT input_hash, vector FROM embedding_cache "
        f"WHERE model_version = ? AND input_hash IN ({placeholders})",
        (model_version, *input_hashes),
    ).fetchall()
    return {row["input_hash"]: row["vector"] for row in rows}


def store_cached_vectors(
    conn: sqlite3.Connection,
    model_version: str,
    entries: Iterable[tuple[str, int, bytes]],
) -> None:
    conn.executemany(
        """
        INSERT INTO embedding_cache (input_hash, model_version, dim, vector, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(input_hash, model_version) DO NOTHING
        """,
        [
            (input_hash, model_version, dim, vector, utc_now())
            for input_hash, dim, vector in entries
        ],
    )
    conn.commit()


# ---------------------------------------------------------------------------
