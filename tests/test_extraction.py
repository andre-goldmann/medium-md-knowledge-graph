"""Stage 4: concept and entity extraction."""

import pytest
import spacy

from knowledge.extraction.concepts import extract_candidate_mentions
from knowledge.extraction.entities import (
    NER_REJECTED_LABELS,
    build_nlp,
    extract_concept_mentions,
)
from knowledge.extraction.normalization import normalize_label, strip_markdown
from knowledge.graph.builder import run_pipeline
from knowledge.settings import ExtractionSettings
from knowledge.storage import database
from corpus_constants import ARTICLE_A


def test_ruler_matches_names_and_aliases(nlp, alias_index):
    text = "We pair Kafka with Postgres and K8s, guided by DDD and EDA."
    mentions = extract_concept_mentions([text], nlp, alias_index)
    assert mentions[0].ruler == {
        "Apache Kafka": 1,
        "PostgreSQL": 1,
        "Kubernetes": 1,
        "Domain-Driven Design": 1,
        "Event-Driven Architecture": 1,
    }


def test_ner_entity_outside_vocabulary_is_retained(nlp, alias_index):
    """General NER spans outside concepts.yaml are stored, not dropped by label."""

    class _InjectEnts:
        def __init__(self, base):
            self._base = base

        def pipe(self, texts, **kwargs):
            from spacy.tokens import Span

            token_specs = [
                [(0, 2, "ORG"), (6, 8, "PERSON")],
            ]
            for text, ent_specs in zip(texts, token_specs):
                doc = self._base(text)
                ents = [Span(doc, start, end, label=label) for start, end, label in ent_specs]
                doc.ents = ents
                yield doc

    text = "Acme Corp expanded in 2025 when Jane Doe joined."
    mentions = extract_concept_mentions([text], _InjectEnts(nlp), alias_index)
    assert mentions[0].ner == {"Acme Corp": 1, "Jane Doe": 1}
    assert mentions[0].ruler == {}


def test_ner_rejects_numeric_date_labels(nlp, alias_index):
    class _InjectEnts:
        def __init__(self, base):
            self._base = base

        def pipe(self, texts, **kwargs):
            from spacy.tokens import Span

            for text in texts:
                doc = self._base(text)
                assert "DATE" in NER_REJECTED_LABELS
                doc.ents = [Span(doc, 0, 1, "DATE")]
                yield doc

    mentions = extract_concept_mentions(["2025 grows"], _InjectEnts(nlp), alias_index)
    assert mentions[0].ner == {}


def test_ruler_matches_hyphenated_names(nlp, alias_index):
    mentions = extract_concept_mentions(
        ["Domain-Driven Design and Event-Driven Architecture"], nlp, alias_index
    )
    assert mentions[0].ruler == {"Domain-Driven Design": 1, "Event-Driven Architecture": 1}


def test_entity_ruler_inserted_before_ner_with_overwrite(vocabulary):
    try:
        base = spacy.load("en_core_web_sm")
    except OSError:
        pytest.skip("en_core_web_sm is not provisioned")
    pipeline = build_nlp(ExtractionSettings(), vocabulary, base_nlp=base)
    assert "entity_ruler" in pipeline.pipe_names
    assert pipeline.pipe_names.index("entity_ruler") < pipeline.pipe_names.index("ner")
    assert pipeline.get_pipe("entity_ruler").overwrite is True


def test_strip_markdown_removes_markup_and_code():
    stripped = strip_markdown(
        "## Head\n\n**Bold** and [linked](https://x.y) text.\n\n```py\ncode()\n```\n\n- item one\n> quoted"
    )
    assert "Bold and linked text." in stripped
    assert "code()" not in stripped
    assert "```" not in stripped
    assert "https://x.y" not in stripped


def test_alias_normalization(alias_index):
    assert alias_index[normalize_label("Kafka")] == "Apache Kafka"
    assert alias_index[normalize_label("k8s")] == "Kubernetes"
    assert alias_index[normalize_label("Postgres")] == "PostgreSQL"
    assert alias_index[normalize_label("DDD")] == "Domain-Driven Design"
    assert alias_index[normalize_label("event-driven-architecture")] == "Event-Driven Architecture"


