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

SCHEMA_VERSION = "2"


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
    reading_time: str = ""
    post_id: str = ""
    email_digest_subject: str = ""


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
    reading_time TEXT NOT NULL DEFAULT '',
    post_id TEXT NOT NULL DEFAULT '',
    email_digest_subject TEXT NOT NULL DEFAULT '',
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
    frequency INTEGER NOT NULL DEFAULT 1,
    in_heading INTEGER NOT NULL DEFAULT 0,
    salient INTEGER NOT NULL DEFAULT 0,
    quotes TEXT NOT NULL DEFAULT '[]',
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

CREATE TABLE IF NOT EXISTS pair_diagnostics (
    source_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    target_id INTEGER NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    semantic_score REAL NOT NULL,
    idf_weighted_jaccard REAL NOT NULL,
    specific_shared TEXT NOT NULL DEFAULT '[]',
    generic_shared TEXT NOT NULL DEFAULT '[]',
    specific_idf_sum REAL NOT NULL,
    fired_rules TEXT NOT NULL DEFAULT '[]',
    PRIMARY KEY (source_id, target_id)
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


def _migrate_columns(conn: sqlite3.Connection) -> None:
    """Add columns introduced after SCHEMA_VERSION 1 to existing databases.

    CREATE TABLE IF NOT EXISTS never alters existing tables, so the new
    articles/article_concepts columns and the pair_diagnostics table are
    added with ALTER TABLE when missing.
    """
    migrations: dict[str, dict[str, str]] = {
        "articles": {
            "reading_time": "TEXT NOT NULL DEFAULT ''",
            "post_id": "TEXT NOT NULL DEFAULT ''",
            "email_digest_subject": "TEXT NOT NULL DEFAULT ''",
        },
        "article_concepts": {
            "frequency": "INTEGER NOT NULL DEFAULT 1",
            "in_heading": "INTEGER NOT NULL DEFAULT 0",
            "salient": "INTEGER NOT NULL DEFAULT 0",
            "quotes": "TEXT NOT NULL DEFAULT '[]'",
        },
    }
    for table, columns in migrations.items():
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        if not existing:
            continue
        for column, ddl in columns.items():
            if column not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def initialize_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA_SQL)
    _migrate_columns(conn)
    conn.commit()


