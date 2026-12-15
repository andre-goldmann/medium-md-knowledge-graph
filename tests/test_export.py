"""Stage 7: Obsidian exports and ranked evidence-cited reports."""

import dataclasses

import pytest

from knowledge.export.loaders import load_export_bundle, load_related_edges
from knowledge.export.obsidian import (
    find_article,
    write_concept_pages,
    write_related_reports,
)
from knowledge.export.render import render_related_report
from knowledge.graph.builder import export_related_dir, run_pipeline
from knowledge.settings import (
    RelatedToSettings,
    RelationshipsSettings,
    SimilarToSettings,
)
from knowledge.storage import database
from knowledge.storage.records import ConceptStatus, ExtractionMethod

from corpus_constants import ARTICLE_A, ARTICLE_B


def _report_text(conn, article, top_n: int) -> str:
    bundle = load_export_bundle(conn)
    edges = load_related_edges(conn, article.id)
    return render_related_report(article, edges, top_n, bundle=bundle)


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
        report = _report_text(conn, article, 10)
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
        report = _report_text(conn, article, 10)
    finally:
        conn.close()
    assert "# Related articles: Notes on Scaling Web Platforms" in report
    assert "No related articles found." in report


def test_reports_do_not_collide_on_same_stem(settings, corpus, nlp, fake_encode, tokenizer):
    nested = settings.paths.articles_dir / "nested"
    nested.mkdir()
    (nested / ARTICLE_A).write_text(
        "---\ntitle: Nested Twin\n---\n\nSame basename, different directory.\n",
        encoding="utf-8",
    )
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)

    out_dir = export_related_dir(settings)
    top_report = out_dir / f"{ARTICLE_A[:-3]}.md"
    nested_report = out_dir / "nested-building-event-driven-microservices.md"
    assert top_report.exists()
    assert nested_report.exists()
    assert (
        "# Related articles: Building Event-Driven Microservices"
        in top_report.read_text(encoding="utf-8")
    )
    assert "# Related articles: Nested Twin" in nested_report.read_text(encoding="utf-8")

    # An ambiguous stem resolves to no arbitrary article; the relative path
    # and a unique stem still do.
    conn = database.connect(settings.paths.database_path)
    try:
        assert find_article(conn, ARTICLE_A[:-3]) is None
        assert find_article(conn, ARTICLE_B[:-3]) is not None
        assert find_article(conn, f"nested/{ARTICLE_A}") is not None
    finally:
        conn.close()


def test_export_rejects_overlapping_articles_dir(settings, populated):
    settings = populated
    conn = database.connect(settings.paths.database_path)
    try:
        with pytest.raises(RuntimeError, match="articles_dir"):
            write_concept_pages(conn, settings.paths.articles_dir, articles_dir=settings.paths.articles_dir)
    finally:
        conn.close()


def test_export_uses_directory_preserving_article_wiki_links(tmp_path):
    conn = database.connect(":memory:")
    try:
        database.initialize_schema(conn)
        a_id = database.upsert_article(conn, "one/note.md", "a", title="One")
        b_id = database.upsert_article(conn, "two/note.md", "b", title="Two")
        c_id = database.upsert_concept(conn, "Shared", "concept", ConceptStatus.APPROVED)
        database.add_article_mention(
            conn, a_id, c_id, ExtractionMethod.FRONTMATTER_TAG, "v1"
        )
        database.add_article_mention(
            conn, b_id, c_id, ExtractionMethod.FRONTMATTER_TAG, "v1"
        )
        text = write_concept_pages(conn, tmp_path / "concepts", articles_dir=tmp_path / "articles")[0].read_text(
            encoding="utf-8"
        )
    finally:
        conn.close()
    assert "[[one/note|One]]" in text
    assert "[[two/note|Two]]" in text


def test_related_report_links_colliding_concept_pages(tmp_path):
    conn = database.connect(":memory:")
    try:
        database.initialize_schema(conn)
        source = database.upsert_article(conn, "src.md", "h", title="Source")
        target = database.upsert_article(conn, "tgt.md", "h2", title="Target")
        database.upsert_concept(conn, "C++", "technology", ConceptStatus.APPROVED)
        database.upsert_concept(conn, "C", "technology", ConceptStatus.APPROVED)
        write_concept_pages(conn, tmp_path / "concepts", articles_dir=tmp_path / "articles")
        conn.execute(
            """
            INSERT INTO article_relationships (
                source_id, target_id, relationship_type, score, evidence,
                extraction_method, processing_version
            ) VALUES (?, ?, 'RELATED_TO', 1.0, ?, 'rule', 'v1')
            """,
            (
                source,
                target,
                __import__("json").dumps([{"type": "SHARED_CONCEPT", "concept": "C++"}]),
            ),
        )
        conn.commit()
        source_row = database.get_article_by_path(conn, "src.md")
        report = _report_text(conn, source_row, 5)
    finally:
        conn.close()
    assert "[[c-2|C++]]" in report


def test_concept_pages_do_not_collide_on_slug(tmp_path):
    conn = database.connect(":memory:")
    try:
        database.initialize_schema(conn)
        database.upsert_concept(conn, "C++", "technology", ConceptStatus.APPROVED)
        database.upsert_concept(conn, "C", "technology", ConceptStatus.APPROVED)
        written = write_concept_pages(conn, tmp_path)
    finally:
        conn.close()
    names = sorted(page.name for page in written)
    assert names == ["c-2.md", "c.md"]
    assert len(set(names)) == len(names) == 2
