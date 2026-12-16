"""Phase 4 search, traversal, eval harness, and agent tools."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from knowledge.agent import tools as agent_tools
from knowledge.eval.harness import evaluate_pairs, load_labeled_pairs
from knowledge.graph.builder import run_pipeline
from knowledge.graph.relationships import RELATED_TO, SHARES_CONCEPT, SEMANTICALLY_SIMILAR
from knowledge.graph.traversal import build_article_graph, find_path, search_entry_point
from knowledge.storage import database
from knowledge.storage.records import ConceptStatus, EvidenceType, ExtractionMethod

LABELED_PAIRS = Path(__file__).resolve().parent / "fixtures" / "labeled_pairs.yaml"


def test_fts_search_returns_article_hits(populated):
    settings = populated
    conn = database.connect(settings.paths.database_path)
    try:
        results = search_entry_point(conn, "Kafka", limit_per_kind=5)
    finally:
        conn.close()
    assert results["articles"]
    assert any("kafka" in hit["path"].lower() or "kafka" in hit["title"].lower() for hit in results["articles"])


def test_find_path_respects_hop_limit(populated):
    settings = populated
    conn = database.connect(settings.paths.database_path)
    try:
        articles = {row.path: row.id for row in database.list_articles(conn)}
        source = articles["building-event-driven-microservices.md"]
        target = articles["streaming-data-with-apache-kafka.md"]
        result = find_path(conn, source, target, settings.traversal)
        assert result is not None
        assert result.length <= settings.traversal.max_hops
        tight = replace(settings.traversal, max_hops=result.length - 1)
        assert find_path(conn, source, target, tight) is None
    finally:
        conn.close()


def test_high_degree_concept_edges_can_be_excluded(populated):
    settings = populated
    conn = database.connect(settings.paths.database_path)
    try:
        # Synthetic corpus has low per-concept degree; 0 marks every used concept
        # as high-degree so generic-only shortcuts are stripped.
        max_degree = 0
        assert max_degree < settings.traversal.max_concept_degree
        graph = build_article_graph(conn, max_concept_degree=max_degree)

        def edges_of(relationship_type: str):
            return [
                (left, right, data)
                for left, right, data in graph.edges(data=True)
                if data.get("relationship_type") == relationship_type
            ]

        assert not edges_of(SHARES_CONCEPT)

        other_channels = {EvidenceType.EXPLICIT_LINK, EvidenceType.SEMANTIC_SIMILARITY}
        for left, right, _data in edges_of(RELATED_TO):
            rows = database.relationships_between(conn, left, right)
            related = next(row for row in rows if row["relationship_type"] == RELATED_TO)
            has_other = any(item.get("type") in other_channels for item in related["evidence"])
            assert has_other, "generic-only RELATED_TO shortcuts must be excluded"

        for rel in database.list_relationships(conn):
            if rel["relationship_type"] != SEMANTICALLY_SIMILAR:
                continue
            assert graph.has_edge(rel["source_id"], rel["target_id"])
    finally:
        conn.close()


def test_semantic_edges_survive_generic_concept_shortcuts():
    """§7.1 drops generic concept nodes. The semantic channel stays independent."""
    conn = database.connect(":memory:")
    try:
        database.initialize_schema(conn)
        article_a = database.upsert_article(conn, "a.md", "a", title="A")
        article_b = database.upsert_article(conn, "b.md", "b", title="B")
        article_c = database.upsert_article(conn, "c.md", "c", title="C")
        concept_id = database.upsert_concept(conn, "Topic", "concept", ConceptStatus.APPROVED)
        for article_id in (article_a, article_b, article_c):
            database.add_article_mention(
                conn, article_id, concept_id, ExtractionMethod.FRONTMATTER_TAG, "v1"
            )

        def put(source: int, target: int, relationship_type: str, evidence: list[dict]) -> None:
            conn.execute(
                """
                INSERT INTO article_relationships (
                    source_id, target_id, relationship_type, score, evidence,
                    extraction_method, processing_version
                ) VALUES (?, ?, ?, 1.0, ?, 'rule', 'v1')
                """,
                (source, target, relationship_type, json.dumps(evidence)),
            )

        shared = [{"type": EvidenceType.SHARED_CONCEPT, "concept": "Topic"}]
        semantic = [
            {
                "type": EvidenceType.SEMANTIC_SIMILARITY,
                "score": 0.9,
                "source_section": "S",
                "target_section": "T",
            }
        ]
        put(article_a, article_b, SHARES_CONCEPT, shared)
        put(article_a, article_c, SHARES_CONCEPT, shared)
        put(article_a, article_c, SEMANTICALLY_SIMILAR, semantic)
        put(article_b, article_c, RELATED_TO, shared)
        put(article_a, article_b, RELATED_TO, shared + semantic)
        conn.commit()

        graph = build_article_graph(conn, max_concept_degree=0)
        assert graph.has_edge(article_a, article_c)
        assert graph.has_edge(article_a, article_b)
        assert not graph.has_edge(article_b, article_c)
        labels = {data["relationship_type"] for *_edge, data in graph.edges(data=True)}
        assert SHARES_CONCEPT not in labels
        assert SEMANTICALLY_SIMILAR in labels
    finally:
        conn.close()


def test_agent_tools_gate(settings, corpus, tmp_path, nlp, fake_encode, tokenizer):
    cfg = tmp_path / "settings.yaml"
    cfg.write_text(
        "paths:\n"
        f"  articles_dir: {settings.paths.articles_dir}\n"
        f"  concepts_dir: {settings.paths.concepts_dir}\n"
        f"  database_path: {settings.paths.database_path}\n"
        f"  embeddings_path: {settings.paths.embeddings_path}\n"
        f"  concepts_config: {settings.paths.concepts_config}\n"
        f"  vault_dir: {tmp_path / 'vault'}\n"
        "features:\n  phase4_agent_tools: false\n",
        encoding="utf-8",
    )
    from knowledge.settings import load_settings

    gated = load_settings(cfg)
    run_pipeline(gated, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    conn = database.connect(gated.paths.database_path)
    try:
        with pytest.raises(RuntimeError, match="phase4_agent_tools"):
            agent_tools.search_articles(conn, gated, "Kafka")
    finally:
        conn.close()


def test_labeled_pairs_benchmark_size():
    pairs = load_labeled_pairs(LABELED_PAIRS)
    assert 50 <= len(pairs) <= 100


def test_eval_harness_reports_metrics(benchmark_populated):
    settings = benchmark_populated
    pairs = load_labeled_pairs(LABELED_PAIRS)
    conn = database.connect(settings.paths.database_path)
    try:
        metrics = evaluate_pairs(conn, pairs)
    finally:
        conn.close()
    assert metrics.pairs_evaluated == len(pairs)
    assert 0.0 <= metrics.precision <= 1.0
    assert 0.0 <= metrics.recall <= 1.0


def test_agent_tools_return_evidence(populated):
    settings = replace(populated, features=replace(populated.features, phase4_agent_tools=True))
    conn = database.connect(settings.paths.database_path)
    try:
        article = database.list_articles(conn)[0]
        sections = agent_tools.get_article_sections(conn, settings, article.id)
        assert sections
        related = agent_tools.find_related_articles(conn, settings, article.id, limit=5)
        if related:
            target_id = related[0]["target_id"]
            evidence = agent_tools.get_relationship_evidence(conn, settings, article.id, target_id)
            assert evidence
    finally:
        conn.close()