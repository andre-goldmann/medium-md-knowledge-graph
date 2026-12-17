"""Stage 6: chunk similarity aggregation and relationship synthesis."""

import numpy as np
import pytest

from knowledge.embeddings.similarity import (
    ArticlePairMatches,
    ChunkMatch,
    ChunkMeta,
    compute_article_pair_matches,
)
from knowledge.graph.relationships import (
    EXPLICIT_LINK,
    RELATED_TO,
    SEMANTICALLY_SIMILAR,
    SHARES_CONCEPT,
    ConceptMentionStats,
    LinkEvidence,
    build_relationships,
    concept_idf,
    is_generic_concept,
    related_score,
    synthesize_related_reasons,
)
from knowledge.graph.run_stats import RunStats
from knowledge.graph.stages import collect_article_vocabulary_mentions, stage_relationships
from knowledge.storage import database
from knowledge.storage.records import ConceptStatus, ExtractionMethod
from knowledge.settings import (
    ConceptAnalysisSettings,
    MultiConceptRuleSettings,
    OverlapRuleSettings,
    RelatedToSettings,
    RelationshipsSettings,
    SharesConceptSettings,
    SimilarToSettings,
)


def make_settings(
    *,
    salient_min_count: int = 2,
    generic_df_ratio: float = 0.5,
    minimum_idf_sum: float = 1.2,
    minimum_specific_concepts: int = 2,
    related_semantic: float = 0.75,
    overlap_semantic: float = 0.7,
    overlap_idf: float = 1.5,
    multi_semantic: float = 0.5,
    multi_shared: int = 2,
    multi_idf: float | None = None,
    article_similarity: float = 0.85,
) -> RelationshipsSettings:
    return RelationshipsSettings(
        top_k_chunk_matches=3,
        concepts=ConceptAnalysisSettings(
            salient_min_count=salient_min_count, generic_df_ratio=generic_df_ratio
        ),
        shares_concept=SharesConceptSettings(
            minimum_idf_sum=minimum_idf_sum,
            minimum_specific_concepts=minimum_specific_concepts,
        ),
        related_to=RelatedToSettings(
            minimum_semantic_similarity=related_semantic,
            overlap_rule=OverlapRuleSettings(
                minimum_semantic_similarity=overlap_semantic, minimum_idf_sum=overlap_idf
            ),
            multi_concept_rule=MultiConceptRuleSettings(
                minimum_semantic_similarity=multi_semantic,
                minimum_shared_concepts=multi_shared,
                minimum_idf_sum=overlap_idf if multi_idf is None else multi_idf,
            ),
        ),
        similar_to=SimilarToSettings(
            minimum_chunk_similarity=0.5, minimum_article_similarity=article_similarity
        ),
    )


RT = make_settings(related_semantic=0.75, article_similarity=0.85)


def _stats(frequency=2, in_heading=False, salient=True, quotes=()):
    return ConceptMentionStats(
        frequency=frequency, in_heading=in_heading, salient=salient, quotes=tuple(quotes)
    )


def _details(concepts, **kwargs):
    return {name: _stats(**kwargs) for name in concepts}


def _pair(score=0.9, matches=None):
    return ArticlePairMatches(
        article_a_id=1,
        article_b_id=2,
        article_score=score,
        raw_score=score,
        matches=matches
        or [ChunkMatch(1, 2, score, "A > Kafka", "B > Kafka")],
    )


