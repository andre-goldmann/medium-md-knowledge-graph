"""SQLite schema, FTS5 tables, and data access helpers.

All SQL lives in this module: schema creation (migration-free CREATE TABLE IF
NOT EXISTS statements), FTS5 population, per-stage row writers, and the
processing_state bookkeeping used for incremental runs.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Sequence

SCHEMA_VERSION = "1"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True)
class ArticleRow:
    id: int
    path: str
    title: str
    author: str
    source_url: str
    published_at: str
    tags: list[str]
    content_hash: str


@dataclass(frozen=True)
class ChunkRow:
    id: int
    article_id: int
    position: int
    heading_path: str
    text: str
    token_count: int


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY,
    path TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL DEFAULT '',
    author TEXT NOT NULL DEFAULT '',
    source_url TEXT NOT NULL DEFAULT '',
    published_at TEXT NOT NULL DEFAULT '',
    tags TEXT NOT NULL DEFAULT '[]',
    content_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chunks (
    id INTEGER PRIMARY KEY,
    article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    heading_path TEXT NOT NULL DEFAULT '',
    text TEXT NOT NULL,
    token_count INTEGER NOT NULL,
    embedding_index INTEGER,
    UNIQUE (article_id, position)
);

CREATE TABLE IF NOT EXISTS concepts (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS concept_aliases (
    id INTEGER PRIMARY KEY,
    concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    alias TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS chunk_concepts (
    id INTEGER PRIMARY KEY,
    chunk_id INTEGER NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
    concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    frequency INTEGER NOT NULL DEFAULT 1,
    method TEXT NOT NULL,
    processing_version TEXT NOT NULL,
    UNIQUE (chunk_id, concept_id, method)
);

CREATE TABLE IF NOT EXISTS article_concepts (
    id INTEGER PRIMARY KEY,
    article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    concept_id INTEGER NOT NULL REFERENCES concepts(id) ON DELETE CASCADE,
    method TEXT NOT NULL,
    processing_version TEXT NOT NULL,
    UNIQUE (article_id, concept_id, method)
);

CREATE TABLE IF NOT EXISTS article_links (
    id INTEGER PRIMARY KEY,
    article_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    link_type TEXT NOT NULL,
    target TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    source_heading_path TEXT NOT NULL DEFAULT '',
    resolved INTEGER NOT NULL DEFAULT 0,
    target_article_id INTEGER REFERENCES articles(id) ON DELETE SET NULL,
    target_article_path TEXT,
    extraction_method TEXT NOT NULL,
    processing_version TEXT NOT NULL,
    UNIQUE (article_id, link_type, target, label)
);

CREATE TABLE IF NOT EXISTS chunk_similarities (
    id INTEGER PRIMARY KEY,
    source_chunk_id INTEGER NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
    target_chunk_id INTEGER NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
    similarity REAL NOT NULL,
    model_version TEXT NOT NULL,
    processing_version TEXT NOT NULL,
    UNIQUE (source_chunk_id, target_chunk_id, model_version)
);

CREATE TABLE IF NOT EXISTS article_relationships (
    id INTEGER PRIMARY KEY,
    source_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    target_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    relationship_type TEXT NOT NULL,
    score REAL NOT NULL,
    evidence TEXT NOT NULL DEFAULT '[]',
    extraction_method TEXT NOT NULL,
    processing_version TEXT NOT NULL,
    UNIQUE (source_id, target_id, relationship_type)
);

CREATE TABLE IF NOT EXISTS processing_state (
    path TEXT PRIMARY KEY,
    content_hash TEXT NOT NULL,
    stages_completed TEXT NOT NULL DEFAULT '[]',
    schema_version TEXT NOT NULL,
    model_version TEXT NOT NULL,
    processing_version TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS embedding_cache (
    input_hash TEXT NOT NULL,
    model_version TEXT NOT NULL,
    dim INTEGER NOT NULL,
    vector BLOB NOT NULL,
    updated_at TEXT NOT NULL,
    PRIMARY KEY (input_hash, model_version)
);

CREATE VIRTUAL TABLE IF NOT EXISTS articles_fts USING fts5(title, path);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(heading_path, text);
CREATE VIRTUAL TABLE IF NOT EXISTS concepts_fts USING fts5(name, aliases);
"""


def connect(db_path: str | Path) -> sqlite3.Connection:
    """Open a connection with foreign keys enabled, creating parent dirs."""
    db_path = Path(db_path)
    if db_path.parent and not db_path.parent.exists():
        db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialize_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    conn.commit()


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


def concept_article_degrees(conn: sqlite3.Connection) -> dict[int, int]:
    """Approved concept mention degree: distinct articles per concept."""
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


# ---------------------------------------------------------------------------
# Articles
# ---------------------------------------------------------------------------


def upsert_article(
    conn: sqlite3.Connection,
    path: str,
    content_hash: str,
    title: str = "",
    author: str = "",
    source_url: str = "",
    published_at: str = "",
    tags: Sequence[str] = (),
) -> int:
    now = utc_now()
    conn.execute(
        """
        INSERT INTO articles (path, title, author, source_url, published_at, tags,
                              content_hash, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(path) DO UPDATE SET
            title = excluded.title,
            author = excluded.author,
            source_url = excluded.source_url,
            published_at = excluded.published_at,
            tags = excluded.tags,
            content_hash = excluded.content_hash,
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
# Chunks
# ---------------------------------------------------------------------------


def replace_chunks(
    conn: sqlite3.Connection,
    article_id: int,
    chunks: Iterable[dict[str, Any]],
) -> list[ChunkRow]:
    """Replace the chunk rows of an article, returning the stored rows."""
    conn.execute("DELETE FROM chunks WHERE article_id = ?", (article_id,))
    rows = []
    for chunk in chunks:
        cursor = conn.execute(
            """
            INSERT INTO chunks (article_id, position, heading_path, text, token_count)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                article_id,
                chunk["position"],
                chunk["heading_path"],
                chunk["text"],
                chunk["token_count"],
            ),
        )
        rows.append(
            ChunkRow(
                id=int(cursor.lastrowid),
                article_id=article_id,
                position=chunk["position"],
                heading_path=chunk["heading_path"],
                text=chunk["text"],
                token_count=chunk["token_count"],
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


# ---------------------------------------------------------------------------
# Concepts, aliases, and mentions
# ---------------------------------------------------------------------------


def upsert_concept(
    conn: sqlite3.Connection,
    name: str,
    category: str,
    status: str,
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
        ids[spec.name] = upsert_concept(conn, spec.name, spec.category, "approved", spec.aliases)
    return ids


def add_chunk_mention(
    conn: sqlite3.Connection,
    chunk_id: int,
    concept_id: int,
    frequency: int,
    method: str,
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
    method: str,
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
    mentions: Iterable[tuple[int, str]],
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
# Article links (stage 2)
# ---------------------------------------------------------------------------


def replace_article_links(
    conn: sqlite3.Connection,
    article_id: int,
    links: Iterable[dict[str, Any]],
    processing_version: str,
) -> None:
    conn.execute("DELETE FROM article_links WHERE article_id = ?", (article_id,))
    for link in links:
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
        SELECT id, target FROM article_links
        WHERE resolved = 0 AND link_type IN ('markdown_link', 'wiki_link')
        ORDER BY id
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
# Similarities and relationships (stage 6)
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


# ---------------------------------------------------------------------------
# Embedding cache (stage 5)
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
# Processing state (incremental runs)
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
