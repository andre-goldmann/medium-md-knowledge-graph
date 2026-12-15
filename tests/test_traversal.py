"""Phase 4 search, traversal, eval harness, and agent tools."""

from dataclasses import replace
from pathlib import Path

import pytest

from knowledge.agent import tools as agent_tools
from knowledge.eval.harness import evaluate_pairs, load_labeled_pairs
from knowledge.graph.builder import run_pipeline
from knowledge.graph.traversal import build_article_graph, find_path, search_entry_point
from knowledge.settings import TraversalSettings
from knowledge.storage import database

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

        assert not edges_of("SHARES_CONCEPT")
        assert not edges_of("SEMANTICALLY_SIMILAR")

        for left, right, _data in edges_of("RELATED_TO"):
            rows = database.relationships_between(conn, left, right)
            related = next(
                row for row in rows if row["relationship_type"] == "RELATED_TO"
            )
            evidence = related["evidence"]
            has_other = any(
                item.get("type") in {"EXPLICIT_LINK", "SEMANTIC_SIMILARITY"}
                for item in evidence
            )
            assert has_other, "generic-only RELATED_TO shortcuts must be excluded"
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