def test_chunk_matches_top_k_mean():
    matrix = np.array(
        [
            [1.0, 0.0],
            [1.0, 0.0],
            [0.6, 0.8],
            [0.0, 1.0],
        ],
        dtype=np.float32,
    )
    meta = [
        ChunkMeta(1, 1, "A > X"),
        ChunkMeta(2, 2, "B > X"),
        ChunkMeta(3, 2, "B > Y"),
        ChunkMeta(4, 3, "C > X"),
    ]
    top1 = {(p.article_a_id, p.article_b_id): p for p in compute_article_pair_matches(matrix, meta, top_k=1, threshold=0.5)}
    assert top1[(1, 2)].article_score == pytest.approx(1.0)
    top2 = {(p.article_a_id, p.article_b_id): p for p in compute_article_pair_matches(matrix, meta, top_k=2, threshold=0.5)}
    assert top2[(1, 2)].article_score == pytest.approx((1.0 + 0.6) / 2)
    best = top2[(1, 2)].matches[0]
    assert (best.source_chunk_id, best.target_chunk_id) == (1, 2)
    assert best.score == pytest.approx(1.0)
    assert best.source_heading_path == "A > X"
    assert best.target_heading_path == "B > X"
    # zero-similarity pairs exist with a raw score but no thresholded evidence
    assert top2[(1, 3)].raw_score == pytest.approx(0.0)
    assert top2[(1, 3)].matches == []
    assert top2[(1, 3)].article_score == 0.0
    assert all(p.article_a_id < p.article_b_id for p in top2.values())


def test_chunk_evidence_threshold_does_not_gate_article_score():
    """Sub-threshold chunk matches still count toward the raw article score."""
    a = np.array([1.0, 0.0], dtype=np.float32)
    b_strong = np.array([0.7, np.sqrt(1 - 0.7**2)], dtype=np.float32)  # dot 0.7
    b_weak = np.array([0.3, np.sqrt(1 - 0.3**2)], dtype=np.float32)  # dot 0.3
    matrix = np.stack([a, b_strong, b_weak])
    meta = [ChunkMeta(1, 1, "A > X"), ChunkMeta(2, 2, "B > X"), ChunkMeta(3, 2, "B > Y")]
    (pair,) = compute_article_pair_matches(matrix, meta, top_k=2, threshold=0.5)
    # Evidence keeps only the match above the chunk threshold...
    assert [m.score for m in pair.matches] == pytest.approx([0.7])
    assert pair.article_score == pytest.approx(0.7)
    # ...but the article score is the raw top-k mean, so the 0.45-class
    # multi-concept rule stays reachable for such pairs.
    assert pair.raw_score == pytest.approx((0.7 + 0.3) / 2)


def test_chunk_matches_aggregate_interleaved_chunk_ids():
    """One unordered article pair must not split when chunk ids interleave."""
    unit = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)
    matrix = np.stack([unit, unit, unit, unit])
    meta = [
        ChunkMeta(1, 1, "Art1 > A"),
        ChunkMeta(2, 2, "Art2 > A"),
        ChunkMeta(3, 1, "Art1 > B"),
        ChunkMeta(4, 2, "Art2 > B"),
    ]
    pairs = compute_article_pair_matches(matrix, meta, top_k=3, threshold=0.5)
    assert len(pairs) == 1
    pair = pairs[0]
    assert (pair.article_a_id, pair.article_b_id) == (1, 2)
    assert pair.article_score == pytest.approx(1.0)
    assert pair.raw_score == pytest.approx(1.0)
    assert len(pair.matches) == 3
    for match in pair.matches:
        assert match.source_heading_path.startswith("Art1")
        assert match.target_heading_path.startswith("Art2")


def test_chunk_matches_retain_only_top_k_per_pair_in_memory():
    """Scoring keeps at most top_k heap entries per article pair."""
    unit = np.array([1.0, 0.0, 0.0, 0.0, 0.0], dtype=np.float32)
    matrix = np.stack([unit, unit, unit, unit, unit, unit])
    meta = [ChunkMeta(index, 1 if index % 2 else 2, f"H{index}") for index in range(1, 7)]
    pairs = compute_article_pair_matches(matrix, meta, top_k=2, threshold=0.5)
    assert len(pairs) == 1
    assert len(pairs[0].matches) == 2


