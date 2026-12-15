"""Stage 7: Obsidian exports and ranked evidence-cited reports."""

import dataclasses

import pytest

from knowledge.export.obsidian import (
    find_article,
    render_related_report,
    write_related_reports,
)
from knowledge.graph.builder import export_related_dir, run_pipeline
from knowledge.settings import (
    RelatedToSettings,
    RelationshipsSettings,
    SimilarToSettings,
)
from knowledge.storage import database

ARTICLE_A = "building-event-driven-microservices.md"
ARTICLE_B = "streaming-data-with-apache-kafka.md"


@pytest.fixture
def populated(settings, corpus, nlp, fake_encode, tokenizer):
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    return settings


def test_concept_pages_cover_all_concepts(populated):
    conn = database.connect(populated.paths.database_path)
    try:
        concept_count = conn.execute("SELECT COUNT(*) FROM concepts").fetchone()[0]
    finally:
        conn.close()
    pages = sorted(populated.paths.concepts_dir.glob("*.md"))
    assert len(pages) == concept_count

    kafka = (populated.paths.concepts_dir / "apache-kafka.md").read_text(encoding="utf-8")
    assert "# Apache Kafka" in kafka
    assert "- Category: technology" in kafka
    assert "- Status: approved" in kafka
    assert "Kafka" in kafka  # alias listed
    assert "[[streaming-data-with-apache-kafka|Streaming Data with Apache Kafka]]" in kafka
    assert "[[building-event-driven-microservices|Building Event-Driven Microservices]]" in kafka


def test_related_report_ranks_and_groups_evidence(populated):
    report = (export_related_dir(populated) / f"{ARTICLE_A[:-3]}.md").read_text(encoding="utf-8")
    assert "# Related articles: Building Event-Driven Microservices" in report
    assert "## Explicit links" in report
    assert "## Shared concepts" in report
    assert report.index("## Explicit links") < report.index("## Shared concepts")
    assert (
        '1. [[streaming-data-with-apache-kafka|Streaming Data with Apache Kafka]] — score 1.00'
        in report
    )
    assert "[[apache-kafka|Apache Kafka]]" in report
    assert "shares concept" in report
    assert '[[angular-frontend-patterns|Angular Frontend Patterns]]' in report


def test_report_cites_similar_passages(settings, corpus, nlp, fake_encode, tokenizer):
    # Lower the semantic threshold so the A-B passage match fires the channel.
    eager = dataclasses.replace(
        settings,
        relationships=RelationshipsSettings(
            top_k_chunk_matches=3,
            related_to=RelatedToSettings(minimum_semantic_similarity=0.6, minimum_shared_concepts=1),
            similar_to=SimilarToSettings(minimum_chunk_similarity=0.5, minimum_article_similarity=0.85),
        ),
    )
    run_pipeline(eager, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    conn = database.connect(eager.paths.database_path)
    try:
        article = find_article(conn, ARTICLE_A)
        report = render_related_report(conn, article, 10)
    finally:
        conn.close()
    assert "## Similar passages" in report
    assert "Kafka integration" in report
    assert "(similarity 0.8" in report


def test_related_top_n_limits_entries(populated):
    conn = database.connect(populated.paths.database_path)
    try:
        out_dir = populated.paths.articles_dir.parent / "export-top1" / "related"
        write_related_reports(conn, out_dir, top_n=1)
    finally:
        conn.close()
    report = (out_dir / f"{ARTICLE_A[:-3]}.md").read_text(encoding="utf-8")
    assert "streaming-data-with-apache-kafka" in report
    assert "angular-frontend-patterns" not in report
    assert "notes-on-scaling-web-platforms" not in report


def test_generated_files_never_touch_articles(
    settings, corpus, nlp, fake_encode, tokenizer, article_snapshot
):
    before = article_snapshot(settings)
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    after = article_snapshot(settings)
    assert before == after
    # exports land outside the articles directory
    assert (export_related_dir(settings) / f"{ARTICLE_B[:-3]}.md").exists()
    assert not (settings.paths.articles_dir / "export").exists()


def test_article_without_relations_renders_placeholder(populated):
    conn = database.connect(populated.paths.database_path)
    try:
        article = find_article(conn, "long-article-for-chunking")
        report = render_related_report(conn, article, 10)
    finally:
        conn.close()
    assert "# Related articles: Notes on Scaling Web Platforms" in report
    assert "No related articles found." in report
