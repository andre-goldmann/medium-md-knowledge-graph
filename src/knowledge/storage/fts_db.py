from __future__ import annotations

import json
import sqlite3
from typing import Any

def populate_fts(conn: sqlite3.Connection) -> None:
    """Rebuild the FTS5 index tables from the committed relational rows."""
    conn.execute("DELETE FROM articles_fts")
    for row in conn.execute("SELECT id, title, path FROM articles ORDER BY path"):
        conn.execute(
            "INSERT INTO articles_fts(rowid, title, path) VALUES (?, ?, ?)",
            (row["id"], row["title"], row["path"]),
        )
    conn.execute("DELETE FROM chunks_fts")
    for row in conn.execute("SELECT id, heading_path, text FROM chunks ORDER BY id"):
        conn.execute(
            "INSERT INTO chunks_fts(rowid, heading_path, text) VALUES (?, ?, ?)",
            (row["id"], row["heading_path"], row["text"]),
        )
    conn.execute("DELETE FROM concepts_fts")
    for row in conn.execute(
        "SELECT c.id, c.name, group_concat(a.alias, ' ') AS aliases "
        "FROM concepts c LEFT JOIN concept_aliases a ON a.concept_id = c.id "
        "GROUP BY c.id ORDER BY c.name"
    ):
        conn.execute(
            "INSERT INTO concepts_fts(rowid, name, aliases) VALUES (?, ?, ?)",
            (row["id"], row["name"], row["aliases"] or ""),
        )
    conn.commit()


def _fts_query_term(query: str) -> str:
    """Quote a user query for FTS5 MATCH (basic token OR chain)."""
    tokens = [part for part in query.strip().split() if part]
    if not tokens:
        return '""'
    return " OR ".join(f'"{token.replace(chr(34), "")}"' for token in tokens)


def search_articles_fts(
    conn: sqlite3.Connection, query: str, *, limit: int = 20
) -> list[dict[str, Any]]:
    term = _fts_query_term(query)
    rows = conn.execute(
        """
        SELECT a.id, a.path, a.title, bm25(articles_fts) AS rank
        FROM articles_fts
        JOIN articles a ON a.id = articles_fts.rowid
        WHERE articles_fts MATCH ?
        ORDER BY rank
        LIMIT ?
        """,
        (term, limit),
    ).fetchall()
    return [
        {"id": int(row["id"]), "path": row["path"], "title": row["title"], "rank": row["rank"]}
        for row in rows
    ]


def search_chunks_fts(
    conn: sqlite3.Connection, query: str, *, limit: int = 20
) -> list[dict[str, Any]]:
    term = _fts_query_term(query)
    rows = conn.execute(
        """
        SELECT c.id, c.article_id, a.path AS article_path, c.heading_path, c.text,
               bm25(chunks_fts) AS rank
        FROM chunks_fts
        JOIN chunks c ON c.id = chunks_fts.rowid
        JOIN articles a ON a.id = c.article_id
        WHERE chunks_fts MATCH ?
        ORDER BY rank
        LIMIT ?
        """,
        (term, limit),
    ).fetchall()
    return [
        {
            "chunk_id": int(row["id"]),
            "article_id": int(row["article_id"]),
            "article_path": row["article_path"],
            "heading_path": row["heading_path"],
            "text": row["text"],
            "rank": row["rank"],
        }
        for row in rows
    ]


def search_concepts_fts(
    conn: sqlite3.Connection, query: str, *, limit: int = 20
) -> list[dict[str, Any]]:
    term = _fts_query_term(query)
    rows = conn.execute(
        """
        SELECT c.id, c.name, c.category, c.status, bm25(concepts_fts) AS rank
        FROM concepts_fts
        JOIN concepts c ON c.id = concepts_fts.rowid
        WHERE concepts_fts MATCH ?
        ORDER BY rank
        LIMIT ?
        """,
        (term, limit),
    ).fetchall()
    return [
        {
            "id": int(row["id"]),
            "name": row["name"],
            "category": row["category"],
            "status": row["status"],
            "rank": row["rank"],
        }
        for row in rows
    ]


def fts_search_all(
    conn: sqlite3.Connection, query: str, *, limit_per_kind: int = 10
) -> dict[str, list[dict[str, Any]]]:
    """Entry-point search across articles, chunks, and concepts."""
    return {
        "articles": search_articles_fts(conn, query, limit=limit_per_kind),
        "chunks": search_chunks_fts(conn, query, limit=limit_per_kind),
        "concepts": search_concepts_fts(conn, query, limit=limit_per_kind),
    }