def test_chunk_matches_respect_threshold():
    matrix = np.array([[1.0, 0.0], [0.71, 0.71]], dtype=np.float32)
    meta = [ChunkMeta(1, 1, "A > X"), ChunkMeta(2, 2, "B > X")]
    pairs = compute_article_pair_matches(matrix, meta, top_k=3, threshold=0.72)
    # No evidence above the cutoff, but the raw pair score still exists.
    assert len(pairs) == 1
    assert pairs[0].matches == []
    assert pairs[0].article_score == 0.0
    assert pairs[0].raw_score == pytest.approx(0.71)
    assert len(compute_article_pair_matches(matrix, meta, top_k=3, threshold=0.7)) == 1


# ---------------------------------------------------------------------------
# IDF helpers


def test_concept_idf_and_genericity():
    assert concept_idf(4, 4) == pytest.approx(0.0)
    assert concept_idf(1, 4) == pytest.approx(np.log(4))
    assert concept_idf(0, 4) == 0.0
    assert is_generic_concept(3, 4, 0.5) is True  # 0.75 > 0.5
    assert is_generic_concept(2, 4, 0.5) is False  # exactly 0.5 is not generic
    assert is_generic_concept(0, 4, 0.5) is False


def test_conceptless_articles_count_in_corpus_statistics(settings):
    """N is every stored article, not only those with approved mentions."""
    conn = database.connect(":memory:")
    try:
        database.initialize_schema(conn)
        ids = [
            database.upsert_article(conn, f"a{index}.md", f"h{index}", title=f"A{index}")
            for index in range(10)
        ]
        kafka = database.upsert_concept(conn, "Apache Kafka", "technology", ConceptStatus.APPROVED)
        database.replace_article_mentions(
            conn, ids[0], [(kafka, 3, False, True, ["kafka here"])], [], "v1"
        )
        database.replace_article_mentions(
            conn, ids[1], [(kafka, 3, False, True, ["kafka there"])], [], "v1"
        )
        stage_relationships(
            conn, settings, [], np.zeros((0, 1), dtype=np.float32), "m", "v1", RunStats()
        )
        shares = database.list_relationships(conn, SHARES_CONCEPT)
        assert len(shares) == 1
        shared = next(item for item in shares[0]["evidence"] if item["type"] == "SHARED_CONCEPT")
        assert shared["concept"] == "Apache Kafka"
        assert shared["idf"] == pytest.approx(np.log(5), rel=1e-3)
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# SHARES_CONCEPT


def test_shares_concept_uses_idf_weighted_jaccard():
    # 4 articles; "B" df=2 (idf ln 2), "C" df=2, "D" df=1 (idf ln 4)
    details = {
        1: _details({"B", "C"}),
        2: _details({"B", "C", "D"}),
        3: _details({"Z"}),
        4: _details({"W"}),
    }
    records = build_relationships([], details, [], RT, "v1")
    share = [r for r in records if r.relationship_type == SHARES_CONCEPT]
    assert len(share) == 1
    record = share[0]
    assert (record.source_id, record.target_id) == (1, 2)
    inter = 2 * np.log(2)
    union = 2 * np.log(2) + np.log(4)
    assert record.score == pytest.approx(inter / union, rel=1e-3)
    shared_names = {e["concept"] for e in record.evidence if e["type"] == "SHARED_CONCEPT"}
    assert shared_names == {"B", "C"}
    assert record.extraction_method == "idf_weighted_salient_concepts"


def test_shares_concept_evidence_keeps_every_shared_concept():
    """Identity of every specific shared concept is persisted; quotes stay capped."""
    names = ("A", "B", "C", "D", "E", "F")
    details = {
        1: {name: _stats(quotes=(f"{name} in a",)) for name in names},
        2: {name: _stats(quotes=(f"{name} in b",)) for name in names},
        3: _details({"Z"}),
        4: _details({"W"}),
    }
    records = build_relationships([], details, [], RT, "v1")
    share = next(record for record in records if record.relationship_type == SHARES_CONCEPT)
    shared = [item for item in share.evidence if item["type"] == "SHARED_CONCEPT"]
    assert {item["concept"] for item in shared} == set(names)
    quoted = [item["concept"] for item in shared if "source_quotes" in item]
    assert len(quoted) == 5
    assert "F" not in quoted


