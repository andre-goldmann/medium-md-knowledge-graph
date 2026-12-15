"""Storage access: chunks_db.py"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Iterable, Sequence

from .records import ChunkRecord
from .schema_core import ArticleRow, ChunkRow

# ---------------------------------------------------------------------------


def replace_chunks(
    conn: sqlite3.Connection,
    article_id: int,
    chunks: Iterable[ChunkRecord | dict[str, Any]],
) -> list[ChunkRow]:
    """Replace the chunk rows of an article, returning the stored rows."""
    conn.execute("DELETE FROM chunks WHERE article_id = ?", (article_id,))
    rows = []
    for chunk in chunks:
        if isinstance(chunk, ChunkRecord):
            position, heading_path, text, token_count = (
                chunk.position,
                chunk.heading_path,
                chunk.text,
                chunk.token_count,
            )
        else:
            position = chunk["position"]
            heading_path = chunk["heading_path"]
            text = chunk["text"]
            token_count = chunk["token_count"]
        cursor = conn.execute(
            """
            INSERT INTO chunks (article_id, position, heading_path, text, token_count)
            VALUES (?, ?, ?, ?, ?)
            """,
            (article_id, position, heading_path, text, token_count),
        )
        rows.append(
            ChunkRow(
                id=int(cursor.lastrowid),
                article_id=article_id,
                position=position,
                heading_path=heading_path,
                text=text,
                token_count=token_count,
            )
        )
    conn.commit()
    return rows


def list_chunks_in_canonical_order(conn: sqlite3.Connection) -> list[ChunkRow]:
    """All chunks ordered by (article path, position) — the embedding matrix order."""
    rows = conn.execute(
        """
        SELECT c.id, c.article_id, c.position, c.heading_path, c.text, c.token_count
        FROM chunks c
        JOIN articles a ON a.id = c.article_id
        ORDER BY a.path, c.position
        """
    ).fetchall()
    return [
        ChunkRow(
            id=int(row["id"]),
            article_id=int(row["article_id"]),
            position=int(row["position"]),
            heading_path=row["heading_path"],
            text=row["text"],
            token_count=int(row["token_count"]),
        )
        for row in rows
    ]


def set_embedding_indices(conn: sqlite3.Connection, indices: Sequence[tuple[int, int]]) -> None:
    """Persist (chunk_id, embedding_index) pairs after the matrix rebuild."""
    conn.executemany(
        "UPDATE chunks SET embedding_index = ? WHERE id = ?",
        [(index, chunk_id) for chunk_id, index in indices],
    )
    conn.commit()


def list_chunks_for_article(conn: sqlite3.Connection, article_id: int) -> list[ChunkRow]:
    rows = conn.execute(
        """
        SELECT id, article_id, position, heading_path, text, token_count
        FROM chunks WHERE article_id = ? ORDER BY position
        """,
        (article_id,),
    ).fetchall()
    return [
        ChunkRow(
            id=int(row["id"]),
            article_id=int(row["article_id"]),
            position=int(row["position"]),
            heading_path=row["heading_path"],
            text=row["text"],
            token_count=int(row["token_count"]),
        )
        for row in rows
    ]
