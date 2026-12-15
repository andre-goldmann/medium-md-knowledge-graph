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
    LinkEvidence,
    build_relationships,
)
from knowledge.settings import RelatedToSettings, SimilarToSettings

RT = RelatedToSettings(minimum_semantic_similarity=0.75, minimum_shared_concepts=1)
ST = SimilarToSettings(minimum_chunk_similarity=0.5, minimum_article_similarity=0.85)


def _pair(score=0.9, matches=None):
    return ArticlePairMatches(
        article_a_id=1,
        article_b_id=2,
        article_score=score,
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
    # only cross-article matches count
    assert (1, 3) not in top2  # A vs C share nothing above the threshold
    assert all(p.article_a_id < p.article_b_id for p in top2.values())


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
    assert compute_article_pair_matches(matrix, meta, top_k=3, threshold=0.72) == []
    assert len(compute_article_pair_matches(matrix, meta, top_k=3, threshold=0.7)) == 1


def test_shares_concept_uses_jaccard_and_lists_shared_names():
    records = build_relationships([], {1: {"A", "B", "C"}, 2: {"B", "C", "D"}}, [], RT, ST, "v1")
    share = [r for r in records if r.relationship_type == SHARES_CONCEPT]
    assert len(share) == 1
    record = share[0]
    assert (record.source_id, record.target_id) == (1, 2)
    assert record.score == pytest.approx(2 / 4)
    assert {"type": "SHARED_CONCEPT", "concept": "B"} in record.evidence
    assert {"type": "SHARED_CONCEPT", "concept": "C"} in record.evidence
    assert record.extraction_method == "concept_jaccard"
    assert record.processing_version == "v1"


def test_links_to_is_directional_and_related_to_is_canonical():
    links = [LinkEvidence(article_id=5, target_article_id=2, link_type="wiki_link", target="b", label="B")]
    records = build_relationships([], {}, links, RT, ST, "v1")
    link_rows = [r for r in records if r.relationship_type == EXPLICIT_LINK]
    assert [(r.source_id, r.target_id) for r in link_rows] == [(5, 2)]
    related = [r for r in records if r.relationship_type == RELATED_TO]
    assert [(r.source_id, r.target_id) for r in related] == [(2, 5)]
    assert related[0].evidence[0]["type"] == "EXPLICIT_LINK"
    assert related[0].evidence[0]["label"] == "B"
    assert related[0].score == pytest.approx(1.0)


def test_semantic_channel_thresholds():
    records = build_relationships([_pair(score=0.9)], {}, [], RT, ST, "v1")
    types = {r.relationship_type for r in records}
    assert SEMANTICALLY_SIMILAR in types  # 0.9 >= 0.85
    assert RELATED_TO in types  # 0.9 >= 0.75

    records = build_relationships([_pair(score=0.8)], {}, [], RT, ST, "v1")
    types = {r.relationship_type for r in records}
    assert SEMANTICALLY_SIMILAR not in types  # 0.8 < 0.85
    assert RELATED_TO in types  # 0.8 >= 0.75

    records = build_relationships([_pair(score=0.7)], {}, [], RT, ST, "v1")
    assert not any(r.relationship_type in {RELATED_TO, SEMANTICALLY_SIMILAR} for r in records)


def test_semantic_evidence_sections_follow_source_target_articles():
    """source_section must belong to source_id after canonical pair orientation."""
    pair = ArticlePairMatches(
        article_a_id=1,
        article_b_id=2,
        article_score=0.91,
        matches=[
            ChunkMatch(11, 2, 0.91, "Older article > Section", "Newer article > Section"),
        ],
    )
    records = build_relationships([pair], {}, [], RT, ST, "v1")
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
    records = build_relationships([pair], {}, [], RT, ST, "v1")
    related = next(r for r in records if r.relationship_type == RELATED_TO)
    semantic = [e for e in related.evidence if e["type"] == "SEMANTIC_SIMILARITY"]
    assert semantic[0]["source_section"] == "A > Kafka integration"
    assert semantic[0]["target_section"] == "B > Kafka integration"
    assert semantic[0]["score"] == pytest.approx(0.9)
    similar = next(r for r in records if r.relationship_type == SEMANTICALLY_SIMILAR)
    assert similar.extraction_method == "minilm_chunk_cosine"


def test_related_to_requires_minimum_shared_concepts():
    records = build_relationships(
        [],
        {1: {"A", "B"}, 2: {"B", "C"}},
        [],
        RelatedToSettings(minimum_semantic_similarity=0.75, minimum_shared_concepts=2),
        ST,
        "v1",
    )
    assert any(r.relationship_type == SHARES_CONCEPT for r in records)
    assert not any(r.relationship_type == RELATED_TO for r in records)


def test_related_to_evidence_lists_every_channel():
    pair = _pair(score=0.92)
    concepts = {1: {"X"}, 2: {"X"}}
    links = [LinkEvidence(article_id=1, target_article_id=2, link_type="markdown_link", target="b.md", label="B")]
    records = build_relationships([pair], concepts, links, RT, ST, "v1")
    related = next(r for r in records if r.relationship_type == RELATED_TO)
    assert {e["type"] for e in related.evidence} == {
        "EXPLICIT_LINK",
        "SHARED_CONCEPT",
        "SEMANTIC_SIMILARITY",
    }
    assert related.score == pytest.approx(1.0)


def test_relationships_carry_contract_fields():
    records = build_relationships([_pair()], {1: {"X"}, 2: {"X"}}, [], RT, ST, "v9")
    assert records
    for record in records:
        assert record.evidence
        assert record.extraction_method
        assert record.processing_version == "v9"
        assert record.source_id < record.target_id or record.relationship_type == EXPLICIT_LINK


def test_disjoint_concepts_produce_no_edges():
    assert build_relationships([], {1: {"A"}, 2: {"B"}}, [], RT, ST, "v1") == []