def test_shares_concept_ignores_generic_concepts():
    # "X" appears in 3 of 4 articles -> generic; only article 3 and 4 share it.
    details = {
        1: _details({"X"}),
        2: _details({"X"}),
        3: _details({"X"}),
        4: _details({"X", "Y"}),
    }
    records = build_relationships([], details, [], RT, "v1")
    share = [r for r in records if r.relationship_type == SHARES_CONCEPT]
    assert share == []  # "Y" only salient in article 4, no specific overlap
    assert not any(r.relationship_type == RELATED_TO for r in records)
    # Diagnostics still report the generic overlap for calibration.
    _, diagnostics = build_relationships([], details, [], RT, "v1", return_diagnostics=True)
    diag_12 = next(d for d in diagnostics if (d["source_id"], d["target_id"]) == (1, 2))
    assert diag_12["specific_shared"] == []
    assert diag_12["generic_shared"] == ["X"]


def test_single_mention_concepts_do_not_drive_edges():
    """One passing mention is not salient; it must not produce edges."""
    details = {
        1: {  # "B" mentioned once, not in a heading -> not salient
            "B": ConceptMentionStats(frequency=1, in_heading=False, salient=False),
            "A": _stats(),
        },
        2: {
            "B": ConceptMentionStats(frequency=1, in_heading=False, salient=False),
            "C": _stats(),
        },
    }
    records = build_relationships([], details, [], RT, "v1")
    assert records == []


# ---------------------------------------------------------------------------
# Semantic channels


def test_semantic_channel_thresholds():
    # 4 articles so a concept shared by 2 (df=2/4=0.5) stays specific.
    details = {1: _details({"X"}), 2: _details({"X"}), 3: _details({"Z"}), 4: _details({"W"})}
    settings = make_settings(overlap_semantic=0.7, overlap_idf=0.5)
    records = build_relationships([_pair(score=0.9)], details, [], settings, "v1")
    types = {r.relationship_type for r in records}
    assert SEMANTICALLY_SIMILAR in types  # 0.9 >= 0.85
    assert RELATED_TO in types  # 0.9 >= 0.75

    records = build_relationships([_pair(score=0.8)], details, [], settings, "v1")
    types = {r.relationship_type for r in records}
    assert SEMANTICALLY_SIMILAR not in types  # 0.8 < 0.85
    assert RELATED_TO in types  # 0.8 >= 0.75

    records = build_relationships([_pair(score=0.7)], details, [], settings, "v1")
    # 0.7 fires only the overlap rule (>= 0.7 semantic, IDF sum ln(2) >= 0.5)
    related = [r for r in records if r.relationship_type == RELATED_TO]
    assert len(related) == 1
    rule = next(e for e in related[0].evidence if e["type"] == "RULE")
    assert rule["rules"] == ["specific_concepts_plus_similarity"]
    assert SEMANTICALLY_SIMILAR not in {r.relationship_type for r in records}


def test_semantic_evidence_sections_follow_source_target_articles():
    """source_section must belong to source_id after canonical pair orientation."""
    pair = ArticlePairMatches(
        article_a_id=1,
        article_b_id=2,
        article_score=0.91,
        raw_score=0.91,
        matches=[
            ChunkMatch(11, 2, 0.91, "Older article > Section", "Newer article > Section"),
        ],
    )
    details = {1: _details({"X"}), 2: _details({"X"}), 3: _details({"Z"}), 4: _details({"W"})}
    records = build_relationships([pair], details, [], make_settings(), "v1")
    related = next(r for r in records if r.relationship_type == RELATED_TO)
    semantic = next(e for e in related.evidence if e["type"] == "SEMANTIC_SIMILARITY")
    assert related.source_id == 1
    assert semantic["source_section"] == "Older article > Section"
    assert semantic["target_section"] == "Newer article > Section"


