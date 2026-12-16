"""The ideas command: Combination evidence.

A Combination is published only when every pair of its Articles carries
qualifying evidence — a shared approved Concept that appears in at most half
of the Articles in the run, an explicit link between the two Articles, or
article-level semantic similarity at the graph's configured threshold. The
published Combination names that evidence; an Idea claiming a Combination
without it is dropped, and a single-Article Idea needs none.
"""

import json
import sqlite3

import pytest

from knowledge.ideas import artifacts, combination
from knowledge.ideas.run import run_ideas
from knowledge.settings import IdeasSettings
from knowledge.storage import database
from knowledge.storage.records import ConceptStatus, ExtractionMethod

from corpus_constants import ARTICLE_A, ARTICLE_B, ARTICLE_C, ARTICLE_D

ENDPOINT = "http://localhost:9999/v1"
MODEL_NAME = "test-model"
VOCAB_METHOD = ExtractionMethod.VOCAB_MATCH.value


class FakeClient:
    def __init__(self, response: str):
        self.response = response
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.response


def _model_response(ideas: list[dict]) -> str:
    return "```json\n" + json.dumps({"ideas": ideas, "briefs": []}, ensure_ascii=False) + "\n```"


def _raw_idea(name: str, articles: list[str]) -> dict:
    return {
        "name": name,
        "pitch": f"One line for {name}",
        "problem": "Manual work is slow",
        "solution": f"{name} automates it",
        "building_blocks": [],
        "target_group": "Platform teams",
        "monetization": "Subscription",
        "mvp_scope": "CLI plus one integration",
        "effort": "2 weeks",
        "rating": 4,
        "rating_rationale": "Strong grounding",
        "articles": articles,
        "platform_fit": "",
    }


@pytest.fixture
def ideas_settings(make_custom_settings):
    return lambda **kw: make_custom_settings(
        ideas=IdeasSettings(
            model_endpoint=ENDPOINT,
            model_name=MODEL_NAME,
            output_dir=make_custom_settings().paths.articles_dir.parent / "out",
            **kw,
        )
    )


def _run(settings, client):
    return run_ideas(settings, client_factory=lambda e, m: client)


def _published(settings):
    return json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )["ideas"]


def _pair_index(settings):
    conn = database.connect(settings.paths.database_path)
    try:
        articles = database.list_articles(conn)
        return articles, combination.build_pair_evidence_index(
            conn,
            article_ids=frozenset(article.id for article in articles),
            paths={article.id: article.path for article in articles},
            similarity_threshold=settings.relationships.similar_to.minimum_article_similarity,
        )
    finally:
        conn.close()


def _add_concept_mention(settings, article_id: int, name: str) -> None:
    """Give one Article an approved Concept mention (test scaffolding)."""
    conn = database.connect(settings.paths.database_path)
    try:
        concept_id = database.upsert_concept(conn, name, "technology", ConceptStatus.APPROVED)
        conn.execute(
            """
            INSERT INTO article_concepts
                (article_id, concept_id, method, processing_version, frequency,
                 in_heading, salient, quotes)
            VALUES (?, ?, ?, 'v1', 3, 0, 1, '[]')
            ON CONFLICT(article_id, concept_id, method) DO UPDATE SET
                frequency = excluded.frequency, salient = excluded.salient
            """,
            (article_id, concept_id, VOCAB_METHOD),
        )
        conn.commit()
    finally:
        conn.close()


