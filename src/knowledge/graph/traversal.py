"""SQLite FTS5 entry-point search and NetworkX path traversal."""

from __future__ import annotations

import json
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
    """Article graph with high-degree SHARES_CONCEPT shortcuts removed."""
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

    for rel in database.list_relationships(conn):
        if rel["relationship_type"] not in TRAVERSAL_EDGE_TYPES:
            continue
        if rel["relationship_type"] == SHARES_CONCEPT and _only_generic_concepts(
            rel["evidence"], generic_names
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


def _only_generic_concepts(evidence: list[dict[str, Any]], generic_names: set[str]) -> bool:
    names = [
        str(item["concept"])
        for item in evidence
        if item.get("type") == "SHARED_CONCEPT" and item.get("concept")
    ]
    if not names:
        return False
    return all(name in generic_names for name in names)


def find_path(
    conn,
    source_id: int,
    target_id: int,
    settings: TraversalSettings,
) -> PathResult | None:
    """Bounded shortest path between articles (hop limit from settings)."""
    graph = build_article_graph(conn, max_concept_degree=settings.max_concept_degree)
    if source_id not in graph or target_id not in graph:
        return None
    try:
        nodes = nx.shortest_path(
            graph,
            source_id,
            target_id,
            weight="weight",
            method="dijkstra",
        )
    except nx.NetworkXNoPath:
        return None
    if len(nodes) - 1 > settings.max_hops:
        return None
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
    return PathResult(nodes=tuple(nodes), edges=tuple(edges), length=len(nodes) - 1)


def search_entry_point(conn, query: str, *, limit_per_kind: int = 10) -> dict[str, list[dict[str, Any]]]:
    """FTS search facade used by CLI and agent tools."""
    return database.fts_search_all(conn, query, limit_per_kind=limit_per_kind)