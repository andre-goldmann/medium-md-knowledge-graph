"""Stages 1-2: ingestion, incremental detection, and explicit edge parsing."""

import hashlib
import json

from dataclasses import replace

import pytest

from knowledge.graph.builder import run_pipeline, scan_article_files
from knowledge.ingestion.markdown_parser import extract_prose_blocks, parse_article, resolve_links
from knowledge.storage import database
from corpus_constants import ARTICLE_A, ARTICLE_B


def test_missing_articles_dir_does_not_mutate_database(settings, corpus, nlp, fake_encode, tokenizer):
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    conn = database.connect(settings.paths.database_path)
    try:
        before = conn.execute("SELECT COUNT(*) AS n FROM articles").fetchone()["n"]
    finally:
        conn.close()
    missing = settings.paths.articles_dir.parent / "no-such-articles"
    bad_settings = replace(settings, paths=replace(settings.paths, articles_dir=missing))
    with pytest.raises(RuntimeError, match="articles_dir"):
        run_pipeline(bad_settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    conn = database.connect(settings.paths.database_path)
    try:
        after = conn.execute("SELECT COUNT(*) AS n FROM articles").fetchone()["n"]
    finally:
        conn.close()
    assert after == before


def test_scan_finds_markdown_recursively_and_ignores_hidden(settings):
    articles = settings.paths.articles_dir
    (articles / "sub").mkdir(parents=True)
    (articles / "a.md").write_text("a", encoding="utf-8")
    (articles / "sub" / "b.md").write_text("b", encoding="utf-8")
    (articles / "notes.txt").write_text("x", encoding="utf-8")
    (articles / "sub" / ".secret").mkdir()
    (articles / "sub" / ".secret" / "c.md").write_text("c", encoding="utf-8")
    found = [path.relative_to(articles).as_posix() for path in scan_article_files(articles)]
    assert found == ["a.md", "sub/b.md"]


def test_parse_frontmatter_headings_and_fences(fixture_articles):
    parsed = parse_article(ARTICLE_A, fixture_articles[ARTICLE_A])
    assert parsed.frontmatter.title == "Building Event-Driven Microservices"
    assert parsed.frontmatter.author == "Ada Lovelace"
    assert parsed.frontmatter.source_url == (
        "https://example.com/building-event-driven-microservices"
    )
    assert parsed.frontmatter.published_at == "2026-01-15"
    assert parsed.frontmatter.tags == (
        "microservices",
        "kafka",
        "event-driven-architecture",
        "totally-unmatched-tag",
    )
    assert parsed.title == "Building Event-Driven Microservices"
    heading_paths = [section.heading_path for section in parsed.sections]
    assert "Building Event-Driven Microservices > Kafka integration" in heading_paths
    fences = [block.text for block in parsed.blocks if block.kind == "fence"]
    assert any("docker compose up -d" in text for text in fences)


def test_nested_relative_markdown_link_resolves_against_source_dir(settings):
    articles = settings.paths.articles_dir
    (articles / "guides").mkdir(parents=True)
    (articles / "guides" / "b.md").write_text("# B\n", encoding="utf-8")
    (articles / "guides" / "a.md").write_text("# A\n\nSee [B](b.md)\n", encoding="utf-8")
    parsed = parse_article("guides/a.md", (articles / "guides" / "a.md").read_text(encoding="utf-8"))
    resolved = resolve_links(parsed, ["guides/a.md", "guides/b.md"])
    internal = [
        link
        for link in resolved.links
        if link.link_type == "markdown_link" and link.target == "b.md"
    ]
    assert len(internal) == 1
    assert internal[0].target_article_path == "guides/b.md"


def test_percent_encoded_markdown_target_resolves(settings):
    articles = settings.paths.articles_dir
    articles.mkdir(parents=True, exist_ok=True)
    (articles / "My Note.md").write_text("# Note\n", encoding="utf-8")
    text = "# Home\n\n[note](My%20Note.md)\n"
    parsed = parse_article("index.md", text)
    resolved = resolve_links(parsed, ["index.md", "My Note.md"])
    target_paths = {link.target_article_path for link in resolved.links if link.link_type == "markdown_link"}
    assert "My Note.md" in target_paths


def test_reference_style_markdown_link_is_extracted(settings):
    text = "# Doc\n\n[Read B][b]\n\n[b]: b.md\n"
    parsed = parse_article("a.md", text)
    resolved = resolve_links(parsed, ["a.md", "b.md"])
    assert any(
        link.link_type == "markdown_link" and link.target == "b.md" for link in resolved.links
    )


def test_wiki_link_inside_inline_code_is_ignored(settings):
    text = "# Doc\n\nThe syntax is `[[b]]`.\n"
    parsed = parse_article("a.md", text)
    resolved = resolve_links(parsed, ["a.md", "b.md"])
    assert not any(link.link_type == "wiki_link" for link in resolved.links)


def test_resolve_internal_and_external_references(fixture_articles):
    parsed = parse_article(ARTICLE_A, fixture_articles[ARTICLE_A])
    corpus_paths = [
        "angular-frontend-patterns.md",
        ARTICLE_A,
        "long-article-for-chunking.md",
        "streaming-data-with-apache-kafka.md",
    ]
    resolved = resolve_links(parsed, corpus_paths)
    by_key = {(link.link_type, link.target): link for link in resolved.links}

    markdown = by_key[("markdown_link", "streaming-data-with-apache-kafka.md")]
    assert markdown.resolved
    assert markdown.target_article_path == "streaming-data-with-apache-kafka.md"

    external = by_key[("external_url", "https://example.com/eda")]
    assert not external.resolved
    assert external.target_article_path is None

    wiki = by_key[("wiki_link", "angular-frontend-patterns")]
    assert wiki.resolved
    assert wiki.target_article_path == "angular-frontend-patterns.md"

    ghost = by_key[("markdown_link", "ghost-note.md")]
    assert not ghost.resolved and ghost.target_article_path is None

    missing = by_key[("wiki_link", "Missing Note")]
    assert not missing.resolved

    tag_targets = {link.target for link in resolved.links if link.link_type == "frontmatter_tag"}
    assert tag_targets == {
        "microservices",
        "kafka",
        "event-driven-architecture",
        "totally-unmatched-tag",
    }


def test_articles_stay_byte_identical_after_run(
    settings, corpus, nlp, fake_encode, tokenizer, article_snapshot
):
    before = article_snapshot(settings)
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    assert article_snapshot(settings) == before


def test_second_run_skips_unchanged_articles(settings, corpus, nlp, fake_encode, tokenizer):
    first = run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    assert first.processed == 4
    second = run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    assert second.processed == 0
    assert second.skipped == 4
    forced = run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer, force=True)
    assert forced.processed == 4


