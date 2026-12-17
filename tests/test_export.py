"""Stage 7: Obsidian exports and ranked evidence-cited reports."""

import dataclasses
import json
import re

import pytest

from knowledge.export.loaders import load_export_bundle, load_related_edges
from knowledge.export.obsidian import (
    find_article,
    prune_stale_markdown,
    write_concept_pages,
    write_related_reports,
)
from knowledge.export.render import render_related_report
from knowledge.export.vault import write_vault
from knowledge.graph.builder import export_related_dir, run_pipeline
from knowledge.settings import (
    ConceptAnalysisSettings,
    MultiConceptRuleSettings,
    OverlapRuleSettings,
    RelatedToSettings,
    RelationshipsSettings,
    SharesConceptSettings,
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


def test_concept_pages_cover_mentioned_concepts(populated):
    """v3: pages cover approved concepts with at least one mention."""
    conn = database.connect(populated.paths.database_path)
    try:
        mentioned = conn.execute(
            """
            SELECT COUNT(DISTINCT concept_id) FROM article_concepts ac
            JOIN concepts c ON c.id = ac.concept_id WHERE c.status = 'approved'
            """
        ).fetchone()[0]
    finally:
        conn.close()
    pages = sorted(populated.paths.concepts_dir.glob("*.md"))
    assert len(pages) == mentioned

    kafka = (populated.paths.concepts_dir / "apache-kafka.md").read_text(encoding="utf-8")
    assert "# Apache Kafka" in kafka
    assert "- Category: technology" in kafka
    assert "- Status: approved" in kafka
    assert "Kafka" in kafka  # alias listed
    assert "[[articles/streaming-data-with-apache-kafka|Streaming Data with Apache Kafka]]" in kafka
    assert "[[articles/building-event-driven-microservices|Building Event-Driven Microservices]]" in kafka


def test_related_report_ranks_and_groups_evidence(populated):
    report = (export_related_dir(populated) / f"{ARTICLE_A[:-3]}.md").read_text(encoding="utf-8")
    assert "# Related articles: Building Event-Driven Microservices" in report
    assert "## Related articles (RELATED_TO)" in report
    assert "## Shared concepts (SHARES_CONCEPT)" in report
    assert "## Explicit links (LINKS_TO)" in report
    # RELATED_TO leads the report; the strongest partner cites every channel.
    assert report.index("## Related articles (RELATED_TO)") < report.index("## Shared concepts (SHARES_CONCEPT)")
    assert "[[articles/streaming-data-with-apache-kafka|Streaming Data with Apache Kafka]]" in report
    assert "shares concept [[concepts/apache-kafka|Apache Kafka]]" in report
    assert "[[articles/angular-frontend-patterns|Angular Frontend Patterns]]" in report


def test_report_cites_similar_passages(settings, corpus, nlp, fake_encode, tokenizer):
    # Lower the semantic threshold so the A-B passage match fires the channel.
    eager = dataclasses.replace(
        settings,
        relationships=RelationshipsSettings(
            top_k_chunk_matches=3,
            concepts=ConceptAnalysisSettings(salient_min_count=2, generic_df_ratio=0.5),
            shares_concept=SharesConceptSettings(minimum_idf_sum=0.5, minimum_specific_concepts=2),
            related_to=RelatedToSettings(
                minimum_semantic_similarity=0.6,
                overlap_rule=OverlapRuleSettings(minimum_semantic_similarity=0.5, minimum_idf_sum=0.5),
                multi_concept_rule=MultiConceptRuleSettings(
                    minimum_semantic_similarity=0.45, minimum_shared_concepts=2, minimum_idf_sum=0.5
                ),
            ),
            similar_to=SimilarToSettings(minimum_chunk_similarity=0.5, minimum_article_similarity=0.45),
        ),
    )
    run_pipeline(eager, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    conn = database.connect(eager.paths.database_path)
    try:
        article = find_article(conn, ARTICLE_A)
        report = _report_text(conn, article, 10)
    finally:
        conn.close()
    assert "## Semantically similar (SEMANTICALLY_SIMILAR)" in report
    assert "Kafka integration" in report
    assert "(similarity " in report


def test_related_top_n_limits_entries(populated):
    conn = database.connect(populated.paths.database_path)
    try:
        out_dir = populated.paths.articles_dir.parent / "export-top1" / "related"
        write_related_reports(conn, out_dir, top_n=1)
    finally:
        conn.close()
    report = (out_dir / f"{ARTICLE_A[:-3]}.md").read_text(encoding="utf-8")
    # The unrelated fourth article never appears...
    assert "notes-on-scaling-web-platforms" not in report
    # ...and top_n=1 keeps at most one partner per section (two sections max).
    partners = set(re.findall(r"\[\[articles/([a-z0-9-]+)[|\]]", report))
    assert partners <= {
        "angular-frontend-patterns",
        "streaming-data-with-apache-kafka",
        "building-event-driven-microservices",
    }
    assert len(partners) <= 2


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
    assert "[[articles/one/note|One]]" in text
    assert "[[articles/two/note|Two]]" in text


def test_related_report_links_colliding_concept_pages(tmp_path):
    conn = database.connect(":memory:")
    try:
        database.initialize_schema(conn)
        source = database.upsert_article(conn, "src.md", "h", title="Source")
        target = database.upsert_article(conn, "tgt.md", "h2", title="Target")
        cpp = database.upsert_concept(conn, "C++", "technology", ConceptStatus.APPROVED)
        c = database.upsert_concept(conn, "C", "technology", ConceptStatus.APPROVED)
        # Mentions give both concepts a page; name order gives C the "c" slug.
        database.add_article_mention(conn, source, cpp, ExtractionMethod.FRONTMATTER_TAG, "v1")
        database.add_article_mention(conn, source, c, ExtractionMethod.FRONTMATTER_TAG, "v1")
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
    assert "[[concepts/c-2|C++]]" in report


def test_concept_pages_do_not_collide_on_slug(tmp_path):
    conn = database.connect(":memory:")
    try:
        database.initialize_schema(conn)
        article_id = database.upsert_article(conn, "src.md", "h", title="Source")
        c1 = database.upsert_concept(conn, "C++", "technology", ConceptStatus.APPROVED)
        c2 = database.upsert_concept(conn, "C", "technology", ConceptStatus.APPROVED)
        database.add_article_mention(conn, article_id, c1, ExtractionMethod.FRONTMATTER_TAG, "v1")
        database.add_article_mention(conn, article_id, c2, ExtractionMethod.FRONTMATTER_TAG, "v1")
        written = write_concept_pages(conn, tmp_path)
    finally:
        conn.close()
    names = sorted(page.name for page in written)
    assert names == ["c-2.md", "c.md"]
    assert len(set(names)) == len(names) == 2


def test_export_prunes_stale_markdown(tmp_path):
    """Removed articles/concepts must not leave orphan notes behind."""
    keep = tmp_path / "concepts"
    keep.mkdir()
    (keep / "current.md").write_text("keep me", encoding="utf-8")
    (keep / "obsolete.md").write_text("stale", encoding="utf-8")
    (keep / "ignored.txt").write_text("not markdown", encoding="utf-8")
    removed = prune_stale_markdown(keep, {"current"})
    assert removed == 1
    assert {p.name for p in keep.iterdir()} == {"current.md", "ignored.txt"}
    assert prune_stale_markdown(tmp_path / "missing-dir", {"anything"}) == 0


def test_vault_notes_keep_colliding_article_names(settings):
    """Same basename in different folders must not overwrite vault notes."""
    articles_dir = settings.paths.articles_dir
    (articles_dir / "topic-a").mkdir(parents=True)
    (articles_dir / "topic-b").mkdir(parents=True)
    (articles_dir / "topic-a" / "post.md").write_text(
        "---\ntitle: Alpha\n---\n\nAlpha body.\n", encoding="utf-8"
    )
    (articles_dir / "topic-b" / "post.md").write_text(
        "---\ntitle: Beta\n---\n\nBeta body.\n", encoding="utf-8"
    )
    conn = database.connect(":memory:")
    try:
        database.initialize_schema(conn)
        a_id = database.upsert_article(conn, "topic-a/post.md", "ha", title="Alpha")
        b_id = database.upsert_article(conn, "topic-b/post.md", "hb", title="Beta")
        concept_id = database.upsert_concept(conn, "Shared", "concept", ConceptStatus.APPROVED)
        database.add_article_mention(conn, a_id, concept_id, ExtractionMethod.FRONTMATTER_TAG, "v1")
        database.add_article_mention(conn, b_id, concept_id, ExtractionMethod.FRONTMATTER_TAG, "v1")
        conn.execute(
            """
            INSERT INTO article_relationships (
                source_id, target_id, relationship_type, score, evidence,
                extraction_method, processing_version
            ) VALUES (?, ?, 'RELATED_TO', 1.0, ?, 'rule', 'v1')
            """,
            (a_id, b_id, json.dumps([{"type": "SHARED_CONCEPT", "concept": "Shared"}])),
        )
        conn.commit()
        write_vault(conn, settings)
    finally:
        conn.close()

    vault = settings.paths.vault_dir
    alpha = vault / "articles" / "topic-a" / "post.md"
    beta = vault / "articles" / "topic-b" / "post.md"
    assert alpha.is_file()
    assert beta.is_file()
    assert "Alpha body" in alpha.read_text(encoding="utf-8")
    assert "Beta body" in beta.read_text(encoding="utf-8")
    assert not (vault / "articles" / "post.md").exists()
    assert "[[articles/topic-b/post|Beta]]" in alpha.read_text(encoding="utf-8")
    concept_page = next((vault / "concepts").glob("*.md"))
    text = concept_page.read_text(encoding="utf-8")
    assert "[[articles/topic-a/post|Alpha]]" in text
    assert "[[articles/topic-b/post|Beta]]" in text
    graph = json.loads((vault / "data" / "graph.json").read_text(encoding="utf-8"))
    edge_paths = {(edge["source_path"], edge["target_path"]) for edge in graph["edges"]}
    assert ("articles/topic-a/post", "articles/topic-b/post") in edge_paths


def test_nested_article_repo_links_point_at_the_source_path(settings, tmp_path):
    """Repository concept pages and related-article reports must link the
    Article's real source path; only the standalone vault flattens unique
    stems into articles/<stem> (#70)."""
    conn = database.connect(":memory:")
    try:
        database.initialize_schema(conn)
        nested_id = database.upsert_article(conn, "guides/post.md", "h1", title="Nested Post")
        flat_id = database.upsert_article(conn, "other.md", "h2", title="Other")
        concept_id = database.upsert_concept(conn, "Shared", "concept", ConceptStatus.APPROVED)
        database.add_article_mention(conn, nested_id, concept_id, ExtractionMethod.FRONTMATTER_TAG, "v1")
        database.add_article_mention(conn, flat_id, concept_id, ExtractionMethod.FRONTMATTER_TAG, "v1")
        conn.execute(
            """
            INSERT INTO article_relationships (
                source_id, target_id, relationship_type, score, evidence,
                extraction_method, processing_version
            ) VALUES (?, ?, 'RELATED_TO', 1.0, ?, 'rule', 'v1')
            """,
            (flat_id, nested_id, json.dumps([{"type": "SHARED_CONCEPT", "concept": "Shared"}])),
        )
        conn.commit()
        concept_page = write_concept_pages(conn, tmp_path / "concepts")[0].read_text(encoding="utf-8")
        nested_row = database.get_article_by_path(conn, "guides/post.md")
        flat_row = database.get_article_by_path(conn, "other.md")
        nested_report = _report_text(conn, nested_row, 5)
        flat_report = _report_text(conn, flat_row, 5)
        write_vault(conn, settings)
    finally:
        conn.close()

    # Repository pages address the source file, subdirectory included.
    assert "[[articles/guides/post|Nested Post]]" in concept_page
    assert "[[articles/guides/post|Nested Post]]" in flat_report
    assert "[[articles/other|Other]]" in nested_report
    # The standalone vault still flattens the unique stem, and its links match.
    vault = tmp_path / "vault"
    note = vault / "articles" / "post.md"
    assert note.is_file()
    assert not (vault / "articles" / "guides" / "post.md").exists()
    assert "[[articles/other|Other]]" in note.read_text(encoding="utf-8")


def test_report_top_n_applies_per_relationship_category():
    """The loader sorts edges by type, so a large early category must not
    consume the whole allowance: group everything first, then cap each
    category at top_n (#71)."""
    from knowledge.export.loaders import ExportBundle, RelatedEdgeView
    from knowledge.export.render import render_related_report
    from knowledge.storage.database import ArticleRow
    from knowledge.storage.records import EvidenceType

    source = ArticleRow(id=1, path="a.md", title="Source", author="", source_url="",
                        published_at="", tags=[], content_hash="h")
    partner = ArticleRow(id=2, path="b.md", title="Partner", author="", source_url="",
                         published_at="", tags=[], content_hash="h")
    edges = [
        RelatedEdgeView(
            source_id=1, target_id=2, relationship_type="LINKS_TO", score=1.0,
            evidence=[{"type": EvidenceType.EXPLICIT_LINK, "link_type": "wiki_link",
                       "target": "b", "label": "Partner"}],
        )
    ] * 41
    edges.append(
        RelatedEdgeView(
            source_id=1, target_id=2, relationship_type="RELATED_TO", score=0.9,
            evidence=[{"type": EvidenceType.RULE, "rules": ["explicit_link"],
                       "semantic_score": 0.0, "specific_idf_sum": 0.0,
                       "specific_shared_concepts": 0}],
        )
    )
    empty_targets: dict[int, str] = {}
    bundle = ExportBundle(
        article_targets=empty_targets,
        source_article_targets=empty_targets,
        report_filenames={},
        concept_slug_by_name={},
        concept_files={},
        articles_by_id={1: source, 2: partner},
    )

    report = render_related_report(source, edges, top_n=10, bundle=bundle)

    assert "## Related articles (RELATED_TO)" in report
    assert "## Explicit links (LINKS_TO)" in report
    assert report.count("rules: `explicit_link`") == 1
    assert report.count("-> b") == 10  # LINKS_TO capped at top_n
