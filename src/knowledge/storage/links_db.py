"""Storage access: links_db.py"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Iterable, Sequence

from .records import LinkRecord
from .schema_core import utc_now

# ---------------------------------------------------------------------------


def replace_article_links(
    conn: sqlite3.Connection,
    article_id: int,
    links: Iterable[LinkRecord | dict[str, Any]],
    processing_version: str,
) -> None:
    conn.execute("DELETE FROM article_links WHERE article_id = ?", (article_id,))
    for link in links:
        if isinstance(link, LinkRecord):
            payload = link
            conn.execute(
                """
                INSERT INTO article_links (
                    article_id, link_type, target, label, source_heading_path,
                    resolved, target_article_id, target_article_path,
                    extraction_method, processing_version
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(article_id, link_type, target, label) DO NOTHING
                """,
                (
                    article_id,
                    payload.link_type,
                    payload.target,
                    payload.label,
                    payload.source_heading_path,
                    1 if payload.target_article_id else 0,
                    payload.target_article_id,
                    payload.target_article_path,
                    payload.extraction_method,
                    processing_version,
                ),
            )
            continue
        conn.execute(
            """
            INSERT INTO article_links (
                article_id, link_type, target, label, source_heading_path,
                resolved, target_article_id, target_article_path,
                extraction_method, processing_version
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(article_id, link_type, target, label) DO NOTHING
            """,
            (
                article_id,
                link["link_type"],
                link["target"],
                link.get("label", ""),
                link.get("source_heading_path", ""),
                1 if link.get("target_article_id") else 0,
                link.get("target_article_id"),
                link.get("target_article_path"),
                link["extraction_method"],
                processing_version,
            ),
        )
    conn.commit()


def resolved_internal_links(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        """
        SELECT article_id, target_article_id, link_type, target, label
        FROM article_links
        WHERE resolved = 1 AND target_article_id IS NOT NULL
        ORDER BY article_links.id
        """
    ).fetchall()


def refresh_article_link_resolutions(
    conn: sqlite3.Connection,
    path_to_id: dict[str, int],
) -> int:
    """Un-resolve stored article_links whose target path no longer exists, and
    repair rows whose target path exists again but whose resolved id was nulled
    by the FK's ON DELETE SET NULL when the target article was removed.

    Rows already matching stay untouched.
    """
    stored_paths = {
        row["target_article_path"]
        for row in conn.execute(
            "SELECT DISTINCT target_article_path FROM article_links"
            " WHERE target_article_path IS NOT NULL"
        )
    }
    updated = 0
    for path in sorted(stored_paths):
        target_id = path_to_id.get(path)
        if target_id is not None:
            cursor = conn.execute(
                """
                UPDATE article_links
                SET resolved = 1, target_article_id = ?
                WHERE target_article_path = ?
                  AND (target_article_id IS NULL OR target_article_id != ?)
                """,
                (target_id, path, target_id),
            )
            updated += cursor.rowcount
            continue
        cursor = conn.execute(
            """
            UPDATE article_links
            SET resolved = 0, target_article_id = NULL
            WHERE target_article_path = ? AND NOT (resolved = 0 AND target_article_id IS NULL)
            """,
            (path,),
        )
        updated += cursor.rowcount
    conn.commit()
    return updated


def unresolved_internal_links(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    """Internal reference rows stored unresolved (target article absent then)."""
    return conn.execute(
        """
        SELECT l.id, l.target, a.path AS source_path
        FROM article_links l
        JOIN articles a ON a.id = l.article_id
        WHERE l.resolved = 0 AND l.link_type IN ('markdown_link', 'wiki_link')
        ORDER BY l.id
        """
    ).fetchall()


def resolve_article_links(
    conn: sqlite3.Connection,
    resolutions: Sequence[tuple[int, int, str]],
) -> int:
    """Apply (link_id, target_article_id, target_article_path) re-resolutions."""
    if not resolutions:
        return 0
    cursor = conn.executemany(
        """
        UPDATE article_links
        SET resolved = 1, target_article_id = ?, target_article_path = ?
        WHERE id = ?
        """,
        [(article_id, path, link_id) for link_id, article_id, path in resolutions],
    )
    conn.commit()
    return cursor.rowcount


# ---------------------------------------------------------------------------
