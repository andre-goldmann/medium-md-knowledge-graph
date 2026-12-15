"""Orchestrate Obsidian export writes (load data, call pure renderers)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from ..storage.database import ArticleRow
from .article_lookup import find_article
from .loaders import ExportBundle, load_concept_page_data, load_export_bundle, load_related_edges
from .render import render_concept_page, render_related_report
from .validation import ensure_export_paths_safe

__all__ = [
    "find_article",
    "render_related_report_for_article",
    "write_concept_pages",
    "write_related_reports",
]


def write_concept_pages(
    conn: sqlite3.Connection,
    concepts_dir: str | Path,
    *,
    articles_dir: Path | None = None,
    bundle: ExportBundle | None = None,
) -> list[Path]:
    concepts_dir = Path(concepts_dir)
    if articles_dir is not None:
        ensure_export_paths_safe(Path(articles_dir), concepts_dir)
    concepts_dir.mkdir(parents=True, exist_ok=True)
    bundle = bundle or load_export_bundle(conn)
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


def render_related_report_for_article(
    conn: sqlite3.Connection, article: ArticleRow, top_n: int
) -> str:
    """Load export rows then render (tests and convenience callers)."""
    bundle = load_export_bundle(conn)
    edges = load_related_edges(conn, article.id)
    return render_related_report(article, edges, top_n, bundle=bundle)


def write_related_reports(
    conn: sqlite3.Connection,
    export_dir: str | Path,
    top_n: int,
    *,
    articles_dir: Path | None = None,
    bundle: ExportBundle | None = None,
) -> list[Path]:
    export_dir = Path(export_dir)
    if articles_dir is not None:
        ensure_export_paths_safe(Path(articles_dir), export_dir)
    export_dir.mkdir(parents=True, exist_ok=True)
    bundle = bundle or load_export_bundle(conn)
    written: list[Path] = []
    for article in bundle.articles_by_id.values():
        edges = load_related_edges(conn, article.id)
        page = export_dir / f"{bundle.report_filenames[article.id]}.md"
        page.write_text(
            render_related_report(article, edges, top_n, bundle=bundle),
            encoding="utf-8",
        )
        written.append(page)
    return written