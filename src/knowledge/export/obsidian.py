"""Orchestrate Obsidian export writes (load data, call pure renderers)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from ..settings import Settings
from .article_lookup import find_article
from .loaders import ExportBundle, load_concept_page_data, load_export_bundle, load_related_edges
from .render import render_concept_page, render_related_report
from .validation import ensure_export_paths_safe

__all__ = [
    "export_related_dir",
    "find_article",
    "prune_stale_markdown",
    "write_concept_pages",
    "write_export",
    "write_related_reports",
]


def prune_stale_markdown(directory: Path, keep_stems: set[str]) -> int:
    """Remove .md files no longer produced by the current export (stale notes
    from removed articles/concepts must not linger in a regenerated vault)."""
    removed = 0
    if not directory.exists():
        return 0
    for page in directory.glob("*.md"):
        if page.stem not in keep_stems:
            page.unlink()
            removed += 1
    return removed


def export_related_dir(settings: Settings) -> Path:
    """The related-article report directory: export/related next to concepts/."""
    return Path(settings.paths.concepts_dir).parent / "export" / "related"


def write_export(
    conn: sqlite3.Connection, settings: Settings
) -> tuple[list[Path], list[Path]]:
    """Load one bundle and write concept pages plus related-article reports."""
    articles_dir = Path(settings.paths.articles_dir)
    bundle = load_export_bundle(conn)
    concept_pages = write_concept_pages(
        conn, settings.paths.concepts_dir, articles_dir=articles_dir, bundle=bundle
    )
    reports = write_related_reports(
        conn,
        export_related_dir(settings),
        settings.export.related_top_n,
        articles_dir=articles_dir,
        bundle=bundle,
    )
    return concept_pages, reports


def _loaded_bundle(conn: sqlite3.Connection, bundle: ExportBundle | None) -> ExportBundle:
    if bundle is None:
        return load_export_bundle(conn)
    return bundle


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
    bundle = _loaded_bundle(conn, bundle)
    prune_stale_markdown(concepts_dir, set(bundle.concept_files.values()))
    written: list[Path] = []
    for concept_id in bundle.concept_files:
        data = load_concept_page_data(conn, concept_id)
        page = concepts_dir / f"{bundle.concept_files[concept_id]}.md"
        page.write_text(
            render_concept_page(data, article_targets=bundle.source_article_targets),
            encoding="utf-8",
        )
        written.append(page)
    return written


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
    bundle = _loaded_bundle(conn, bundle)
    prune_stale_markdown(export_dir, set(bundle.report_filenames.values()))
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