"""Evidence-backed article-level relationship synthesis (stage 6).

Channels are stored independently — LINKS_TO, SHARES_CONCEPT, and
SEMANTICALLY_SIMILAR — and RELATED_TO edges are synthesized by OR: an explicit
link, at least `minimum_shared_concepts` shared approved concepts, or article
similarity above `minimum_semantic_similarity`. RELATED_TO evidence lists every
channel that fired, following the §4.3 provenance contract.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

from ..storage.records import EvidenceType

EXPLICIT_LINK = "LINKS_TO"
SHARES_CONCEPT = "SHARES_CONCEPT"
SEMANTICALLY_SIMILAR = "SEMANTICALLY_SIMILAR"
RELATED_TO = "RELATED_TO"

METHOD_EXPLICIT_LINK = "explicit_link"
METHOD_CONCEPT_JACCARD = "concept_jaccard"
METHOD_MINILM_CHUNK_COSINE = "minilm_chunk_cosine"
METHOD_RULE_AGGREGATION = "rule_based_aggregation"


def concept_jaccard(left: set[str], right: set[str]) -> float:
    overlap = left & right
    if not overlap:
        return 0.0
    return len(overlap) / len(left | right)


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


def _shared_evidence(sorted_concepts: Sequence[str]) -> list[dict]:
    return [
        {"type": EvidenceType.SHARED_CONCEPT, "concept": concept} for concept in sorted_concepts
    ]


def _semantic_evidence(matches) -> list[dict]:
    return [
        {
            "type": EvidenceType.SEMANTIC_SIMILARITY,
            "source_section": match.source_heading_path,
            "target_section": match.target_heading_path,
            "score": round(match.score, 6),
        }
        for match in sorted(matches, key=lambda m: -m.score)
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


def _canonical_pair(a: int, b: int) -> tuple[int, int]:
    return (a, b) if a <= b else (b, a)


def _links_between(
    by_pair: dict[tuple[int, int], list[LinkEvidence]], a: int, b: int
) -> list[LinkEvidence]:
    """Merge the explicit links two articles share across both directions."""
    merged: list[LinkEvidence] = []
    seen: set[tuple[str, str, str]] = set()
    for pair in ((a, b), (b, a)):
        for link in by_pair.get(pair, ()):
            marker = (link.link_type, link.target, link.label)
            if marker in seen:
                continue
            seen.add(marker)
            merged.append(link)
    return merged


def build_relationships(
    article_pair_matches,
    concepts_by_article: dict[int, set[str]],
    resolved_links: Sequence[LinkEvidence],
    related_to_settings,
    similar_to_settings,
    processing_version: str,
) -> list[RelationshipRecord]:
    """Synthesize all article-level edges with full evidence payloads."""
    records: dict[tuple[int, int, str], RelationshipRecord] = {}

    def put(record: RelationshipRecord) -> None:
        if record.source_id == record.target_id:
            return
        record = RelationshipRecord(
            source_id=record.source_id,
            target_id=record.target_id,
            relationship_type=record.relationship_type,
            score=record.score,
            evidence=record.evidence,
            extraction_method=record.extraction_method,
            processing_version=processing_version,
        )
        key = (record.source_id, record.target_id, record.relationship_type)
        records[key] = record

    # LINKS_TO: directional, one edge per linked article pair.
    by_pair: dict[tuple[int, int], list[LinkEvidence]] = {}
    for link in resolved_links:
        if link.target_article_id is None:
            continue
        by_pair.setdefault((link.article_id, link.target_article_id), []).append(link)
    for (source, target), links in by_pair.items():
        put(
            RelationshipRecord(
                source_id=source,
                target_id=target,
                relationship_type=EXPLICIT_LINK,
                score=1.0,
                evidence=_link_evidence(links),
                extraction_method=METHOD_EXPLICIT_LINK,
            )
        )

    # SHARES_CONCEPT: any pair sharing >= 1 approved concept, score = Jaccard.
    shared: dict[tuple[int, int], list[str]] = {}
    article_ids = sorted(concepts_by_article)
    for i, a in enumerate(article_ids):
        for b in article_ids[i + 1:]:
            overlap = sorted(concepts_by_article[a] & concepts_by_article[b])
            if overlap:
                shared[(a, b)] = overlap
    for (a, b), overlap in shared.items():
        put(
            RelationshipRecord(
                source_id=a,
                target_id=b,
                relationship_type=SHARES_CONCEPT,
                score=concept_jaccard(concepts_by_article[a], concepts_by_article[b]),
                evidence=_shared_evidence(overlap),
                extraction_method=METHOD_CONCEPT_JACCARD,
            )
        )

    # SEMANTICALLY_SIMILAR: article similarity from top-k chunk matches.
    # Pairs are keyed canonically (min id, max id) so every channel looks up
    # the same pair regardless of the direction it was discovered in.
    semantic: dict[tuple[int, int], tuple[float, list[dict]]] = {}
    for pair in article_pair_matches:
        key = _canonical_pair(pair.article_a_id, pair.article_b_id)
        semantic[key] = (pair.article_score, _semantic_evidence(pair.matches))
        if pair.article_score >= similar_to_settings.minimum_article_similarity:
            put(
                RelationshipRecord(
                    source_id=key[0],
                    target_id=key[1],
                    relationship_type=SEMANTICALLY_SIMILAR,
                    score=round(pair.article_score, 6),
                    evidence=semantic[key][1],
                    extraction_method=METHOD_MINILM_CHUNK_COSINE,
                )
            )

    # RELATED_TO: OR over channels; evidence lists every channel that fired.
    triggered_pairs: set[tuple[int, int]] = set()
    for source, target in by_pair:
        triggered_pairs.add(_canonical_pair(source, target))
    for pair, overlap in shared.items():
        if len(overlap) >= related_to_settings.minimum_shared_concepts:
            triggered_pairs.add(pair)
    for key, (article_score, _) in semantic.items():
        if article_score >= related_to_settings.minimum_semantic_similarity:
            triggered_pairs.add(key)
    for a, b in sorted(triggered_pairs):
        evidence: list[dict] = []
        score = 0.0
        links = _links_between(by_pair, a, b)
        if links:
            evidence.extend(_link_evidence(links))
            score = 1.0
        overlap = shared.get((a, b)) or []
        if len(overlap) >= related_to_settings.minimum_shared_concepts:
            evidence.extend(_shared_evidence(overlap))
            score = max(score, concept_jaccard(concepts_by_article[a], concepts_by_article[b]))
        article_score, matched_sections = semantic.get((a, b), (None, []))
        if (
            article_score is not None
            and article_score >= related_to_settings.minimum_semantic_similarity
        ):
            evidence.extend(matched_sections)
            score = max(score, article_score)
        put(
            RelationshipRecord(
                source_id=a,
                target_id=b,
                relationship_type=RELATED_TO,
                score=round(score, 6),
                evidence=evidence,
                extraction_method=METHOD_RULE_AGGREGATION,
            )
        )

    # Symmetric edges are canonicalized as (source_id < target_id).
    result: list[RelationshipRecord] = []
    for record in records.values():
        if record.relationship_type == EXPLICIT_LINK:
            result.append(record)
        elif record.source_id < record.target_id:
            result.append(record)
        else:
            result.append(
                RelationshipRecord(
                    source_id=record.target_id,
                    target_id=record.source_id,
                    relationship_type=record.relationship_type,
                    score=record.score,
                    evidence=record.evidence,
                    extraction_method=record.extraction_method,
                    processing_version=record.processing_version,
                )
            )
    return result
