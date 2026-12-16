"""Storage: schema, FTS5 tables, and provenance columns."""

import json

import pytest

from knowledge.graph.builder import run_pipeline
from knowledge.storage import database

EXPECTED_TABLES = {
    "articles",
    "chunks",
    "concepts",
    "concept_aliases",
    "chunk_concepts",
    "article_links",
    "chunk_similarities",
    "article_relationships",
    "processing_state",
    "article_concepts",
    "embedding_cache",
}
EXPECTED_FTS = {"articles_fts", "chunks_fts", "concepts_fts"}


@pytest.fixture
def populated(settings, corpus, nlp, fake_encode, tokenizer):
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    return settings


def test_all_tables_and_fts_exist(populated):
    conn = database.connect(populated.paths.database_path)
    try:
        names = {
            row["name"]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'view')"
            )
        }
    finally:
        conn.close()
    assert EXPECTED_TABLES <= names
    assert EXPECTED_FTS <= names


def test_fts_tables_are_populated_and_queryable(populated):
    conn = database.connect(populated.paths.database_path)
    try:
        article_count = conn.execute("SELECT COUNT(*) FROM articles_fts").fetchone()[0]
        chunk_count = conn.execute("SELECT COUNT(*) FROM chunks_fts").fetchone()[0]
        concept_count = conn.execute("SELECT COUNT(*) FROM concepts_fts").fetchone()[0]
        article_hits = conn.execute(
            "SELECT rowid FROM articles_fts WHERE articles_fts MATCH 'kafka'"
        ).fetchall()
        chunk_hits = conn.execute(
            "SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH 'kafka'"
        ).fetchall()
        concept_hits = conn.execute(
            "SELECT rowid FROM concepts_fts WHERE concepts_fts MATCH 'postgres'"
        ).fetchall()
    finally:
        conn.close()
    assert article_count == 4
    assert chunk_count > 0
    assert concept_count > 0
    assert article_hits
    assert chunk_hits
    assert concept_hits  # the Postgres alias is searchable


def test_fts_survives_a_second_run(populated, nlp, fake_encode, tokenizer):
    run_pipeline(populated, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    conn = database.connect(populated.paths.database_path)
    try:
        assert conn.execute("SELECT COUNT(*) FROM articles_fts").fetchone()[0] == 4
        assert conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] == conn.execute(
            "SELECT COUNT(*) FROM chunks_fts"
        ).fetchone()[0]
    finally:
        conn.close()


def test_derived_rows_carry_extraction_method_and_version(populated):
    conn = database.connect(populated.paths.database_path)
    try:
        checks = {
            "article_links": "extraction_method",
            "chunk_concepts": "method",
            "article_relationships": "extraction_method",
        }
        empties = {}
        for table, column in checks.items():
            empties[table] = conn.execute(
                f"SELECT COUNT(*) FROM {table} WHERE {column} = '' OR processing_version = ''"
            ).fetchone()[0]
        sim_empty = conn.execute(
            "SELECT COUNT(*) FROM chunk_similarities"
            " WHERE model_version = '' OR processing_version = ''"
        ).fetchone()[0]
        methods = {
            row["extraction_method"]
            for row in conn.execute(
                "SELECT DISTINCT extraction_method FROM article_relationships"
            )
        }
    finally:
        conn.close()
    assert not any(empties.values()), empties
    assert sim_empty == 0
    assert {"explicit_link", "idf_weighted_salient_concepts", "rule_v1(semantic+idf_concepts+links)"} <= methods


def test_relationship_rows_satisfy_the_evidence_contract(populated):
    conn = database.connect(populated.paths.database_path)
    try:
        rows = conn.execute(
            "SELECT source_id, target_id, relationship_type, score, evidence,"
            " extraction_method, processing_version FROM article_relationships"
        ).fetchall()
    finally:
        conn.close()
    assert rows
    types = {row["relationship_type"] for row in rows}
    assert {"LINKS_TO", "SHARES_CONCEPT", "RELATED_TO"} <= types
    for row in rows:
        evidence = json.loads(row["evidence"])
        assert isinstance(evidence, list) and evidence
        for item in evidence:
            assert "type" in item


def test_processing_state_stores_paths_and_hashes(populated):
    conn = database.connect(populated.paths.database_path)
    try:
        rows = conn.execute(
            "SELECT path, content_hash, updated_at FROM processing_state"
        ).fetchall()
    finally:
        conn.close()
    assert len(rows) == 4
    for row in rows:
        assert row["path"].endswith(".md")
        assert len(row["content_hash"]) == 64
        assert row["updated_at"]
