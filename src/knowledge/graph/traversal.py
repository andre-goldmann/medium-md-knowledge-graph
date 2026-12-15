"""SQLite FTS5 entry-point search and NetworkX path traversal."""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass
from typing import Any

import networkx as nx

from ..graph.relationships import (
    EXPLICIT_LINK,
    RELATED_TO,
    SHARES_CONCEPT,
    SEMANTICALLY_SIMILAR,
)
from ..settings import TraversalSettings
from ..storage import database
from ..storage.records import EvidenceType

TRAVERSAL_EDGE_TYPES = frozenset(
    {EXPLICIT_LINK, RELATED_TO, SHARES_CONCEPT, SEMANTICALLY_SIMILAR}
)


@dataclass(frozen=True)
class PathResult:
    nodes: tuple[int, ...]
    edges: tuple[dict[str, Any], ...]
    length: int


def build_article_graph(
    conn,
    *,
    max_concept_degree: int,
) -> nx.Graph:
    """Article graph with generic high-degree concept shortcuts removed."""
    degrees = database.concept_article_degrees(conn)
    generic_ids = {cid for cid, degree in degrees.items() if degree > max_concept_degree}
    generic_names: set[str] = set()
    if generic_ids:
        placeholders = ",".join("?" * len(generic_ids))
        rows = conn.execute(
            f"SELECT name FROM concepts WHERE id IN ({placeholders})",
            tuple(generic_ids),
        ).fetchall()
        generic_names = {row["name"] for row in rows}
    graph = nx.Graph()
    for row in database.list_articles(conn):
        graph.add_node(row.id, path=row.path, title=row.title, kind="article")

    relationships = list(database.list_relationships(conn))
    pair_shared: dict[tuple[int, int], list[str]] = {}
    pair_has_link: set[tuple[int, int]] = set()
    for rel in relationships:
        key = _canonical_article_pair(rel["source_id"], rel["target_id"])
        if rel["relationship_type"] == SHARES_CONCEPT:
            names = _shared_concept_names(rel["evidence"])
            if names:
                pair_shared[key] = names
        elif rel["relationship_type"] == EXPLICIT_LINK:
            pair_has_link.add(key)

    for rel in relationships:
        if rel["relationship_type"] not in TRAVERSAL_EDGE_TYPES:
            continue
        evidence = rel["evidence"]
        key = _canonical_article_pair(rel["source_id"], rel["target_id"])
        if rel["relationship_type"] == SHARES_CONCEPT and _only_generic_shared_concepts(
            evidence, generic_names
        ):
            continue
        if rel["relationship_type"] == RELATED_TO and _related_to_only_generic(
            evidence, generic_names
        ):
            continue
        if rel["relationship_type"] == SEMANTICALLY_SIMILAR and _semantic_similar_only_generic_concept(
            pair_shared.get(key, []),
            generic_names,
            key in pair_has_link,
        ):
            continue
        source = rel["source_id"]
        target = rel["target_id"]
        graph.add_edge(
            source,
            target,
            relationship_type=rel["relationship_type"],
            score=rel["score"],
            weight=1.0,
        )
    return graph


def _canonical_article_pair(left: int, right: int) -> tuple[int, int]:
    return (left, right) if left < right else (right, left)


def _shared_concept_names(evidence: list[dict[str, Any]]) -> list[str]:
    return [
        str(item["concept"])
        for item in evidence
        if item.get("type") == EvidenceType.SHARED_CONCEPT and item.get("concept")
    ]


def _only_generic_shared_concepts(
    evidence: list[dict[str, Any]], generic_names: set[str]
) -> bool:
    if not generic_names:
        return False
    names = _shared_concept_names(evidence)
    if not names:
        return False
    return all(name in generic_names for name in names)


def _related_to_only_generic(evidence: list[dict[str, Any]], generic_names: set[str]) -> bool:
    """Drop RELATED_TO when shared concepts are generic and no other channel fired."""
    if not generic_names:
        return False
    has_other = any(
        item.get("type")
        in {EvidenceType.EXPLICIT_LINK, EvidenceType.SEMANTIC_SIMILARITY}
        for item in evidence
    )
    if has_other:
        return False
    return _only_generic_shared_concepts(evidence, generic_names) and bool(
        _shared_concept_names(evidence)
    )


def _semantic_similar_only_generic_concept(
    shared_names: list[str],
    generic_names: set[str],
    has_explicit_link: bool,
) -> bool:
    """Drop SEMANTICALLY_SIMILAR when generic shared concepts are the only link reason."""
    if has_explicit_link or not generic_names or not shared_names:
        return False
    return all(name in generic_names for name in shared_names)


def find_path(
    conn,
    source_id: int,
    target_id: int,
    settings: TraversalSettings,
) -> PathResult | None:
    """Shortest path between articles, stopping expansion at max_hops."""
    graph = build_article_graph(conn, max_concept_degree=settings.max_concept_degree)
    if source_id not in graph or target_id not in graph:
        return None
    if source_id == target_id:
        return PathResult(nodes=(source_id,), edges=(), length=0)

    queue: deque[tuple[int, list[int]]] = deque([(source_id, [source_id])])
    visited = {source_id}
    while queue:
        node, path = queue.popleft()
        depth = len(path) - 1
        if depth >= settings.max_hops:
            continue
        for neighbor in graph.neighbors(node):
            if neighbor == target_id:
                nodes = path + [neighbor]
                edges: list[dict[str, Any]] = []
                for left, right in zip(nodes, nodes[1:]):
                    edge_data = graph.get_edge_data(left, right) or {}
                    edges.append(
                        {
                            "source_id": left,
                            "target_id": right,
                            "relationship_type": edge_data.get("relationship_type"),
                            "score": edge_data.get("score"),
                        }
                    )
                return PathResult(
                    nodes=tuple(nodes), edges=tuple(edges), length=len(nodes) - 1
                )
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append((neighbor, path + [neighbor]))
    return None


def search_entry_point(conn, query: str, *, limit_per_kind: int = 10) -> dict[str, list[dict[str, Any]]]:
    """FTS search facade used by CLI and agent tools."""
    return database.fts_search_all(conn, query, limit_per_kind=limit_per_kind)