def test_semantic_evidence_cites_section_headings():
    pair = _pair(
        score=0.9,
        matches=[
            ChunkMatch(1, 2, 0.9, "A > Kafka integration", "B > Kafka integration"),
            ChunkMatch(3, 4, 0.88, "A > Operations", "B > Persistence"),
        ],
    )
    details = {1: _details({"X"}), 2: _details({"X"}), 3: _details({"Z"}), 4: _details({"W"})}
    records = build_relationships([pair], details, [], make_settings(), "v1")
    related = next(r for r in records if r.relationship_type == RELATED_TO)
    semantic = [e for e in related.evidence if e["type"] == "SEMANTIC_SIMILARITY"]
    assert semantic[0]["source_section"] == "A > Kafka integration"
    assert semantic[0]["target_section"] == "B > Kafka integration"
    assert semantic[0]["score"] == pytest.approx(0.9)
    similar = next(r for r in records if r.relationship_type == SEMANTICALLY_SIMILAR)
    assert similar.extraction_method == "minilm_chunk_cosine"


# ---------------------------------------------------------------------------
# Tiered RELATED_TO rules


def test_multi_concept_overlap_rule_fires_below_strong_semantic():
    settings = make_settings(
        related_semantic=0.9,
        overlap_semantic=0.8,
        overlap_idf=6.0,  # unreachable
        multi_semantic=0.5,
        multi_shared=3,
        multi_idf=1.0,
    )
    # 4 articles; three shared specific concepts with idf ln(4/2)=ln2 each
    details = {1: _details({"A", "B", "C"}), 2: _details({"A", "B", "C"}), 3: _details({"Z"}), 4: _details({"W"})}
    records = build_relationships([_pair(score=0.6)], details, [], settings, "v1")
    related = [r for r in records if r.relationship_type == RELATED_TO]
    assert len(related) == 1
    rule = next(e for e in related[0].evidence if e["type"] == "RULE")
    assert rule["rules"] == ["multi_concept_overlap"]
    assert not any(r.relationship_type == SEMANTICALLY_SIMILAR for r in records)


def test_no_rules_fire_below_all_thresholds():
    settings = make_settings(
        related_semantic=0.9, overlap_semantic=0.8, overlap_idf=50.0, multi_semantic=0.8
    )
    details = {1: _details({"A", "B"}), 2: _details({"A", "B"}), 3: _details({"Z"}), 4: _details({"W"})}
    records = build_relationships([_pair(score=0.5)], details, [], settings, "v1")
    assert not any(r.relationship_type in {RELATED_TO, SEMANTICALLY_SIMILAR} for r in records)
    # SHARES_CONCEPT still fires concept-only (idf sum 2*ln(2) >= 1.2, 2 concepts)
    assert any(r.relationship_type == SHARES_CONCEPT for r in records)


def test_related_score_formula():
    overlap = type("O", (), {"specific_idf_sum": 6.0})()
    assert related_score(semantic_score=1.0, overlap=overlap, explicit_link=False) == pytest.approx(1.0)
    assert related_score(semantic_score=0.5, overlap=overlap, explicit_link=False) == pytest.approx(0.7)
    assert related_score(semantic_score=0.0, overlap=overlap, explicit_link=True) == pytest.approx(1.0)
    assert related_score(semantic_score=0.0, overlap=overlap, explicit_link=False) == pytest.approx(0.4)


def test_synthesize_related_reasons_pure_function():
    from knowledge.graph.relationships import ConceptOverlap

    overlap = ConceptOverlap(specific=("A", "B", "C"), generic=(), specific_idf_sum=3.0, idf_weighted_jaccard=0.4)
    settings = make_settings(overlap_semantic=0.55, overlap_idf=2.5, multi_semantic=0.45, multi_shared=3)
    assert synthesize_related_reasons(explicit_link=False, semantic_score=0.6, overlap=overlap, related_settings=settings.related_to) == [
        "specific_concepts_plus_similarity",
        "multi_concept_overlap",
    ]
    assert synthesize_related_reasons(explicit_link=False, semantic_score=0.5, overlap=overlap, related_settings=settings.related_to) == [
        "multi_concept_overlap"
    ]
    assert synthesize_related_reasons(explicit_link=False, semantic_score=0.1, overlap=overlap, related_settings=settings.related_to) == []