def _add_semantic_row(settings, source_id: int, target_id: int, score: float) -> None:
    conn = database.connect(settings.paths.database_path)
    try:
        conn.execute(
            """
            INSERT INTO article_relationships
                (source_id, target_id, relationship_type, score, evidence,
                 extraction_method, processing_version)
            VALUES (?, ?, 'SEMANTICALLY_SIMILAR', ?, ?, 'test', 'v1')
            """,
            (
                source_id,
                target_id,
                score,
                json.dumps(
                    [
                        {
                            "type": "SEMANTIC_SIMILARITY",
                            "source_section": "## Persistence",
                            "target_section": "## Signals",
                            "score": score,
                        }
                    ]
                ),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def test_only_qualifying_pairs_carry_evidence(populated, settings):
    """Unresolved links, external URLs, and Candidate phrases never qualify."""
    articles, index = _pair_index(settings)
    ids = {article.path: article.id for article in articles}

    assert index.pairs_with_evidence() == (
        ("angular-frontend-patterns.md", "building-event-driven-microservices.md"),
        ("building-event-driven-microservices.md", "streaming-data-with-apache-kafka.md"),
    )
    # The external URL and the unresolved ghost-note link in ARTICLE_A create
    # no evidence for any pair.
    assert index.evidence_for(ids[ARTICLE_D], ids[ARTICLE_B]) == ()
    assert index.evidence_for(ids[ARTICLE_C], ids[ARTICLE_B]) == ()


def test_combination_published_with_named_evidence(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(_model_response([_raw_idea("Event Pair Tool", [ARTICLE_A, ARTICLE_B])]))

    assert _run(settings, client) == 0
    idea = _published(settings)[0]
    evidence = {
        (item["kind"], item.get("concept") or item.get("link_target"))
        for item in idea["pair_evidence"]
    }
    assert ("shared_concept", "Apache Kafka") in evidence
    assert ("shared_concept", "Docker") in evidence
    assert ("explicit_link", "streaming-data-with-apache-kafka.md") in evidence

    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "Combination evidence:" in report
    assert "shared concept: Apache Kafka" in report
    assert "explicit link: links to `streaming-data-with-apache-kafka.md`" in report


def test_combination_via_link_and_rare_concept_published(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(_model_response([_raw_idea("UI Event Bridge", [ARTICLE_A, "angular-frontend-patterns.md"])]))

    assert _run(settings, client) == 0
    idea = _published(settings)[0]
    evidence = {
        (item["kind"], item.get("concept") or item.get("link_target"))
        for item in idea["pair_evidence"]
    }
    assert ("explicit_link", "angular-frontend-patterns.md") in evidence
    assert ("shared_concept", "Angular") in evidence  # df 2 of 4: at most half


def test_combination_without_pairwise_evidence_is_dropped(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(
        _model_response(
            [
                _raw_idea("No Evidence Combo", [ARTICLE_B, "angular-frontend-patterns.md"]),
                _raw_idea("Single", [ARTICLE_D]),
            ]
        )
    )

    assert _run(settings, client) == 0
    names = [idea["name"] for idea in _published(settings)]
    assert names == ["Single"]
    assert _published(settings)[0]["pair_evidence"] == []

    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "No Evidence Combo: claims a Combination but the pair" in report
    assert "'angular-frontend-patterns.md' + 'streaming-data-with-apache-kafka.md' lacks qualifying evidence" in report


def test_concept_on_more_than_half_the_run_does_not_qualify(populated, ideas_settings):
    settings = ideas_settings()
    articles, index = _pair_index(settings)
    ids = {article.path: article.id for article in articles}

    # Apache Kafka now appears in A, B, and D: 3 of 4 articles, more than half.
    _add_concept_mention(settings, ids[ARTICLE_D], "Apache Kafka")

    _, index = _pair_index(settings)
    evidence = index.evidence_for(ids[ARTICLE_A], ids[ARTICLE_B])
    assert ("shared_concept", "Apache Kafka") not in {
        (item.kind, item.concept) for item in evidence
    }
    # The B-D pair now shares only the too-common concept: no evidence at all.
    assert index.evidence_for(ids[ARTICLE_B], ids[ARTICLE_D]) == ()

    client = FakeClient(_model_response([_raw_idea("Too Common", [ARTICLE_B, ARTICLE_D])]))
    assert _run(settings, client) == 0
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "Too Common: claims a Combination but the pair" in report
    assert "'long-article-for-chunking.md' + 'streaming-data-with-apache-kafka.md' lacks qualifying evidence" in report


def test_rare_shared_concept_qualifies(populated, ideas_settings):
    settings = ideas_settings()
    articles, _ = _pair_index(settings)
    ids = {article.path: article.id for article in articles}

    _add_concept_mention(settings, ids[ARTICLE_B], "Rust")
    _add_concept_mention(settings, ids[ARTICLE_D], "Rust")

    client = FakeClient(_model_response([_raw_idea("Rust Pair", [ARTICLE_B, ARTICLE_D])]))
    assert _run(settings, client) == 0
    idea = _published(settings)[0]
    assert [(item["kind"], item["concept"]) for item in idea["pair_evidence"]] == [
        ("shared_concept", "Rust")
    ]


def test_candidate_phrase_does_not_qualify(populated, ideas_settings):
    settings = ideas_settings()
    articles, _ = _pair_index(settings)
    ids = {article.path: article.id for article in articles}

    # A Candidate concept shared by two articles is metadata, never evidence.
    conn = database.connect(settings.paths.database_path)
    try:
        concept_id = database.upsert_concept(
            conn, "release pipeline", "candidate", ConceptStatus.CANDIDATE
        )
        for article_id in (ids[ARTICLE_B], ids[ARTICLE_D]):
            conn.execute(
                """
                INSERT INTO article_concepts
                    (article_id, concept_id, method, processing_version, frequency,
                     in_heading, salient, quotes)
                VALUES (?, ?, 'noun_phrase_tfidf', 'v1', 2, 0, 0, '[]')
                """,
                (article_id, concept_id),
            )
        conn.commit()
    finally:
        conn.close()

    client = FakeClient(_model_response([_raw_idea("Candidate Glue", [ARTICLE_B, ARTICLE_D])]))
    assert _run(settings, client) == 0
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "Candidate Glue: claims a Combination but the pair" in report


def test_semantic_similarity_at_threshold_qualifies_with_sections_and_score(
    populated, ideas_settings
):
    settings = ideas_settings()
    articles, _ = _pair_index(settings)
    ids = {article.path: article.id for article in articles}

    _add_semantic_row(settings, ids[ARTICLE_B], ids[ARTICLE_C], 0.61)

    client = FakeClient(_model_response([_raw_name_pair("Similar Pair", [ARTICLE_B, ARTICLE_C])]))
    assert _run(settings, client) == 0
    idea = _published(settings)[0]
    (item,) = idea["pair_evidence"]
    assert item["kind"] == "semantic_similarity"
    assert item["source_section"] == "## Persistence"
    assert item["target_section"] == "## Signals"
    assert item["score"] == 0.61

    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "semantic similarity: '## Persistence' / '## Signals' (score 0.61)" in report


def test_semantic_similarity_below_threshold_does_not_qualify(populated, ideas_settings):
    settings = ideas_settings()
    articles, _ = _pair_index(settings)
    ids = {article.path: article.id for article in articles}

    _add_semantic_row(settings, ids[ARTICLE_B], ids[ARTICLE_C], 0.4)  # below 0.55

    client = FakeClient(_model_response([_raw_name_pair("Weak Pair", [ARTICLE_B, ARTICLE_C])]))
    assert _run(settings, client) == 0
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "Weak Pair: claims a Combination but the pair" in report


def test_qualifying_pair_is_not_required_to_become_a_combination(populated, ideas_settings):
    """Evidence permits a Combination; the model is never forced to emit one."""
    settings = ideas_settings()
    client = FakeClient(_model_response([_raw_idea("Solo", [ARTICLE_A])]))

    assert _run(settings, client) == 0
    idea = _published(settings)[0]
    assert idea["articles"] == [ARTICLE_A]
    assert idea["pair_evidence"] == []
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "Solo (Single-article Idea)" in report


def _raw_name_pair(name: str, articles: list[str]) -> dict:
    return _raw_idea(name, articles)
