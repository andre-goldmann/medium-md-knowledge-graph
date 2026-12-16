"""Storage access: articles_db.py"""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Iterable, Sequence

from .schema_core import ArticleRow, utc_now


def upsert_article(
    conn: sqlite3.Connection,
    path: str,
    content_hash: str,
    title: str = "",
    author: str = "",
    source_url: str = "",
    published_at: str = "",
    tags: Sequence[str] = (),
    reading_time: str = "",
    post_id: str = "",
    email_digest_subject: str = "",
) -> int:
    now = utc_now()
    conn.execute(
        """
        INSERT INTO articles (path, title, author, source_url, published_at, tags,
                              content_hash, reading_time, post_id, email_digest_subject,
                              created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(path) DO UPDATE SET
            title = excluded.title,
            author = excluded.author,
            source_url = excluded.source_url,
            published_at = excluded.published_at,
            tags = excluded.tags,
            content_hash = excluded.content_hash,
            reading_time = excluded.reading_time,
            post_id = excluded.post_id,
            email_digest_subject = excluded.email_digest_subject,
            updated_at = excluded.updated_at
        """,
        (
            path,
            title,
            author,
            source_url,
            published_at,
            json.dumps(list(tags)),
            content_hash,
            reading_time,
            post_id,
            email_digest_subject,
            now,
            now,
        ),
    )
    row = conn.execute("SELECT id FROM articles WHERE path = ?", (path,)).fetchone()
    return int(row["id"])


def get_article_by_path(conn: sqlite3.Connection, path: str) -> ArticleRow | None:
    row = conn.execute("SELECT * FROM articles WHERE path = ?", (path,)).fetchone()
    return _article_from_row(row) if row else None


def list_articles(conn: sqlite3.Connection) -> list[ArticleRow]:
    rows = conn.execute("SELECT * FROM articles ORDER BY path").fetchall()
    return [_article_from_row(row) for row in rows]


def _article_from_row(row: sqlite3.Row) -> ArticleRow:
    return ArticleRow(
        id=int(row["id"]),
        path=row["path"],
        title=row["title"],
        author=row["author"],
        source_url=row["source_url"],
        published_at=row["published_at"],
        tags=json.loads(row["tags"]),
        content_hash=row["content_hash"],
        reading_time=row["reading_time"],
        post_id=row["post_id"],
        email_digest_subject=row["email_digest_subject"],
    )


def delete_articles_not_in(conn: sqlite3.Connection, paths: Iterable[str]) -> int:
    keep = set(paths)
    rows = conn.execute("SELECT id, path FROM articles").fetchall()
    removed = 0
    for row in rows:
        if row["path"] not in keep:
            conn.execute("DELETE FROM processing_state WHERE path = ?", (row["path"],))
            conn.execute("DELETE FROM articles WHERE id = ?", (row["id"],))
            removed += 1
    conn.commit()
    return removed


# ---------------------------------------------------------------------------
