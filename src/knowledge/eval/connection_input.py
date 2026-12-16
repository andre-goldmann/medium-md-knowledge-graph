"""Load the labeled-pair benchmark and the graph's stored links for the verifier.

``load_pairs_jsonl`` reads the committed connection-validity benchmark
(``articles/evals/connection-validity.pairs.jsonl``) into the verifier's
:class:`~knowledge.eval.verifier.LabeledPair` values.
``build_connection_input`` queries the database for the links the graph
actually stored and shapes benchmark plus links into
:class:`~knowledge.eval.verifier.ConnectionValidityInput`.

This module is the only place JSONL and SQLite meet the verifier: the
verifier itself stays pure and never does I/O. Nothing here decides a
verdict — it only feeds data.

Article identity is the stored ``articles.path`` (the file name relative to
the articles directory), which the benchmark's ``file`` fields use verbatim.
Stored relationships keep no chunk texts, so links carry no evidence chunks
and the verifier's quote-hit notes stay available to future callers.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from ..extraction.normalization import build_alias_index, load_merged_vocabulary
from ..graph import relationships as relationship_types
from ..storage.articles_db import list_articles
from ..storage.relationships_db import list_relationships
from .verifier import ConnectionValidityInput, LabeledPair, PairRelation, StoredLink

_RELATION_LINK_BUCKETS = {
    relationship_types.RELATED_TO: "same_theme_links",
    relationship_types.SHARES_CONCEPT: "shared_concept_links",
    relationship_types.SEMANTICALLY_SIMILAR: "similarity_edges",
    relationship_types.EXPLICIT_LINK: "explicit_links",
}


def load_pairs_jsonl(path: str | Path) -> tuple[LabeledPair, ...]:
    """Read the labeled-pair benchmark, one JSON object per line.

    Raises ``ValueError`` on a row whose label is not a benchmark relation
    or whose articles lack a ``file`` name; the row id is included so the
    offending line is easy to find.
    """
    pairs: list[LabeledPair] = []
    with Path(path).open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            pair_id = str(row.get("id", "<no id>"))
            try:
                relation = PairRelation(str(row["label"]))
            except ValueError as exc:
                raise ValueError(
                    f"pair {pair_id}: unknown label {row.get('label')!r}; "
                    f"expected one of {[r.value for r in PairRelation]}"
                ) from exc
            try:
                source = str(row["article_a"]["file"])
                target = str(row["article_b"]["file"])
            except (KeyError, TypeError) as exc:
                raise ValueError(
                    f"pair {pair_id}: article_a/article_b must carry a 'file' name"
                ) from exc
            quotes = tuple(str(quote) for quote in row.get("evidence_a", ()) or ())
            quotes += tuple(str(quote) for quote in row.get("evidence_b", ()) or ())
            pairs.append(
                LabeledPair(
                    source=source,
                    target=target,
                    relation=relation,
                    shared_concepts=tuple(
                        str(concept) for concept in row.get("shared_concepts", ()) or ()
                    ),
                    quotes=quotes,
                    hard_negative=bool(row.get("hard_negative", False)),
                )
            )
    return tuple(pairs)


def build_connection_input(
    conn: sqlite3.Connection,
    pairs: tuple[LabeledPair, ...],
    concepts_config: str | Path,
    corpus_vocabulary_config: str | Path | None = None,
) -> ConnectionValidityInput:
    """Assemble the verifier input from the benchmark pairs and the graph.

    ``RELATED_TO`` rows become the same-theme links, ``SHARES_CONCEPT`` rows
    the shared-concept links (their concepts read from the evidence payload),
    ``SEMANTICALLY_SIMILAR`` and ``LINKS_TO`` rows the report-only edges.
    The alias table comes from the same merged vocabulary as ingestion.
    """
    path_by_id = {article.id: article.path for article in list_articles(conn)}

    buckets: dict[str, list[StoredLink]] = {name: [] for name in _RELATION_LINK_BUCKETS.values()}
    for row in list_relationships(conn):
        bucket = _RELATION_LINK_BUCKETS.get(row["relationship_type"])
        if bucket is None:
            raise ValueError(
                f"unknown relationship type {row['relationship_type']!r} in article_relationships"
            )
        try:
            source = path_by_id[row["source_id"]]
            target = path_by_id[row["target_id"]]
        except KeyError as exc:
            raise ValueError(
                f"relationship {row['source_id']}->{row['target_id']} "
                f"({row['relationship_type']}) references an article not in 'articles'"
            ) from exc
        concepts = tuple(
            str(item["concept"])
            for item in row["evidence"]
            if item.get("type") == "SHARED_CONCEPT" and item.get("concept")
        )
        buckets[bucket].append(
            StoredLink(
                source=source,
                target=target,
                concepts=concepts,
                score=row["score"],
            )
        )

    alias_table = build_alias_index(
        load_merged_vocabulary(concepts_config, corpus_vocabulary_config)
    )
    return ConnectionValidityInput(
        articles=frozenset(path_by_id.values()),
        alias_table=alias_table,
        pairs=pairs,
        same_theme_links=tuple(buckets["same_theme_links"]),
        shared_concept_links=tuple(buckets["shared_concept_links"]),
        similarity_edges=tuple(buckets["similarity_edges"]),
        explicit_links=tuple(buckets["explicit_links"]),
    )
