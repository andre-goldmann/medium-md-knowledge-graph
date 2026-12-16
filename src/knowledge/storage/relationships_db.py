"""Storage access: relationships_db.py"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Iterable, Sequence

from .schema_core import SCHEMA_VERSION, ArticleRow, ChunkRow, utc_now

# ---------------------------------------------------------------------------


def replace_chunk_similarities(
    conn: sqlite3.Connection,
    rows: Iterable[tuple[int, int, float]],
    model_version: str,
    processing_version: str,
) -> None:
    conn.execute("DELETE FROM chunk_similarities")
    conn.executemany(
        """
        INSERT INTO chunk_similarities
            (source_chunk_id, target_chunk_id, similarity, model_version, processing_version)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            (source, target, score, model_version, processing_version)
            for source, target, score in rows
        ],
    )
    conn.commit()


def replace_article_relationships(
    conn: sqlite3.Connection,
    records: Iterable[Any],
) -> None:
    conn.execute("DELETE FROM article_relationships")
    for record in records:
        conn.execute(
            """
            INSERT INTO article_relationships (
                source_id, target_id, relationship_type, score,
                evidence, extraction_method, processing_version
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_id, target_id, relationship_type) DO NOTHING
            """,
            (
                record.source_id,
                record.target_id,
                record.relationship_type,
                record.score,
                json.dumps(record.evidence, sort_keys=True),
                record.extraction_method,
                record.processing_version,
            ),
        )
    conn.commit()


def list_relationships(
    conn: sqlite3.Connection,
    relationship_type: str | None = None,
) -> list[dict[str, Any]]:
    sql = "SELECT * FROM article_relationships"
    params: tuple = ()
    if relationship_type:
        sql += " WHERE relationship_type = ?"
        params = (relationship_type,)
    sql += " ORDER BY score DESC, source_id, target_id"
    return [
        {
            "source_id": row["source_id"],
            "target_id": row["target_id"],
            "relationship_type": row["relationship_type"],
            "score": row["score"],
            "evidence": json.loads(row["evidence"]),
            "extraction_method": row["extraction_method"],
            "processing_version": row["processing_version"],
        }
        for row in conn.execute(sql, params).fetchall()
    ]


def concept_article_degrees(conn: sqlite3.Connection) -> dict[int, int]:
    rows = conn.execute(
        """
        SELECT concept_id, COUNT(DISTINCT article_id) AS degree
        FROM (
            SELECT cc.concept_id, ch.article_id
            FROM chunk_concepts cc
            JOIN chunks ch ON ch.id = cc.chunk_id
            JOIN concepts c ON c.id = cc.concept_id
            WHERE c.status = 'approved'
            UNION
            SELECT ac.concept_id, ac.article_id
            FROM article_concepts ac
            JOIN concepts c ON c.id = ac.concept_id
            WHERE c.status = 'approved'
        )
        GROUP BY concept_id
        """
    ).fetchall()
    return {int(row["concept_id"]): int(row["degree"]) for row in rows}


def relationships_between(
    conn: sqlite3.Connection, source_id: int, target_id: int
) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT * FROM article_relationships
        WHERE source_id = ? AND target_id = ?
        ORDER BY score DESC
        """,
        (source_id, target_id),
    ).fetchall()
    rows += conn.execute(
        """
        SELECT * FROM article_relationships
        WHERE source_id = ? AND target_id = ?
        ORDER BY score DESC
        """,
        (target_id, source_id),
    ).fetchall()
    return [
        {
            "source_id": int(row["source_id"]),
            "target_id": int(row["target_id"]),
            "relationship_type": row["relationship_type"],
            "score": row["score"],
            "evidence": json.loads(row["evidence"]),
            "extraction_method": row["extraction_method"],
            "processing_version": row["processing_version"],
        }
        for row in rows
    ]


def related_articles(
    conn: sqlite3.Connection, article_id: int, *, limit: int = 20
) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT ar.*, a.path AS target_path, a.title AS target_title
        FROM article_relationships ar
        JOIN articles a ON a.id = ar.target_id
        WHERE ar.source_id = ? AND ar.relationship_type = 'RELATED_TO'
        ORDER BY ar.score DESC, a.path
        LIMIT ?
        """,
        (article_id, limit),
    ).fetchall()
    return [
        {
            "target_id": int(row["target_id"]),
            "target_path": row["target_path"],
            "target_title": row["target_title"],
            "score": row["score"],
            "evidence": json.loads(row["evidence"]),
        }
        for row in rows
    ]


def replace_pair_diagnostics(
    conn: sqlite3.Connection,
    diagnostics: Sequence[dict[str, Any]],
) -> None:
    """Reset and store per-pair calibration diagnostics (source_id < target_id)."""
    conn.execute("DELETE FROM pair_diagnostics")
    for diag in diagnostics:
        conn.execute(
            """
            INSERT INTO pair_diagnostics
                (source_id, target_id, semantic_score, idf_weighted_jaccard,
                 specific_shared, generic_shared, specific_idf_sum, fired_rules)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source_id, target_id) DO UPDATE SET
                semantic_score = excluded.semantic_score,
                idf_weighted_jaccard = excluded.idf_weighted_jaccard,
                specific_shared = excluded.specific_shared,
                generic_shared = excluded.generic_shared,
                specific_idf_sum = excluded.specific_idf_sum,
                fired_rules = excluded.fired_rules
            """,
            (
                diag["source_id"],
                diag["target_id"],
                diag["semantic_score"],
                diag["idf_weighted_jaccard"],
                json.dumps(diag["specific_shared"]),
                json.dumps(diag["generic_shared"]),
                diag["specific_idf_sum"],
                json.dumps(diag["fired_rules"]),
            ),
        )


def load_pair_diagnostics(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT pd.*, a.path AS source_path, b.path AS target_path
        FROM pair_diagnostics pd
        JOIN articles a ON a.id = pd.source_id
        JOIN articles b ON b.id = pd.target_id
        ORDER BY pd.source_id, pd.target_id
        """
    ).fetchall()
    return [
        {
            "source_id": int(row["source_id"]),
            "target_id": int(row["target_id"]),
            "source_path": row["source_path"],
            "target_path": row["target_path"],
            "semantic_score": row["semantic_score"],
            "idf_weighted_jaccard": row["idf_weighted_jaccard"],
            "specific_shared": json.loads(row["specific_shared"]),
            "generic_shared": json.loads(row["generic_shared"]),
            "specific_idf_sum": row["specific_idf_sum"],
            "fired_rules": json.loads(row["fired_rules"]),
        }
        for row in rows
    ]