def test_removed_article_is_cleaned_up(settings, corpus, nlp, fake_encode, tokenizer):
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    (settings.paths.articles_dir / "angular-frontend-patterns.md").unlink()
    stats = run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    assert stats.removed == 1
    conn = database.connect(settings.paths.database_path)
    try:
        paths = {row["path"] for row in conn.execute("SELECT path FROM articles")}
    finally:
        conn.close()
    assert "angular-frontend-patterns.md" not in paths


def test_processing_state_tracks_sha256(settings, corpus, nlp, fake_encode, tokenizer):
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    conn = database.connect(settings.paths.database_path)
    try:
        state = {
            row["path"]: row["content_hash"]
            for row in conn.execute("SELECT path, content_hash FROM processing_state")
        }
    finally:
        conn.close()
    assert set(state) == set(corpus)
    for rel_path, text in corpus.items():
        assert state[rel_path] == hashlib.sha256(text.encode("utf-8")).hexdigest()


def test_processing_state_records_stages_through_export(
    settings, corpus, nlp, fake_encode, tokenizer
):
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    conn = database.connect(settings.paths.database_path)
    try:
        rows = conn.execute("SELECT path, stages_completed FROM processing_state").fetchall()
    finally:
        conn.close()
    expected = ["1", "2", "3", "4", "5", "6", "7"]
    for row in rows:
        assert json.loads(row["stages_completed"]) == expected


def test_processing_state_omits_export_stage_when_disabled(
    settings, corpus, nlp, fake_encode, tokenizer
):
    run_pipeline(
        settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer, run_export=False
    )
    conn = database.connect(settings.paths.database_path)
    try:
        rows = conn.execute("SELECT stages_completed FROM processing_state").fetchall()
    finally:
        conn.close()
    expected = ["1", "2", "3", "4", "5", "6"]
    for row in rows:
        assert json.loads(row["stages_completed"]) == expected