# ---------------------------------------------------------------------------
# Explicit links


def test_links_to_is_directional_and_related_to_is_canonical():
    links = [LinkEvidence(article_id=5, target_article_id=2, link_type="wiki_link", target="b", label="B")]
    records = build_relationships([], {}, links, RT, "v1")
    link_rows = [r for r in records if r.relationship_type == EXPLICIT_LINK]
    assert [(r.source_id, r.target_id) for r in link_rows] == [(5, 2)]
    related = [r for r in records if r.relationship_type == RELATED_TO]
    assert [(r.source_id, r.target_id) for r in related] == [(2, 5)]
    explicit_items = [e for e in related[0].evidence if e["type"] == "EXPLICIT_LINK"]
    assert explicit_items and explicit_items[0]["label"] == "B"
    assert related[0].score == pytest.approx(0.6)


def test_related_to_evidence_lists_every_channel():
    pair = _pair(score=0.92)
    details = {
        1: _details({"X"}, quotes=("X is mentioned here verbatim.",)),
        2: _details({"X"}),
        3: _details({"Z"}),
        4: _details({"W"}),
    }
    links = [LinkEvidence(article_id=1, target_article_id=2, link_type="markdown_link", target="b.md", label="B")]
    records = build_relationships([pair], details, links, make_settings(), "v1")
    related = next(r for r in records if r.relationship_type == RELATED_TO)
    assert {e["type"] for e in related.evidence} == {
        "EXPLICIT_LINK",
        "SHARED_CONCEPT",
        "SEMANTIC_SIMILARITY",
        "RULE",
    }
    shared = next(e for e in related.evidence if e["type"] == "SHARED_CONCEPT")
    assert shared["source_quotes"] == ["X is mentioned here verbatim."]


def test_relationships_carry_contract_fields():
    details = {
        1: _details({"X"}),
        2: _details({"X"}),
        3: _details({"Z"}),
        4: _details({"W"}),
    }
    records = build_relationships([_pair()], details, [], make_settings(), "v9")
    assert records
    for record in records:
        assert record.evidence
        assert record.extraction_method
        assert record.processing_version == "v9"
        assert record.source_id < record.target_id or record.relationship_type == EXPLICIT_LINK


def test_disjoint_concepts_produce_no_edges():
    assert build_relationships([], {1: _details({"A"}), 2: _details({"B"})}, [], RT, "v1") == []


def test_return_diagnostics_reports_all_pairs():
    details = {1: _details({"A", "B"}), 2: _details({"A", "B"}), 3: _details({"Z"}), 4: _details({"W"})}
    records, diagnostics = build_relationships(
        [_pair(score=0.6)], details, [], RT, "v1", return_diagnostics=True
    )
    assert {(d["source_id"], d["target_id"]) for d in diagnostics} == {(1, 2), (1, 3), (1, 4), (2, 3), (2, 4), (3, 4)}
    diag_12 = next(d for d in diagnostics if (d["source_id"], d["target_id"]) == (1, 2))
    assert diag_12["specific_shared"] == ["A", "B"]
    assert diag_12["semantic_score"] == pytest.approx(0.6)
    diag_34 = next(d for d in diagnostics if (d["source_id"], d["target_id"]) == (3, 4))
    assert diag_34["specific_shared"] == []
    assert diag_34["fired_rules"] == []


# ---------------------------------------------------------------------------
# Vocabulary mention collection (stage helper)


