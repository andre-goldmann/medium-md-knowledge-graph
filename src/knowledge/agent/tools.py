"""Deterministic agent tools over the knowledge graph (Phase 4+).

Tools refuse to run unless phase 4 is enabled in settings (`features.phase4_agent_tools`).
"""

from __future__ import annotations

from typing import Any

from ..export.article_lookup import find_article
from ..graph.traversal import find_path, search_entry_point
from ..settings import Settings
from ..storage import database

_PHASE4_ERROR = (
    "Agent tools are disabled. Set features.phase4_agent_tools: true in settings.yaml."
)


def _require_phase4(settings: Settings) -> None:
    if not settings.features.phase4_agent_tools:
        raise RuntimeError(_PHASE4_ERROR)


def search_articles(conn, settings: Settings, query: str, *, limit: int = 10) -> list[dict[str, Any]]:
    _require_phase4(settings)
    return database.search_articles_fts(conn, query, limit=limit)


def search_concepts(conn, settings: Settings, query: str, *, limit: int = 10) -> list[dict[str, Any]]:
    _require_phase4(settings)
    return database.search_concepts_fts(conn, query, limit=limit)


def find_related_articles(
    conn, settings: Settings, article_id: int, *, limit: int = 10
) -> list[dict[str, Any]]:
    _require_phase4(settings)
    return database.related_articles(conn, article_id, limit=limit)


def find_path_tool(
    conn, settings: Settings, source_id: int, target_id: int
) -> dict[str, Any] | None:
    _require_phase4(settings)
    result = find_path(conn, source_id, target_id, settings.traversal)
    if result is None:
        return None
    return {
        "nodes": list(result.nodes),
        "edges": list(result.edges),
        "length": result.length,
    }


def get_article_sections(
    conn, settings: Settings, article_id: int
) -> list[dict[str, Any]]:
    _require_phase4(settings)
    chunks = database.list_chunks_for_article(conn, article_id)
    return [
        {
            "chunk_id": chunk.id,
            "position": chunk.position,
            "heading_path": chunk.heading_path,
            "text": chunk.text,
            "token_count": chunk.token_count,
        }
        for chunk in chunks
    ]


def get_relationship_evidence(
    conn, settings: Settings, source_id: int, target_id: int
) -> list[dict[str, Any]]:
    _require_phase4(settings)
    return database.relationships_between(conn, source_id, target_id)


def resolve_article_id(conn, settings: Settings, query: str) -> int | None:
    """Helper for tools that accept human article selectors."""
    _require_phase4(settings)
    row = find_article(conn, query)
    return row.id if row else None


def full_text_search(
    conn, settings: Settings, query: str, *, limit_per_kind: int = 10
) -> dict[str, list[dict[str, Any]]]:
    _require_phase4(settings)
    return search_entry_point(conn, query, limit_per_kind=limit_per_kind)