def test_links_stored_with_provenance(settings, corpus, nlp, fake_encode, tokenizer):
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    conn = database.connect(settings.paths.database_path)
    try:
        rows = conn.execute(
            "SELECT a.path AS article_path, l.link_type, l.target, l.resolved,"
            " l.target_article_id, l.target_article_path, l.extraction_method,"
            " l.processing_version"
            " FROM article_links l JOIN articles a ON a.id = l.article_id"
            " WHERE a.path = ?",
            (ARTICLE_A,),
        ).fetchall()
        article_id = conn.execute(
            "SELECT id FROM articles WHERE path = ?", (ARTICLE_A,)
        ).fetchone()["id"]
        edge_targets = {
            row["target_article_id"]
            for row in conn.execute(
                "SELECT target_article_id FROM article_links"
                " WHERE article_id = ? AND target_article_id IS NOT NULL",
                (article_id,),
            )
        }
    finally:
        conn.close()
    by_key = {(row["link_type"], row["target"]): row for row in rows}
    assert by_key[("markdown_link", "streaming-data-with-apache-kafka.md")]["resolved"] == 1
    assert (
        by_key[("markdown_link", "streaming-data-with-apache-kafka.md")]["target_article_path"]
        == "streaming-data-with-apache-kafka.md"
    )
    assert by_key[("external_url", "https://example.com/eda")]["resolved"] == 0
    assert by_key[("wiki_link", "angular-frontend-patterns")]["resolved"] == 1
    assert by_key[("markdown_link", "ghost-note.md")]["resolved"] == 0
    assert by_key[("wiki_link", "Missing Note")]["resolved"] == 0
    for row in rows:
        assert row["extraction_method"] == "markdown_ast"
        assert row["processing_version"] == settings.pipeline.processing_version
    resolved_ids = {
        row["target_article_id"]
        for row in rows
        if row["resolved"]
        and row["target_article_path"]
        and row["link_type"] != "frontmatter_tag"
    }
    assert edge_targets == resolved_ids


def test_resolvable_references_produce_links_to_edges(settings, corpus, nlp, fake_encode, tokenizer):
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    conn = database.connect(settings.paths.database_path)
    try:
        edges = conn.execute(
            "SELECT sa.path AS source_path, ta.path AS target_path"
            " FROM article_relationships r"
            " JOIN articles sa ON sa.id = r.source_id"
            " JOIN articles ta ON ta.id = r.target_id"
            " WHERE r.relationship_type = 'LINKS_TO'"
        ).fetchall()
    finally:
        conn.close()
    pairs = {(row["source_path"], row["target_path"]) for row in edges}
    assert (ARTICLE_A, "streaming-data-with-apache-kafka.md") in pairs
    assert (ARTICLE_A, "angular-frontend-patterns.md") in pairs


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("sub/nested.md", True),
        (".hidden/secret.md", False),
        ("top.md", True),
    ],
)
def test_hidden_parts_are_ignored(tmp_path, path, expected):
    target = tmp_path / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("x", encoding="utf-8")
    found = [p.relative_to(tmp_path).as_posix() for p in scan_article_files(tmp_path)]
    assert (path in found) is expected


def test_link_to_later_article_resolves_without_reprocessing(
    settings, corpus, nlp, fake_encode, tokenizer
):
    first = run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    assert first.processed == 4
    conn = database.connect(settings.paths.database_path)
    try:
        ghost = conn.execute(
            "SELECT resolved, target_article_id FROM article_links"
            " WHERE target_article_path IS NULL AND target = 'ghost-note.md'"
        ).fetchall()
    finally:
        conn.close()
    assert ghost and all(row["resolved"] == 0 for row in ghost)  # stored unresolved

    (settings.paths.articles_dir / "ghost-note.md").write_text(
        "---\ntitle: Ghost Note\n---\n\nA later article that an earlier one already referenced.\n",
        encoding="utf-8",
    )
    second = run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    assert second.processed == 1  # only the new article; the linking one is unchanged

    conn = database.connect(settings.paths.database_path)
    try:
        links = conn.execute(
            "SELECT resolved, target_article_id, article_id FROM article_links"
            " WHERE target_article_path = 'ghost-note.md'"
        ).fetchall()
        edges = conn.execute(
            "SELECT sa.path AS source_path, ta.path AS target_path"
            " FROM article_relationships r"
            " JOIN articles sa ON sa.id = r.source_id"
            " JOIN articles ta ON ta.id = r.target_id"
            " WHERE r.relationship_type = 'LINKS_TO'"
        ).fetchall()
    finally:
        conn.close()
    assert links and all(row["resolved"] == 1 and row["target_article_id"] for row in links)
    assert (ARTICLE_A, "ghost-note.md") in {(row["source_path"], row["target_path"]) for row in edges}


