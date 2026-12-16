"""The Concept filter: which Articles may ground Ideas.

A Concept name in the filter is an exact hit; an alias is a close variant;
matching is case-insensitive. The Idea report records which kind of hit each
word was. Articles outside the filter are listed, ground no Idea, and never
appear inside a Combination. A word that is neither a name nor an alias
selects nothing, and so does a concept no Article mentions: the command
says so, lists the Articles, and skips the Agent.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from ..extraction.normalization import normalize_label
from .model import FilterHit

EXACT = "exact"
CLOSE_VARIANT = "close_variant"
NO_MATCH = "no_match"


@dataclass(frozen=True)
class ConceptFilterResult:
    """One resolved filter: the per-word hits and the Articles it selected."""

    words: tuple[str, ...]
    hits: tuple[FilterHit, ...]
    eligible_article_paths: frozenset[str]

    @property
    def active(self) -> bool:
        return bool(self.words)

    @property
    def selected_any(self) -> bool:
        return bool(self.eligible_article_paths)

    @property
    def unmatched_words(self) -> tuple[str, ...]:
        return tuple(hit.word for hit in self.hits if hit.kind == NO_MATCH)

    @property
    def matched_concepts(self) -> tuple[str, ...]:
        return tuple(
            dict.fromkeys(hit.concept for hit in self.hits if hit.concept)
        )


def resolve_concept_filter(
    conn: sqlite3.Connection,
    *,
    words: tuple[str, ...],
    article_paths_by_id: dict[int, str] | None = None,
) -> ConceptFilterResult:
    """Resolve each filter word against the approved Concepts and their
    aliases, then select the Articles that mention a matched Concept.

    ``article_paths_by_id`` scopes the selection to the run's Articles; the
    mentions come from the graph's approved concept mentions, and a Concept
    mentioned only outside that scope selects nothing.
    """
    from ..storage import database

    names_by_concept_id: dict[int, str] = {}
    canonical_by_normalized_name: dict[str, int] = {}
    canonical_by_normalized_alias: dict[str, int] = {}
    rows = conn.execute(
        """
        SELECT c.id AS concept_id, c.name AS name, ca.alias AS alias
        FROM concepts c
        LEFT JOIN concept_aliases ca ON ca.concept_id = c.id
        WHERE c.status = 'approved'
        ORDER BY c.id, ca.id
        """
    ).fetchall()
    for row in rows:
        concept_id = int(row["concept_id"])
        names_by_concept_id[concept_id] = row["name"]
        canonical_by_normalized_name.setdefault(normalize_label(row["name"]), concept_id)
        if row["alias"]:
            canonical_by_normalized_alias.setdefault(normalize_label(row["alias"]), concept_id)

    mentions = database.approved_concepts_by_article(conn)
    if article_paths_by_id is None:
        article_paths_by_id = {article_id: str(article_id) for article_id in mentions}

    hits: list[FilterHit] = []
    eligible_ids: set[int] = set()
    seen_words: set[str] = set()
    for word in words:
        normalized = normalize_label(word)
        if not normalized or normalized in seen_words:
            continue
        seen_words.add(normalized)
        concept_id = canonical_by_normalized_name.get(normalized)
        if concept_id is not None:
            hits.append(FilterHit(word=word, kind=EXACT, concept=names_by_concept_id[concept_id]))
        else:
            concept_id = canonical_by_normalized_alias.get(normalized)
            if concept_id is not None:
                hits.append(
                    FilterHit(
                        word=word,
                        kind=CLOSE_VARIANT,
                        concept=names_by_concept_id[concept_id],
                    )
                )
            else:
                hits.append(FilterHit(word=word, kind=NO_MATCH))
                continue
        matched_name = names_by_concept_id[concept_id]
        eligible_ids |= {
            article_id
            for article_id, names in mentions.items()
            if article_id in article_paths_by_id and matched_name in names
        }

    eligible_paths = frozenset(
        article_paths_by_id[article_id] for article_id in eligible_ids
    )
    return ConceptFilterResult(
        words=words,
        hits=tuple(hits),
        eligible_article_paths=eligible_paths,
    )