def test_collect_article_vocabulary_mentions_salience_and_quotes():
    from knowledge.extraction.vocab_match import build_matchers
    from knowledge.ingestion.markdown_parser import parse_article
    from knowledge.extraction.normalization import ConceptSpec

    vocabulary = [
        ConceptSpec(name="Apache Kafka", category="technology", aliases=("Kafka",)),
        ConceptSpec(name="Docker", category="technology", aliases=()),
    ]
    matchers = build_matchers(vocabulary)
    text = (
        "# Streaming with Kafka\n"
        "\n"
        "Kafka handles the event stream. Docker packages the services.\n"
        "\n"
        "Kafka again in the second paragraph.\n"
    )
    parsed = parse_article("streaming.md", text)
    result = collect_article_vocabulary_mentions(parsed, matchers, salient_min_count=2, raw_text=text)
    kafka = result["Apache Kafka"]
    assert kafka["frequency"] == 3  # title + two paragraphs
    assert kafka["in_heading"] is True
    assert kafka["salient"] is True
    # Title hits come first in document order; both quotes are verbatim.
    assert kafka["quotes"][0] == "Streaming with Kafka"
    assert "Kafka handles the event stream." in kafka["quotes"]
    docker = result["Docker"]
    assert docker["frequency"] == 1
    assert docker["salient"] is False  # single passing mention
    assert docker["quotes"] == ["Docker packages the services."]


# ---------------------------------------------------------------------------
# Pair indexing (quartic runtime regression, #67)


class _CountingSequence(list):
    """A list that counts how often it is iterated — a proxy for the linear
    scans that made dense synthesis O(N⁴)."""

    def __init__(self, items):
        super().__init__(items)
        self.iterations = 0

    def __iter__(self):
        self.iterations += 1
        return super().__iter__()


def test_synthesis_indexes_pairs_and_links_instead_of_rescanning():
    """Dense pair results are indexed by canonical pair once; the per-pair
    loop does dictionary lookups, never a rescan of matches or links (#67)."""
    details = {1: _details({"X"}), 2: _details({"X"}), 3: _details({"Z"}), 4: _details({"W"})}
    dense_matches = [
        ArticlePairMatches(
            article_a_id=source,
            article_b_id=target,
            article_score=0.9,
            raw_score=0.9,
            matches=[ChunkMatch(source, target, 0.9, f"A{source} > S", f"A{target} > S")],
        )
        for source, target in [(1, 2), (1, 3), (1, 4), (2, 3), (2, 4), (3, 4)]
    ]
    links = [
        LinkEvidence(article_id=1, target_article_id=2, link_type="markdown_link", target="b.md", label="B"),
        LinkEvidence(article_id=3, target_article_id=4, link_type="wiki_link", target="d.md", label="D"),
    ]
    counted_matches = _CountingSequence(dense_matches)
    counted_links = _CountingSequence(links)

    records = build_relationships(
        counted_matches, details, counted_links, make_settings(minimum_idf_sum=0.5), "v1"
    )

    # All four channels still fire on the dense corpus.
    assert {r.relationship_type for r in records} >= {
        RELATED_TO,
        SEMANTICALLY_SIMILAR,
        SHARES_CONCEPT,
        EXPLICIT_LINK,
    }
    explicit = [r for r in records if r.relationship_type == EXPLICIT_LINK]
    assert {(r.source_id, r.target_id) for r in explicit} == {(1, 2), (3, 4)}
    # One upfront pass each: the canonical pair set and the pair indexes. The
    # old code rescanned matches and links once per Article pair (6 extra
    # iterations each here).
    assert counted_matches.iterations <= 2
    assert counted_links.iterations <= 2


def test_synthesis_keeps_first_pair_match_for_a_duplicated_pair():
    """A duplicated canonical pair keeps the first match, as the linear scan did."""
    first = _pair(score=0.99)
    duplicate = ArticlePairMatches(
        article_a_id=2,
        article_b_id=1,  # reversed order, same canonical pair (1, 2)
        article_score=0.5,
        raw_score=0.5,
        matches=[ChunkMatch(2, 1, 0.5, "B > S", "A > S")],
    )
    details = {1: _details({"X"}), 2: _details({"X"}), 3: _details({"Z"}), 4: _details({"W"})}
    records = build_relationships([first, duplicate], details, [], make_settings(), "v1")
    similar = next(r for r in records if r.relationship_type == SEMANTICALLY_SIMILAR)
    assert similar.score == pytest.approx(0.99)
