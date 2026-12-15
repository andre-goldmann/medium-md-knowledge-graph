"""Storage access: concepts_db.py"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Iterable, Sequence

from .records import ConceptStatus, ExtractionMethod
from .schema_core import SCHEMA_VERSION, ArticleRow, ChunkRow, utc_now

# ---------------------------------------------------------------------------


def upsert_concept(
    conn: sqlite3.Connection,
    name: str,
    category: str,
    status: ConceptStatus | str,
    aliases: Sequence[str] = (),
) -> int:
    """Insert a concept without clobbering an existing approved entry."""
    conn.execute(
        """
        INSERT INTO concepts (name, category, status, created_at)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(name) DO UPDATE SET
            category = excluded.category,
            status = excluded.status
        WHERE concepts.status != 'approved'
        """,
        (name, category, status, utc_now()),
    )
    row = conn.execute("SELECT id FROM concepts WHERE name = ?", (name,)).fetchone()
    concept_id = int(row["id"])
    for alias in aliases:
        conn.execute(
            """
            INSERT INTO concept_aliases (concept_id, alias) VALUES (?, ?)
            ON CONFLICT(alias) DO NOTHING
            """,
            (concept_id, alias),
        )
    conn.commit()
    return concept_id


def ensure_vocabulary(conn: sqlite3.Connection, vocabulary: Iterable[Any]) -> dict[str, int]:
    """Store the controlled vocabulary as approved concepts with aliases."""
    ids: dict[str, int] = {}
    for spec in vocabulary:
        ids[spec.name] = upsert_concept(
            conn, spec.name, spec.category, ConceptStatus.APPROVED, spec.aliases
        )
    return ids


def add_chunk_mention(
    conn: sqlite3.Connection,
    chunk_id: int,
    concept_id: int,
    frequency: int,
    method: ExtractionMethod | str,
    processing_version: str,
) -> None:
    conn.execute(
        """
        INSERT INTO chunk_concepts (chunk_id, concept_id, frequency, method, processing_version)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(chunk_id, concept_id, method) DO UPDATE SET
            frequency = excluded.frequency,
            processing_version = excluded.processing_version
        """,
        (chunk_id, concept_id, frequency, method, processing_version),
    )


def add_article_mention(
    conn: sqlite3.Connection,
    article_id: int,
    concept_id: int,
    method: ExtractionMethod | str,
    processing_version: str,
) -> None:
    conn.execute(
        """
        INSERT INTO article_concepts (article_id, concept_id, method, processing_version)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(article_id, concept_id, method) DO NOTHING
        """,
        (article_id, concept_id, method, processing_version),
    )


def replace_article_mentions(
    conn: sqlite3.Connection,
    article_id: int,
    mentions: Iterable[tuple[int, ExtractionMethod | str]],
    processing_version: str,
) -> None:
    """Reset and store the article-level mentions (e.g. frontmatter tags)."""
    conn.execute("DELETE FROM article_concepts WHERE article_id = ?", (article_id,))
    for concept_id, method in mentions:
        add_article_mention(conn, article_id, concept_id, method, processing_version)
    conn.commit()


def approved_concepts_by_article(conn: sqlite3.Connection) -> dict[int, set[str]]:
    """Approved concept names per article from chunk and article level mentions."""
    rows = conn.execute(
        """
        SELECT ch.article_id AS article_id, c.name AS name
        FROM chunk_concepts cc
        JOIN chunks ch ON ch.id = cc.chunk_id
        JOIN concepts c ON c.id = cc.concept_id
        WHERE c.status = 'approved'
        UNION
        SELECT ac.article_id AS article_id, c.name AS name
        FROM article_concepts ac
        JOIN concepts c ON c.id = ac.concept_id
        WHERE c.status = 'approved'
        """
    ).fetchall()
    result: dict[int, set[str]] = {}
    for row in rows:
        result.setdefault(int(row["article_id"]), set()).add(row["name"])
    return result


def clear_concept_mentions_for_article(conn: sqlite3.Connection, article_id: int) -> None:
    """Drop derived mentions of an article before re-extraction."""
    conn.execute(
        """
        DELETE FROM chunk_concepts
        WHERE chunk_id IN (SELECT id FROM chunks WHERE article_id = ?)
        """,
        (article_id,),
    )
    conn.execute("DELETE FROM article_concepts WHERE article_id = ?", (article_id,))
    conn.commit()


# ---------------------------------------------------------------------------
