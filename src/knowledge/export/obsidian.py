"""Orchestrate Obsidian export writes (load data, call pure renderers)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from ..storage.database import ArticleRow, list_articles
from .article_lookup import find_article
from .loaders import load_concept_page_data, load_export_bundle, load_related_edges, report_basenames
from .render import render_concept_page
from .render import render_related_report as format_related_report
from .validation import ensure_export_paths_safe


def write_concept_pages(
    conn: sqlite3.Connection,
    concepts_dir: str | Path,
    *,
    articles_dir: Path | None = None,
) -> list[Path]:
    concepts_dir = Path(concepts_dir)
    if articles_dir is not None:
        ensure_export_paths_safe(Path(articles_dir), concepts_dir)
    concepts_dir.mkdir(parents=True, exist_ok=True)
    bundle = load_export_bundle(conn)
    written: list[Path] = []
    for concept_id in bundle.concept_files:
        data = load_concept_page_data(conn, concept_id)
        page = concepts_dir / f"{bundle.concept_files[concept_id]}.md"
        page.write_text(
            render_concept_page(data, article_targets=bundle.article_targets),
            encoding="utf-8",
        )
        written.append(page)
    return written


def render_related_report(conn: sqlite3.Connection, article: ArticleRow, top_n: int) -> str:
    bundle = load_export_bundle(conn)
    edges = load_related_edges(conn, article.id)
    return format_related_report(
        article,
        edges,
        top_n,
        articles_by_id=bundle.articles_by_id,
        article_targets=bundle.article_targets,
        concept_slug_by_name=bundle.concept_slug_by_name,
    )


def write_related_reports(
    conn: sqlite3.Connection,
    export_dir: str | Path,
    top_n: int,
    *,
    articles_dir: Path | None = None,
) -> list[Path]:
    export_dir = Path(export_dir)
    if articles_dir is not None:
        ensure_export_paths_safe(Path(articles_dir), export_dir)
    export_dir.mkdir(parents=True, exist_ok=True)
    bundle = load_export_bundle(conn)
    articles = list_articles(conn)
    filenames = report_basenames(articles)
    written: list[Path] = []
    for article in articles:
        edges = load_related_edges(conn, article.id)
        page = export_dir / f"{filenames[article.id]}.md"
        page.write_text(
            format_related_report(
                article,
                edges,
                top_n,
                articles_by_id=bundle.articles_by_id,
                article_targets=bundle.article_targets,
                concept_slug_by_name=bundle.concept_slug_by_name,
            ),
            encoding="utf-8",
        )
        written.append(page)
    return written