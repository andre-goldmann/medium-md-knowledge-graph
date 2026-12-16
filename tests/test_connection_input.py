"""JSONL pair loading and DB-to-verifier input assembly for `knowledge verify`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from knowledge.eval.connection_input import build_connection_input, load_pairs_jsonl
from knowledge.eval.verifier import LabeledPair, PairRelation, verify
from knowledge.graph.relationships import (
    EXPLICIT_LINK,
    RELATED_TO,
    SEMANTICALLY_SIMILAR,
    SHARES_CONCEPT,
    RelationshipRecord,
)
from knowledge.storage.articles_db import upsert_article
from knowledge.storage.relationships_db import replace_article_relationships
from knowledge.storage.schema_core import connect, initialize_schema

VOCAB_PATH = Path(__file__).resolve().parents[1] / "config" / "concepts.yaml"


def _pair_row(pair_id, file_a, file_b, label, **extra):
    row = {
        "id": pair_id,
        "article_a": {"file": file_a, "post_id": "aaa", "title": "A"},
        "article_b": {"file": file_b, "post_id": "bbb", "title": "B"},
        "label": label,
        "evidence_a": ["quote from a"],
        "evidence_b": ["quote from b"],
        "shared_concepts": ["Docker"],
        "hard_negative": False,
    }
    row.update(extra)
    return row


def _write_jsonl(tmp_path, rows):
    path = tmp_path / "pairs.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n\n", encoding="utf-8")
    return path


def test_load_pairs_jsonl_maps_rows(tmp_path):
    path = _write_jsonl(
        tmp_path,
        [
            _pair_row("cv-001", "a.md", "b.md", "strongly_related"),
            _pair_row(
                "cv-002",
                "c.md",
                "d.md",
                "unrelated",
                evidence_a=[],
                evidence_b=[],
                shared_concepts=[],
                hard_negative=True,
            ),
        ],
    )

    pairs = load_pairs_jsonl(path)

    assert pairs[0] == pairs[0].__class__(
        source="a.md",
        target="b.md",
        relation=PairRelation.STRONGLY_RELATED,
        shared_concepts=("Docker",),
        quotes=("quote from a", "quote from b"),
        hard_negative=False,
    )
    assert pairs[1].source == "c.md"
    assert pairs[1].relation is PairRelation.UNRELATED
    assert pairs[1].shared_concepts == ()
    assert pairs[1].quotes == ()
    assert pairs[1].hard_negative is True


def test_load_pairs_jsonl_rejects_unknown_label(tmp_path):
    path = _write_jsonl(tmp_path, [_pair_row("cv-009", "a.md", "b.md", "best_friends")])

    with pytest.raises(ValueError, match="cv-009.*best_friends"):
        load_pairs_jsonl(path)


def test_load_pairs_jsonl_rejects_article_without_file(tmp_path):
    row = _pair_row("cv-010", "a.md", "b.md", "unrelated")
    del row["article_b"]["file"]
    path = _write_jsonl(tmp_path, [row])

    with pytest.raises(ValueError, match="cv-010.*'file'"):
        load_pairs_jsonl(path)


@pytest.fixture
def graph_db(tmp_path):
    conn = connect(tmp_path / "graph.db")
    initialize_schema(conn)
    ids = {
        "a.md": upsert_article(conn, "a.md", "hash-a"),
        "b.md": upsert_article(conn, "b.md", "hash-b"),
        "c.md": upsert_article(conn, "c.md", "hash-c"),
    }
    replace_article_relationships(
        conn,
        [
            RelationshipRecord(
                source_id=ids["a.md"],
                target_id=ids["b.md"],
                relationship_type=RELATED_TO,
                score=0.9,
                evidence=[{"type": "SHARED_CONCEPT", "concept": "Docker"}],
                extraction_method="rule_based_aggregation",
            ),
            RelationshipRecord(
                source_id=ids["a.md"],
                target_id=ids["b.md"],
                relationship_type=SHARES_CONCEPT,
                score=0.5,
                evidence=[
                    {"type": "SHARED_CONCEPT", "concept": "Docker"},
                    {"type": "SHARED_CONCEPT", "concept": "PostgreSQL"},
                ],
                extraction_method="concept_jaccard",
            ),
            RelationshipRecord(
                source_id=ids["a.md"],
                target_id=ids["c.md"],
                relationship_type=SEMANTICALLY_SIMILAR,
                score=0.87,
                evidence=[{"type": "SEMANTIC_SIMILARITY", "source_section": "Intro"}],
                extraction_method="minilm_chunk_cosine",
            ),
            RelationshipRecord(
                source_id=ids["b.md"],
                target_id=ids["a.md"],
                relationship_type=EXPLICIT_LINK,
                score=1.0,
                evidence=[{"type": "EXPLICIT_LINK", "link_type": "medium_article"}],
                extraction_method="explicit_link",
            ),
        ],
    )
    try:
        yield conn, ids
    finally:
        conn.close()


def test_build_connection_input_buckets_stored_links(graph_db):
    conn, _ = graph_db

    connection = build_connection_input(conn, (), VOCAB_PATH)

    assert connection.articles == frozenset({"a.md", "b.md", "c.md"})
    assert {link.source for link in connection.same_theme_links} == {"a.md"}
    theme = connection.same_theme_links[0]
    assert (theme.source, theme.target) == ("a.md", "b.md")
    assert theme.concepts == ("Docker",)
    assert theme.score == pytest.approx(0.9)
    shared = connection.shared_concept_links[0]
    assert shared.concepts == ("Docker", "PostgreSQL")
    assert connection.similarity_edges[0].score == pytest.approx(0.87)
    # Explicit links keep their stored direction; matching ignores order.
    assert (connection.explicit_links[0].source, connection.explicit_links[0].target) == (
        "b.md",
        "a.md",
    )
    assert "kafka" in connection.alias_table
    assert connection.alias_table["kafka"] == "Apache Kafka"


def test_build_connection_input_includes_corpus_vocabulary_aliases(tmp_path, graph_db):
    """Verifier aliases come from the same merged vocabulary as ingestion."""
    conn, _ = graph_db
    approved = tmp_path / "concepts.yaml"
    corpus = tmp_path / "corpus-vocabulary.yaml"
    approved.write_text(
        "concepts:\n  - {name: Docker, category: technology, aliases: [docker]}\n",
        encoding="utf-8",
    )
    corpus.write_text(
        "concepts:\n  - {name: Lanchester Square Law, category: concept, aliases: [Lanchester]}\n",
        encoding="utf-8",
    )

    connection = build_connection_input(conn, (), approved, corpus)

    assert connection.alias_table["lanchester"] == "Lanchester Square Law"
    approved_only = build_connection_input(conn, (), approved)
    assert "lanchester" not in approved_only.alias_table


def test_build_connection_input_rejects_unknown_relationship_type(graph_db):
    conn, _ = graph_db
    conn.execute(
        "INSERT INTO article_relationships (source_id, target_id, relationship_type, score,"
        " evidence, extraction_method, processing_version)"
        " VALUES (1, 2, 'FRENEMIES', 1.0, '[]', 'test', 'v1')"
    )
    conn.commit()

    with pytest.raises(ValueError, match="FRENEMIES"):
        build_connection_input(conn, (), VOCAB_PATH)


def test_verify_end_to_end_passes_strongly_related_pair(graph_db):
    conn, _ = graph_db
    pairs = (
        LabeledPair(
            source="a.md",
            target="b.md",
            relation=PairRelation.STRONGLY_RELATED,
            shared_concepts=("Docker",),
        ),
    )
    connection = build_connection_input(conn, pairs, VOCAB_PATH)

    result = verify(connection_validity=connection).connection_validity

    assert result is not None
    assert result.passed, [r.reasons for r in result.pairs]


def test_links_between_ignores_article_order(graph_db):
    """A reversed pair still finds the stored links."""
    conn, _ = graph_db
    connection = build_connection_input(
        conn,
        (
            LabeledPair(
                source="b.md",
                target="a.md",
                relation=PairRelation.PARTIALLY_RELATED,
                shared_concepts=("Docker",),
            ),
        ),
        VOCAB_PATH,
    )
    result = verify(connection_validity=connection).connection_validity

    assert result is not None
    # Partially related forbids the same-theme link, which a.md/b.md carry.
    assert not result.passed
    assert any("forbidden same-theme" in reason for reason in result.pairs[0].reasons)
