"""Combination evidence: why two Articles of a Combination were allowed
together.

A pair qualifies when it shares a Concept that appears in at most half of
the Articles in the run, when one Article links directly to the other, or
when the graph's article-level semantic similarity meets the configured
threshold. A Generic concept (more than half of all Articles in the graph)
does not count, and neither does a Concept that selected the Articles for
the run. When a shared Concept remains, the semantic line is left off.
Candidate phrases never qualify (only approved Concepts count), and a URL
that does not resolve to another Article is a Mentioned project, never
pair evidence.

Qualifying evidence permits a Combination; it never requires the model to
emit one. A published Combination carries the evidence for every pair —
the Concept name, the link target, or the section headings and score the
graph stored — and an Idea that claims a Combination without pairwise
evidence is dropped.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from itertools import combinations
from typing import Mapping, Sequence

from ..graph.relationships import is_generic_concept
from ..storage import database
from .model import Idea, PairEvidence

SHARED_CONCEPT = "shared_concept"
EXPLICIT_LINK = "explicit_link"
SEMANTIC_SIMILARITY = "semantic_similarity"


@dataclass(frozen=True)
class PairEvidenceIndex:
    """The qualifying evidence for every pair of Articles in the run."""

    evidence_by_pair: dict[frozenset[int], tuple[PairEvidence, ...]]
    paths: Mapping[int, str]

    def evidence_for(self, a: int, b: int) -> tuple[PairEvidence, ...]:
        return self.evidence_by_pair.get(frozenset((a, b)), ())

    def pairs_with_evidence(self) -> tuple[tuple[str, str], ...]:
        return tuple(
            tuple(sorted(self.paths[article_id] for article_id in pair))
            for pair in sorted(self.evidence_by_pair, key=sorted)
        )


def build_pair_evidence_index(
    conn,
    *,
    article_ids: frozenset[int],
    paths: Mapping[int, str],
    similarity_threshold: float,
    generic_df_ratio: float = 0.5,
    omitted_concepts: frozenset[str] = frozenset(),
) -> PairEvidenceIndex:
    """Compute the qualifying evidence for every pair of run Articles.

    ``omitted_concepts`` are the canonical Concepts the active Concept
    filter resolved. Genericity uses every Article in the graph, the same
    boundary related-article edges already use.
    """
    details = database.approved_concept_details_by_article(conn)
    names_by_article = {
        article_id: set(details.get(article_id, {})) for article_id in article_ids
    }
    total = len(article_ids)
    df: dict[str, int] = {}
    for names in names_by_article.values():
        for name in names:
            df[name] = df.get(name, 0) + 1
    graph_total = len(database.list_articles(conn))
    df_graph: dict[str, int] = {}
    for names in details.values():
        for name in names:
            df_graph[name] = df_graph.get(name, 0) + 1

    link_rows = [
        row
        for row in database.resolved_internal_links(conn)
        if row["article_id"] in article_ids and row["target_article_id"] in article_ids
    ]
    semantic_rows = [
        row
        for row in database.list_relationships(conn, "SEMANTICALLY_SIMILAR")
        if row["source_id"] in article_ids and row["target_id"] in article_ids
    ]

    evidence_by_pair: dict[frozenset[int], tuple[PairEvidence, ...]] = {}
    for a, b in combinations(sorted(article_ids), 2):
        items: list[PairEvidence] = []
        shared = sorted(
            name
            for name in names_by_article[a] & names_by_article[b]
            if name not in omitted_concepts
            and not is_generic_concept(df_graph.get(name, 0), graph_total, generic_df_ratio)
            and df[name] * 2 <= total  # at most half of the Articles in the run
        )
        for name in shared:
            items.append(
                PairEvidence(article_a=paths[a], article_b=paths[b], kind=SHARED_CONCEPT, concept=name)
            )
        for row in link_rows:
            if frozenset((row["article_id"], row["target_article_id"])) == frozenset((a, b)):
                source = int(row["article_id"])
                target = int(row["target_article_id"])
                items.append(
                    PairEvidence(
                        article_a=paths[source],
                        article_b=paths[target],
                        kind=EXPLICIT_LINK,
                        link_target=paths[target],
                    )
                )
        for row in semantic_rows:
            pair = frozenset((row["source_id"], row["target_id"]))
            if shared or pair != frozenset((a, b)) or row["score"] < similarity_threshold:
                continue
            items.append(
                PairEvidence(
                    article_a=paths[a],
                    article_b=paths[b],
                    kind=SEMANTIC_SIMILARITY,
                    source_section=_first_section(row, "source_section"),
                    target_section=_first_section(row, "target_section"),
                    score=_first_score(row, row["score"]),
                )
            )
        if items:
            evidence_by_pair[frozenset((a, b))] = tuple(items)
    return PairEvidenceIndex(evidence_by_pair=evidence_by_pair, paths=paths)


def _first_section(row: dict, key: str) -> str | None:
    for item in row.get("evidence", []):
        if isinstance(item, dict) and item.get(key):
            return str(item[key])
    return None


def _first_score(row: dict, fallback: float) -> float:
    for item in row.get("evidence", []):
        if isinstance(item, dict) and isinstance(item.get("score"), (int, float)):
            return float(item["score"])
    return float(fallback)


@dataclass(frozen=True)
class CombinationCheck:
    """The Ideas that survived the pairwise-evidence rule, plus the drops."""

    ideas: tuple[Idea, ...]
    dropped: tuple[tuple[str, str], ...]


def attach_combination_evidence(
    ideas: Sequence[Idea],
    *,
    index: PairEvidenceIndex,
    ids_by_path: Mapping[str, int],
) -> CombinationCheck:
    """Keep a Combination only when every pair of its Articles carries
    qualifying evidence; attach that evidence to what is kept.

    A single-Article Idea needs no cross-article evidence.
    """
    kept: list[Idea] = []
    dropped: list[tuple[str, str]] = []
    for idea in ideas:
        if not idea.is_combination:
            kept.append(idea)
            continue
        evidence: list[PairEvidence] = []
        failed_pair: tuple[str, str] | None = None
        for path_a, path_b in combinations(sorted(idea.articles), 2):
            pair_evidence = index.evidence_for(
                ids_by_path[path_a], ids_by_path[path_b]
            )
            if not pair_evidence:
                failed_pair = (path_a, path_b)
                break
            evidence.extend(pair_evidence)
        if failed_pair is not None:
            dropped.append(
                (
                    idea.name,
                    f"claims a Combination but the pair '{failed_pair[0]}' + "
                    f"'{failed_pair[1]}' lacks qualifying evidence (a shared concept "
                    "in at most half of the run's articles, an explicit link between "
                    "the two, or semantic similarity at the graph's threshold)",
                )
            )
            continue
        kept.append(replace(idea, pair_evidence=tuple(evidence)))
    return CombinationCheck(ideas=tuple(kept), dropped=tuple(dropped))
