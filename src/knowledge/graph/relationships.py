"""Evidence-backed article-level relationship synthesis (stage 6).

Channels are stored independently — LINKS_TO, SHARES_CONCEPT, and
SEMANTICALLY_SIMILAR — and RELATED_TO edges are synthesized from tiered
rules over IDF-weighted concept overlap and semantic similarity:

- ``explicit_link``: one article links to the other,
- ``strong_semantic_similarity``: article similarity >= threshold,
- ``specific_concepts_plus_similarity``: moderate similarity plus enough
  IDF weight of shared *specific* (non-generic) concepts,
- ``multi_concept_overlap``: lower similarity but several specific shared
  concepts with sufficient IDF weight.

Generic concepts (document frequency / N > ``generic_df_ratio``) never drive
edges; they are recorded as ``GENERIC_CONCEPTS_IGNORED`` evidence instead.
SHARES_CONCEPT requires specific shared concepts with either sufficient IDF
weight or at least ``minimum_specific_concepts`` concepts. Every evidence item
carries verbatim quotes where available, following the §4.3 provenance
contract.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Sequence

from ..storage.records import EvidenceType, ExtractionMethod

if TYPE_CHECKING:
    from ..embeddings.similarity import ArticlePairMatches

EXPLICIT_LINK = "LINKS_TO"
SHARES_CONCEPT = "SHARES_CONCEPT"
SEMANTICALLY_SIMILAR = "SEMANTICALLY_SIMILAR"
RELATED_TO = "RELATED_TO"

METHOD_EXPLICIT_LINK = "explicit_link"
METHOD_CONCEPT_JACCARD = "concept_jaccard"
METHOD_MINILM_CHUNK_COSINE = "minilm_chunk_cosine"
METHOD_IDF_WEIGHTED_CONCEPTS = "idf_weighted_salient_concepts"
METHOD_RULE_AGGREGATION = "rule_v1(semantic+idf_concepts+links)"

MAX_CONCEPT_EVIDENCE = 5
MAX_SEMANTIC_EVIDENCE = 2
MAX_QUOTES_PER_CONCEPT = 2


@dataclass(frozen=True)
class ConceptMentionStats:
    """Per-article mention statistics for one concept."""

    frequency: int = 0
    in_heading: bool = False
    salient: bool = False
    quotes: tuple[str, ...] = ()


@dataclass(frozen=True)
class LinkEvidence:
    article_id: int
    target_article_id: int
    link_type: str
    target: str
    label: str


@dataclass(frozen=True)
class RelationshipRecord:
    source_id: int
    target_id: int
    relationship_type: str
    score: float
    evidence: list[dict] = field(default_factory=list)
    extraction_method: str = ""
    processing_version: str = ""


@dataclass(frozen=True)
class ConceptOverlap:
    """IDF-weighted overlap of the salient concepts of two articles."""

    specific: tuple[str, ...]  # shared salient, non-generic concepts
    generic: tuple[str, ...]  # shared salient concepts that are generic
    specific_idf_sum: float
    idf_weighted_jaccard: float


def concept_idf(df_count: int, total_articles: int) -> float:
    """Inverse document frequency log(N/df); 0 when the concept is unknown."""
    if df_count <= 0 or total_articles <= 0:
        return 0.0
    return math.log(total_articles / df_count)


def is_generic_concept(df_count: int, total_articles: int, generic_df_ratio: float) -> bool:
    """A concept is generic when it appears in more than generic_df_ratio of articles."""
    if total_articles <= 0 or df_count <= 0:
        return False
    return df_count / total_articles > generic_df_ratio


def analyze_concept_overlap(
    stats_a: dict[str, ConceptMentionStats],
    stats_b: dict[str, ConceptMentionStats],
    df_counts: dict[str, int],
    total_articles: int,
    generic_df_ratio: float,
) -> ConceptOverlap:
    """Compare the salient concept sets of two articles with IDF weighting.

    Only salient concepts (mentioned at least ``salient_min_count`` times or
    in a heading) participate; the corrected-vault calibration showed that
    single passing mentions connect everything to everything.
    """
    salient_a = {name for name, stats in stats_a.items() if stats.salient}
    salient_b = {name for name, stats in stats_b.items() if stats.salient}
    inter = salient_a & salient_b
    union = salient_a | salient_b
    if not inter:
        return ConceptOverlap((), (), 0.0, 0.0)
    specific: list[str] = []
    generic: list[str] = []
    for name in sorted(inter):
        if is_generic_concept(df_counts.get(name, 0), total_articles, generic_df_ratio):
            generic.append(name)
        else:
            specific.append(name)
    specific_idf_sum = sum(concept_idf(df_counts.get(name, 0), total_articles) for name in specific)
    inter_weight = sum(concept_idf(df_counts.get(name, 0), total_articles) for name in inter)
    union_weight = sum(concept_idf(df_counts.get(name, 0), total_articles) for name in union)
    jaccard = inter_weight / max(1e-9, union_weight)
    return ConceptOverlap(tuple(specific), tuple(generic), specific_idf_sum, jaccard)


def _concept_evidence(
    overlap: ConceptOverlap,
    stats_a: dict[str, ConceptMentionStats],
    stats_b: dict[str, ConceptMentionStats],
    df_counts: dict[str, int],
    total_articles: int,
) -> list[dict]:
    """SHARED_CONCEPT items with IDF weight, mention counts, and quotes.

    Every specific shared concept is persisted so verifiers see the full
    identity set. Quote detail is limited to the highest-IDF entries.
    """
    evidence: list[dict] = []
    ranked = sorted(
        overlap.specific, key=lambda n: -concept_idf(df_counts.get(n, 0), total_articles)
    )
    for index, name in enumerate(ranked):
        item: dict = {
            "type": EvidenceType.SHARED_CONCEPT,
            "concept": name,
            "idf": round(concept_idf(df_counts.get(name, 0), total_articles), 4),
            "source_mentions": stats_a.get(name, ConceptMentionStats()).frequency,
            "target_mentions": stats_b.get(name, ConceptMentionStats()).frequency,
        }
        if index < MAX_CONCEPT_EVIDENCE:
            source_quotes = list(stats_a.get(name, ConceptMentionStats()).quotes[:MAX_QUOTES_PER_CONCEPT])
            target_quotes = list(stats_b.get(name, ConceptMentionStats()).quotes[:MAX_QUOTES_PER_CONCEPT])
            if source_quotes:
                item["source_quotes"] = source_quotes
            if target_quotes:
                item["target_quotes"] = target_quotes
        evidence.append(item)
    return evidence


def _semantic_evidence(matches) -> list[dict]:
    return [
        {
            "type": EvidenceType.SEMANTIC_SIMILARITY,
            "source_section": match.source_heading_path,
            "target_section": match.target_heading_path,
            "score": round(match.score, 6),
        }
        for match in sorted(matches, key=lambda m: -m.score)[:MAX_SEMANTIC_EVIDENCE]
    ]


def _link_evidence(links: Sequence[LinkEvidence]) -> list[dict]:
    return [
        {
            "type": EvidenceType.EXPLICIT_LINK,
            "link_type": link.link_type,
            "target": link.target,
            "label": link.label,
        }
        for link in links
    ]


def _generic_evidence(overlap: ConceptOverlap) -> list[dict]:
    if not overlap.generic:
        return []
    return [
        {"type": EvidenceType.GENERIC_CONCEPTS_IGNORED, "concepts": list(overlap.generic)}
    ]


def _rule_evidence(reasons: list[str], semantic_score: float, overlap: ConceptOverlap) -> list[dict]:
    item: dict = {
        "type": EvidenceType.RULE,
        "rules": reasons,
        "semantic_score": round(semantic_score, 6),
        "specific_idf_sum": round(overlap.specific_idf_sum, 4),
        "specific_shared_concepts": len(overlap.specific),
    }
    return [item]


def synthesize_related_reasons(
    *,
    explicit_link: bool,
    semantic_score: float,
    overlap: ConceptOverlap,
    related_settings,
) -> list[str]:
    """Evaluate the tiered RELATED_TO rules (pure function, unit-testable)."""
    reasons: list[str] = []
    if explicit_link:
        reasons.append("explicit_link")
    if semantic_score >= related_settings.minimum_semantic_similarity:
        reasons.append("strong_semantic_similarity")
    if (
        semantic_score >= related_settings.overlap_rule.minimum_semantic_similarity
        and overlap.specific_idf_sum >= related_settings.overlap_rule.minimum_idf_sum
    ):
        reasons.append("specific_concepts_plus_similarity")
    if (
        semantic_score >= related_settings.multi_concept_rule.minimum_semantic_similarity
        and len(overlap.specific) >= related_settings.multi_concept_rule.minimum_shared_concepts
        and overlap.specific_idf_sum >= related_settings.multi_concept_rule.minimum_idf_sum
    ):
        reasons.append("multi_concept_overlap")
    return reasons


def related_score(
    *, semantic_score: float, overlap: ConceptOverlap, explicit_link: bool
) -> float:
    """Blend semantic similarity and IDF-weighted concept overlap into a score.

    score = 0.6 * semantic + 0.4 * min(1, idf_sum/6), plus 0.6 when an explicit
    author-written link exists (the strongest human signal), capped at 1.0.
    A purely semantic edge scores ~0.6, a strongly overlapping pair approaches 1.0.
    """
    score = 0.6 * semantic_score + 0.4 * min(1.0, overlap.specific_idf_sum / 6.0)
    if explicit_link:
        score += 0.6
    return min(1.0, score)


def _canonical_pair(first_id: int, second_id: int) -> tuple[int, int]:
    """The Article pair in one fixed order, so either direction indexes alike."""
    return (first_id, second_id) if first_id <= second_id else (second_id, first_id)


def build_relationships(
    article_pair_matches,
    concept_details_by_article: dict[int, dict[str, ConceptMentionStats]],
    resolved_links: Sequence[LinkEvidence],
    relationship_settings,
    processing_version: str,
    return_diagnostics: bool = False,
) -> list[RelationshipRecord] | tuple[list[RelationshipRecord], list[dict]]:
    """Synthesize all relationship channels for the article corpus.

    With ``return_diagnostics`` the function also returns per-pair calibration
    diagnostics (semantic score, IDF-weighted overlap, fired rules) for every
    article pair, including pairs without edges.
    """
    records: list[RelationshipRecord] = []
    diagnostics: list[dict] = []
    concepts_settings = relationship_settings.concepts
    shares_settings = relationship_settings.shares_concept
    related_settings = relationship_settings.related_to
    similar_settings = relationship_settings.similar_to

    total_articles = len(concept_details_by_article)
    df_counts: dict[str, int] = {}
    for stats in concept_details_by_article.values():
        for name in stats:
            df_counts[name] = df_counts.get(name, 0) + 1

    links_by_pair: dict[tuple[int, int], list[LinkEvidence]] = {}
    for link in resolved_links:
        links_by_pair.setdefault(_canonical_pair(link.article_id, link.target_article_id), []).append(link)

    # Index semantic matches and links by canonical Article pair once; the
    # per-pair loop below only does dictionary lookups. Scanning the dense
    # match list per pair made synthesis O(N⁴), including on unchanged runs
    # (#67).
    matches_by_pair: dict[tuple[int, int], ArticlePairMatches] = {}
    for pair_match in article_pair_matches:
        pair = _canonical_pair(pair_match.article_a_id, pair_match.article_b_id)
        if pair not in matches_by_pair:
            matches_by_pair[pair] = pair_match

    pairs = set(matches_by_pair)
    # Concept-only pairs still qualify for SHARES_CONCEPT / concept-driven RELATED_TO.
    article_ids = set(concept_details_by_article)
    for source_id in article_ids:
        for target_id in article_ids:
            if source_id < target_id:
                pairs.add((source_id, target_id))
    # Explicit links are facts even when one side has no concept data yet.
    pairs.update(links_by_pair)

    for source_id, target_id in sorted(pairs):
        stats_a = concept_details_by_article.get(source_id, {})
        stats_b = concept_details_by_article.get(target_id, {})
        overlap = analyze_concept_overlap(
            stats_a,
            stats_b,
            df_counts,
            total_articles,
            concepts_settings.generic_df_ratio,
        )
        links = links_by_pair.get((source_id, target_id), [])
        # Article semantic score ignores the evidence threshold: the top-k mean
        # is raw, so rules calibrated below the chunk cutoff still apply.
        pair_match = matches_by_pair.get((source_id, target_id))
        semantic_score = pair_match.raw_score if pair_match else 0.0
        # --- SHARES_CONCEPT: specific shared concepts with enough IDF weight ---
        if overlap.specific and (
            overlap.specific_idf_sum >= shares_settings.minimum_idf_sum
            or len(overlap.specific) >= shares_settings.minimum_specific_concepts
        ):
            records.append(
                RelationshipRecord(
                    source_id=source_id,
                    target_id=target_id,
                    relationship_type=SHARES_CONCEPT,
                    score=round(overlap.idf_weighted_jaccard, 6),
                    evidence=_concept_evidence(overlap, stats_a, stats_b, df_counts, total_articles)
                    + _generic_evidence(overlap),
                    extraction_method=METHOD_IDF_WEIGHTED_CONCEPTS,
                    processing_version=processing_version,
                )
            )

        # --- SEMANTICALLY_SIMILAR: article similarity above the threshold ---
        if semantic_score >= similar_settings.minimum_article_similarity and pair_match:
            records.append(
                RelationshipRecord(
                    source_id=source_id,
                    target_id=target_id,
                    relationship_type=SEMANTICALLY_SIMILAR,
                    score=round(semantic_score, 6),
                    evidence=_semantic_evidence(pair_match.matches),
                    extraction_method=METHOD_MINILM_CHUNK_COSINE,
                    processing_version=processing_version,
                )
            )

        # --- LINKS_TO: explicit internal link between the two articles ---
        if links:
            by_direction: dict[tuple[int, int], list[LinkEvidence]] = {}
            for link in links:
                direction = (link.article_id, link.target_article_id)
                by_direction.setdefault(direction, []).append(link)
            for (link_source, link_target), directed in sorted(by_direction.items()):
                records.append(
                    RelationshipRecord(
                        source_id=link_source,
                        target_id=link_target,
                        relationship_type=EXPLICIT_LINK,
                        score=1.0,
                        evidence=_link_evidence(directed),
                        extraction_method=METHOD_EXPLICIT_LINK,
                        processing_version=processing_version,
                    )
                )

        # --- RELATED_TO: tiered rule synthesis ---
        explicit_link_fired = bool(links)
        reasons = synthesize_related_reasons(
            explicit_link=explicit_link_fired,
            semantic_score=semantic_score,
            overlap=overlap,
            related_settings=related_settings,
        )
        if return_diagnostics:
            diagnostics.append(
                {
                    "source_id": source_id,
                    "target_id": target_id,
                    "semantic_score": round(semantic_score, 6),
                    "idf_weighted_jaccard": round(overlap.idf_weighted_jaccard, 6),
                    "specific_shared": list(overlap.specific),
                    "generic_shared": list(overlap.generic),
                    "specific_idf_sum": round(overlap.specific_idf_sum, 4),
                    "fired_rules": reasons,
                }
            )
        if reasons:
            evidence = _rule_evidence(reasons, semantic_score, overlap)
            if overlap.specific:
                evidence += _concept_evidence(overlap, stats_a, stats_b, df_counts, total_articles)
            evidence += _semantic_evidence(pair_match.matches) if pair_match else []
            evidence += _generic_evidence(overlap) + _link_evidence(links)
            records.append(
                RelationshipRecord(
                    source_id=source_id,
                    target_id=target_id,
                    relationship_type=RELATED_TO,
                    score=round(
                        related_score(
                            semantic_score=semantic_score,
                            overlap=overlap,
                            explicit_link=explicit_link_fired,
                        ),
                        6,
                    ),
                    evidence=evidence,
                    extraction_method=METHOD_RULE_AGGREGATION,
                    processing_version=processing_version,
                )
            )
    if return_diagnostics:
        return records, diagnostics
    return records