def test_noun_phrase_candidates_pass_filters(nlp, alias_index):
    texts = [
        "Kafka handles the event flow.",
        "Kafka handles the event flow.",
        "The release pipeline ships nightly snapshots.",
        "A release pipeline ships nightly snapshots today.",
    ]
    candidates, _ = extract_candidate_mentions(texts, nlp, alias_index, max_candidates=10)
    names = [candidate.name for candidate in candidates]
    assert "kafka" not in names  # known vocabulary never becomes a candidate
    assert "release pipeline ships" in names
    by_name = {candidate.name: candidate for candidate in candidates}
    assert by_name["release pipeline ships"].frequency == 2


def test_candidate_cap_is_respected(nlp, alias_index):
    texts = ["alpha beta gamma delta epsilon zeta eta theta", "alpha beta gamma delta epsilon zeta eta theta"]
    candidates, _ = extract_candidate_mentions(texts, nlp, alias_index, max_candidates=2)
    assert len(candidates) <= 2


def test_candidate_mentions_are_per_chunk(nlp, alias_index):
    texts = [
        "The release pipeline ships nightly snapshots.",
        "A release pipeline ships nightly snapshots today.",
    ]
    _, per_text = extract_candidate_mentions(texts, nlp, alias_index, 10)
    assert per_text[0].get("release pipeline ships") == 1
    assert per_text[1].get("release pipeline ships") == 1


def test_pipeline_stores_approved_and_candidate_concepts(
    settings, corpus, nlp, fake_encode, tokenizer
):
    run_stats = run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    assert run_stats.candidate_concepts > 0
    conn = database.connect(settings.paths.database_path)
    try:
        ruler_names = {
            row["name"]
            for row in conn.execute(
                "SELECT DISTINCT c.name FROM chunk_concepts cc"
                " JOIN concepts c ON c.id = cc.concept_id WHERE cc.method = 'spacy_entity_ruler'"
            )
        }
        candidates = conn.execute(
            "SELECT name, category, status FROM concepts WHERE status = 'candidate'"
        ).fetchall()
    finally:
        conn.close()
    assert {
        "Apache Kafka",
        "Domain-Driven Design",
        "Event-Driven Architecture",
        "PostgreSQL",
    } <= ruler_names
    assert candidates
    assert all(row["category"] == "candidate" for row in candidates)


def test_frontmatter_tags_become_article_mentions(settings, corpus, nlp, fake_encode, tokenizer):
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    conn = database.connect(settings.paths.database_path)
    try:
        rows = conn.execute(
            "SELECT c.name FROM article_concepts ac"
            " JOIN concepts c ON c.id = ac.concept_id"
            " JOIN articles a ON a.id = ac.article_id"
            " WHERE a.path = ? AND ac.method = 'frontmatter_tag'",
            (ARTICLE_A,),
        ).fetchall()
        unmatched = conn.execute(
            "SELECT COUNT(*) AS n FROM concepts WHERE name LIKE '%unmatched%'"
        ).fetchone()["n"]
    finally:
        conn.close()
    assert {row["name"] for row in rows} == {
        "Microservices",
        "Apache Kafka",
        "Event-Driven Architecture",
    }
    assert unmatched == 0  # the unmatched tag stays inert


# ---------------------------------------------------------------------------
# Vocabulary boundaries: filenames and wiki-link targets are not concepts (#69)


def test_filename_prefix_does_not_match_a_vocabulary_concept(matchers):
    """'Angular' must not match inside the filename 'angular-frontend-patterns'."""
    from knowledge.extraction.vocab_match import find_mentions

    text = "Read [[angular-frontend-patterns frontend architecture]] for details."
    surfaces = [mention.surface for mention in find_mentions(text, matchers)]
    assert surfaces == []


def test_vocabulary_still_matches_hyphen_interchange_and_trailing_dash(matchers):
    """Hyphen/space interchange and dash-separated mentions still match."""
    from knowledge.extraction.vocab_match import find_mentions

    surfaces = [
        mention.surface
        for mention in find_mentions("the Apache-Kafka broker and Kafka - the good parts", matchers)
    ]
    assert any("Kafka" in surface for surface in surfaces)


def test_compound_adjectives_never_match_a_concept_head(matchers):
    """A hyphenated continuation is locally indistinguishable from a filename
    slug ("kafka-ops-01.md" vs "Kafka-based"); the pipeline favours precision
    — false mentions create false shared-concept relationships — so compound
    heads yield no evidence. Filename prefixes stay blocked, hyphen/space
    interchange still matches (#69)."""
    from knowledge.extraction.vocab_match import find_mentions

    text = "Kafka-based streaming platforms scale well. Kubernetes-backed jobs run nightly."
    surfaces = [mention.surface for mention in find_mentions(text, matchers)]
    assert surfaces == []
