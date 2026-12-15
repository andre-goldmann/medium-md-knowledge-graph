"""Load rows for Obsidian export rendering (SQL stays here, not in render functions)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass

from ..storage.database import ArticleRow, list_articles
from .slugs import allocate_unique_slug, article_stem, colliding_article_stems, slugify
from .wiki_targets import article_wiki_targets, concept_filename_map


@dataclass(frozen=True)
class ConceptArticleLink:
    id: int
    path: str
    title: str


@dataclass(frozen=True)
class ConceptPageData:
    name: str
    category: str
    status: str
    aliases: tuple[str, ...]
    articles: tuple[ConceptArticleLink, ...]


@dataclass(frozen=True)
class RelatedEdgeView:
    source_id: int
    target_id: int
    score: float
    evidence: list[dict]


@dataclass(frozen=True)
class ExportBundle:
    article_targets: dict[int, str]
    concept_slug_by_name: dict[str, str]
    concept_files: dict[int, str]
    articles_by_id: dict[int, ArticleRow]


def load_export_bundle(conn: sqlite3.Connection) -> ExportBundle:
    articles = list_articles(conn)
    concept_rows = conn.execute("SELECT * FROM concepts ORDER BY name").fetchall()
    concept_files = concept_filename_map(concept_rows)
    concept_slug_by_name = {row["name"]: concept_files[int(row["id"])] for row in concept_rows}
    return ExportBundle(
        article_targets=article_wiki_targets(articles),
        concept_slug_by_name=concept_slug_by_name,
        concept_files=concept_files,
        articles_by_id={article.id: article for article in articles},
    )


def load_concept_page_data(conn: sqlite3.Connection, concept_id: int) -> ConceptPageData:
    row = conn.execute("SELECT * FROM concepts WHERE id = ?", (concept_id,)).fetchone()
    if row is None:
        raise ValueError(f"unknown concept id {concept_id}")
    aliases = tuple(
        alias_row["alias"]
        for alias_row in conn.execute(
            "SELECT alias FROM concept_aliases WHERE concept_id = ? ORDER BY alias",
            (concept_id,),
        )
    )
    article_rows = conn.execute(
        """
        SELECT DISTINCT a.id, a.path, a.title
        FROM articles a
        WHERE a.id IN (
            SELECT ac.article_id FROM article_concepts ac WHERE ac.concept_id = :cid
            UNION
            SELECT ch.article_id FROM chunk_concepts cc
            JOIN chunks ch ON ch.id = cc.chunk_id WHERE cc.concept_id = :cid
        )
        ORDER BY a.path
        """,
        {"cid": concept_id},
    ).fetchall()
    articles = tuple(
        ConceptArticleLink(id=int(item["id"]), path=item["path"], title=item["title"] or "")
        for item in article_rows
    )
    return ConceptPageData(
        name=row["name"],
        category=row["category"],
        status=row["status"],
        aliases=aliases,
        articles=articles,
    )


def load_related_edges(conn: sqlite3.Connection, article_id: int) -> list[RelatedEdgeView]:
    rows = conn.execute(
        """
        SELECT source_id, target_id, score, evidence
        FROM article_relationships
        WHERE relationship_type = 'RELATED_TO'
          AND (source_id = :aid OR target_id = :aid)
        """,
        {"aid": article_id},
    ).fetchall()
    edges = [
        RelatedEdgeView(
            source_id=int(row["source_id"]),
            target_id=int(row["target_id"]),
            score=float(row["score"]),
            evidence=json.loads(row["evidence"]),
        )
        for row in rows
    ]
    edges.sort(
        key=lambda edge: (
            -edge.score,
            -len(edge.evidence),
            edge.source_id,
            edge.target_id,
        ),
    )
    return edges


def report_basenames(articles: list[ArticleRow]) -> dict[int, str]:
    colliding = colliding_article_stems(article.path for article in articles)
    names: dict[int, str] = {}
    used: set[str] = set()
    for article in articles:
        if article_stem(article.path).lower() in colliding:
            base = slugify(article.path.removesuffix(".md"))
        else:
            base = article_stem(article.path)
        names[article.id] = allocate_unique_slug(base, used, case_insensitive=True)
    return names