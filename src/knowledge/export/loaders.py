"""Load rows for Obsidian export rendering (SQL stays here, not in render functions)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass

from ..storage.database import ArticleRow, list_articles
from .wiki_targets import article_path_export_maps, concept_filename_map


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
class ConceptArticleDetail:
    """Per-article mention detail for one concept (vault concept pages)."""

    id: int
    path: str
    title: str
    frequency: int
    in_heading: bool
    salient: bool
    quotes: tuple[str, ...]


@dataclass(frozen=True)
class RelatedEdgeView:
    source_id: int
    target_id: int
    relationship_type: str
    score: float
    evidence: list[dict]
    extraction_method: str = ""


@dataclass(frozen=True)
class ExportBundle:
    """Article targets come in two flavors: ``article_targets`` address notes
    in the exported standalone vault, ``source_article_targets`` address the
    Article sources in the repository (concept pages, related-article
    reports, and the ``report`` command) (#70)."""

    article_targets: dict[int, str]
    source_article_targets: dict[int, str]
    report_filenames: dict[int, str]
    concept_slug_by_name: dict[str, str]
    concept_files: dict[int, str]
    articles_by_id: dict[int, ArticleRow]


def load_export_bundle(conn: sqlite3.Connection) -> ExportBundle:
    articles = list_articles(conn)
    names = article_path_export_maps(articles)
    # Only approved concepts with at least one article mention get a page:
    # candidate noun phrases are curation proposals, not vault content.
    concept_rows = conn.execute(
        """
        SELECT c.* FROM concepts c
        WHERE c.status = 'approved'
          AND c.id IN (
              SELECT ac.concept_id FROM article_concepts ac
              UNION
              SELECT cc.concept_id FROM chunk_concepts cc
          )
        ORDER BY c.name
        """
    ).fetchall()
    concept_files = concept_filename_map(concept_rows)
    concept_slug_by_name = {row["name"]: concept_files[int(row["id"])] for row in concept_rows}
    return ExportBundle(
        article_targets=names.vault_wiki_targets,
        source_article_targets=names.source_wiki_targets,
        report_filenames=names.report_basenames,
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


def load_concept_article_details(conn: sqlite3.Connection, concept_id: int) -> tuple[ConceptArticleDetail, ...]:
    """Article mention details (frequency, salience, quotes) for one concept."""
    rows = conn.execute(
        """
        SELECT a.id, a.path, a.title, ac.frequency, ac.in_heading, ac.salient, ac.quotes
        FROM article_concepts ac
        JOIN articles a ON a.id = ac.article_id
        WHERE ac.concept_id = :cid
        ORDER BY ac.frequency DESC, a.path
        """,
        {"cid": concept_id},
    ).fetchall()
    return tuple(
        ConceptArticleDetail(
            id=int(row["id"]),
            path=row["path"],
            title=row["title"] or row["path"],
            frequency=int(row["frequency"] or 1),
            in_heading=bool(row["in_heading"]),
            salient=bool(row["salient"]),
            quotes=tuple(json.loads(row["quotes"] or "[]")),
        )
        for row in rows
    )


def load_related_edges(conn: sqlite3.Connection, article_id: int) -> list[RelatedEdgeView]:
    rows = conn.execute(
        """
        SELECT source_id, target_id, relationship_type, score, evidence, extraction_method
        FROM article_relationships
        WHERE (source_id = :aid OR target_id = :aid)
        """,
        {"aid": article_id},
    ).fetchall()
    edges = [
        RelatedEdgeView(
            source_id=int(row["source_id"]),
            target_id=int(row["target_id"]),
            relationship_type=row["relationship_type"],
            score=float(row["score"]),
            evidence=json.loads(row["evidence"]),
            extraction_method=row["extraction_method"],
        )
        for row in rows
    ]
    edges.sort(
        key=lambda edge: (
            edge.relationship_type,
            -edge.score,
            -len(edge.evidence),
            edge.source_id,
            edge.target_id,
        ),
    )
    return edges