def test_link_repoints_after_target_removed_and_readded(
    settings, corpus, nlp, fake_encode, tokenizer
):
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)

    # Removing the target article leaves the stored link un-resolved (the FK
    # nulls the id and the refresh sweep clears the flag) without
    # reprocessing the linking article.
    (settings.paths.articles_dir / ARTICLE_B).unlink()
    removed = run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    assert removed.removed == 1
    conn = database.connect(settings.paths.database_path)
    try:
        unresolved = conn.execute(
            "SELECT resolved, target_article_id FROM article_links"
            " WHERE target_article_path = ?",
            (ARTICLE_B,),
        ).fetchall()
    finally:
        conn.close()
    assert unresolved and all(
        row["resolved"] == 0 and row["target_article_id"] is None for row in unresolved
    )

    # A different article re-added at the same path is a new row: the refresh
    # sweep repairs the stale link and the edge re-points at the new id.
    (settings.paths.articles_dir / ARTICLE_B).write_text(
        "---\ntitle: Reborn at the Same Path\n---\n\nA different article now lives here.\n",
        encoding="utf-8",
    )
    readded = run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    assert readded.processed == 1
    conn = database.connect(settings.paths.database_path)
    try:
        new_id = conn.execute(
            "SELECT id FROM articles WHERE path = ?", (ARTICLE_B,)
        ).fetchone()["id"]
        links = conn.execute(
            "SELECT resolved, target_article_id FROM article_links"
            " WHERE target_article_path = ?",
            (ARTICLE_B,),
        ).fetchall()
        edges = conn.execute(
            "SELECT target_id FROM article_relationships"
            " WHERE relationship_type = 'LINKS_TO' AND target_id = ?",
            (new_id,),
        ).fetchall()
    finally:
        conn.close()
    assert links and all(
        row["resolved"] == 1 and row["target_article_id"] == new_id for row in links
    )
    assert edges


# ---------------------------------------------------------------------------
# Promo filtering and wiki-link cleaning in prose extraction (#68, #69)


def test_technical_subscribe_sentences_survive_promo_filtering():
    """Publish-subscribe explanations are content, not calls to action (#68)."""
    lines = [
        "# Messaging",
        "",
        "Kafka consumers subscribe to topics and process incoming events.",
        "",
        "Redis implements publish-subscribe messaging between services.",
        "",
        "Clients subscribe to the topic to receive every event.",
    ]
    prose = "\n".join(block.text for block in extract_prose_blocks(lines))
    assert "Kafka consumers subscribe to topics" in prose
    assert "publish-subscribe messaging" in prose
    assert "Clients subscribe to the topic" in prose


def test_promotional_subscribe_calls_to_action_are_still_dropped():
    lines = [
        "# Title",
        "",
        "Subscribe to my newsletter for weekly updates.",
        "",
        "Please subscribe to get my latest article for Free.",
        "",
        "Don't forget to subscribe to the blog.",
        "",
        "Subscribe now and never miss a post.",
        "",
        "Subscribe.",
        "",
        "Real content about Kafka keeps flowing below the promos.",
    ]
    prose = "\n".join(block.text for block in extract_prose_blocks(lines))
    assert "newsletter" not in prose
    assert "Please subscribe" not in prose
    assert "forget to subscribe" not in prose
    assert "never miss a post" not in prose
    assert prose == "Real content about Kafka keeps flowing below the promos."


def test_wiki_link_labels_reach_prose_and_targets_do_not():
    """Wiki-link labels are content; filename targets are navigation (#69)."""
    lines = [
        "# Title",
        "",
        "Read [[angular-frontend-patterns|frontend architecture]] for deployment details.",
        "",
        "See [[plain-navigation-target]] and [[kubernetes-scaling#limits|scaling limits]] next.",
    ]
    prose = "\n".join(block.text for block in extract_prose_blocks(lines))
    assert "frontend architecture" in prose
    assert "scaling limits" in prose
    assert "angular-frontend-patterns" not in prose
    assert "plain-navigation-target" not in prose
    assert "kubernetes-scaling" not in prose
    assert "[[" not in prose


def test_recognized_subscribe_cta_shapes_are_filtered():
    """Real-world call-to-action phrasings the whitelist must catch (#68)."""
    for line in (
        "Subscribe below to receive updates.",
        "Subscribe here for weekly deep dives.",
        "Click subscribe to support this work.",
        "Subscribe to receive my weekly letter.",
    ):
        assert extract_prose_blocks([line]) == [], line
