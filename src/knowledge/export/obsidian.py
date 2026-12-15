"""Obsidian exports and ranked related-article reports (pipeline stage 7).

Concept overview pages are written to concepts/<concept-slug>.md and ranked,
evidence-cited related-article reports to export/related/<article-slug>.md.
Generated files never touch the source articles directory.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from ..storage.database import ArticleRow, list_articles
from .article_lookup import find_article
from .slugs import allocate_unique_slug, article_stem, slugify
from .validation import ensure_export_paths_safe
from .wiki_targets import article_wiki_targets, concept_filename_map


def article_row_map(conn: sqlite3.Connection) -> dict[int, ArticleRow]:
    return {article.id: article for article in list_articles(conn)}


def render_concept_page(
    conn: sqlite3.Connection,
    concept_row: sqlite3.Row,
    *,
    article_targets: dict[int, str],
) -> str:
    aliases = [
        row["alias"]
        for row in conn.execute(
            "SELECT alias FROM concept_aliases WHERE concept_id = ? ORDER BY alias",
            (concept_row["id"],),
        )
    ]
    articles = conn.execute(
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
        {"cid": concept_row["id"]},
    ).fetchall()

    lines = [f"# {concept_row['name']}", ""]
    lines.append(f"- Category: {concept_row['category']}")
    lines.append(f"- Status: {concept_row['status']}")
    if aliases:
        lines.append(f"- Aliases: {', '.join(aliases)}")
    lines.append("")
    lines.append("## Articles")
    if articles:
        for article in articles:
            target = article_targets.get(int(article["id"]), article_stem(article["path"]))
            lines.append(f"- [[{target}|{article['title'] or article['path']}]]")
    else:
        lines.append("- No articles mention this concept yet.")
    lines.append("")
    return "\n".join(lines)


def write_concept_pages(
    conn: sqlite3.Connection,
    concepts_dir: str | Path,
    *,
    articles_dir: Path | None = None,
) -> list[Path]:
    """Write one Obsidian concept page per concept, returning written paths.

    Distinct concept names that slugify identically (e.g. "C" and "C++") get
    a numeric suffix so one page can never overwrite another.
    """
    concepts_dir = Path(concepts_dir)
    if articles_dir is not None:
        ensure_export_paths_safe(Path(articles_dir), concepts_dir)
    concepts_dir.mkdir(parents=True, exist_ok=True)
    concept_rows = conn.execute("SELECT * FROM concepts ORDER BY name").fetchall()
    concept_files = concept_filename_map(concept_rows)
    article_targets = article_wiki_targets(list_articles(conn))
    written: list[Path] = []
    for row in concept_rows:
        page = concepts_dir / f"{concept_files[int(row['id'])]}.md"
        page.write_text(
            render_concept_page(conn, row, article_targets=article_targets),
            encoding="utf-8",
        )
        written.append(page)
    return written


def _wiki_link(article: ArticleRow, article_targets: dict[int, str]) -> str:
    display = article.title or article.path
    target = article_targets.get(article.id, article_stem(article.path))
    return f"[[{target}|{display}]]"


def _export_link_context(conn: sqlite3.Connection) -> tuple[dict[int, str], dict[str, str]]:
    articles = list_articles(conn)
    concept_rows = conn.execute("SELECT * FROM concepts ORDER BY name").fetchall()
    concept_files = concept_filename_map(concept_rows)
    slug_by_name = {row["name"]: concept_files[int(row["id"])] for row in concept_rows}
    return article_wiki_targets(articles), slug_by_name


def render_related_report(conn: sqlite3.Connection, article: ArticleRow, top_n: int) -> str:
    article_targets, concept_slug_by_name = _export_link_context(conn)
    return _render_related_report(
        conn, article, top_n, article_targets=article_targets, concept_slug_by_name=concept_slug_by_name
    )


def _render_related_report(
    conn: sqlite3.Connection,
    article: ArticleRow,
    top_n: int,
    *,
    article_targets: dict[int, str],
    concept_slug_by_name: dict[str, str],
) -> str:
    """Render the ranked, evidence-cited related-article report for one article."""
    articles = article_row_map(conn)
    related = conn.execute(
        """
        SELECT source_id, target_id, score, evidence
        FROM article_relationships
        WHERE relationship_type = 'RELATED_TO'
          AND (source_id = :aid OR target_id = :aid)
        """,
        {"aid": article.id},
    ).fetchall()
    # Ranked by score; score ties go to the edge citing the richer evidence.
    related = sorted(
        related,
        key=lambda row: (
            -row["score"],
            -len(json.loads(row["evidence"])),
            row["source_id"],
            row["target_id"],
        ),
    )[:top_n]

    explicit: list[str] = []
    shared: list[str] = []
    passages: list[str] = []
    for rank, row in enumerate(related, start=1):
        other_id = row["target_id"] if row["source_id"] == article.id else row["source_id"]
        other = articles.get(other_id)
        if other is None:
            continue
        score = f"{row['score']:.2f}"
        for item in json.loads(row["evidence"]):
            kind = item.get("type")
            if kind == "EXPLICIT_LINK":
                explicit.append(
                    f"{rank}. {_wiki_link(other, article_targets)} — score {score} — "
                    f"{item.get('link_type', 'link')} \"{item.get('label', '')}\" -> {item.get('target', '')}"
                )
            elif kind == "SHARED_CONCEPT":
                concept_name = item.get("concept", "")
                slug = concept_slug_by_name.get(concept_name, slugify(concept_name))
                shared.append(
                    f"{rank}. {_wiki_link(other, article_targets)} — score {score} — "
                    f"shares concept [[{slug}|{concept_name}]]"
                )
            elif kind == "SEMANTIC_SIMILARITY":
                passages.append(
                    f"{rank}. {_wiki_link(other, article_targets)} — score {score} — "
                    f"\"{item.get('source_section', '')}\" <-> \"{item.get('target_section', '')}\" "
                    f"(similarity {item.get('score', 0):.2f})"
                )

    lines = [f"# Related articles: {article.title or article.path}", ""]
    if not related:
        lines.append("No related articles found.")
        lines.append("")
        return "\n".join(lines)
    for heading, entries in (
        ("Explicit links", explicit),
        ("Shared concepts", shared),
        ("Similar passages", passages),
    ):
        if entries:
            lines.append(f"## {heading}")
            lines.extend(entries)
            lines.append("")
    return "\n".join(lines)


def _report_filenames(articles: list[ArticleRow]) -> dict[int, str]:
    """One distinct report filename (without extension) per article.

    Articles sharing a bare stem across subdirectories are named by the
    slugified relative path instead, so two reports can never overwrite
    each other; a residual slug clash gets a numeric suffix.
    """
    stem_counts: dict[str, int] = {}
    for article in articles:
        stem = article_stem(article.path).lower()
        stem_counts[stem] = stem_counts.get(stem, 0) + 1

    names: dict[int, str] = {}
    used: set[str] = set()
    for article in articles:
        if stem_counts[article_stem(article.path).lower()] > 1:
            base = slugify(article.path.removesuffix(".md"))
        else:
            base = article_stem(article.path)
        names[article.id] = allocate_unique_slug(base, used, case_insensitive=True)
    return names


def write_related_reports(
    conn: sqlite3.Connection,
    export_dir: str | Path,
    top_n: int,
    *,
    articles_dir: Path | None = None,
) -> list[Path]:
    """Write export/related/<article-slug>.md for every article."""
    export_dir = Path(export_dir)
    if articles_dir is not None:
        ensure_export_paths_safe(Path(articles_dir), export_dir)
    export_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    articles = list_articles(conn)
    filenames = _report_filenames(articles)
    article_targets = article_wiki_targets(articles)
    concept_rows = conn.execute("SELECT * FROM concepts ORDER BY name").fetchall()
    concept_files = concept_filename_map(concept_rows)
    concept_slug_by_name = {
        row["name"]: concept_files[int(row["id"])] for row in concept_rows
    }
    for article in articles:
        page = export_dir / f"{filenames[article.id]}.md"
        page.write_text(
            _render_related_report(
                conn,
                article,
                top_n,
                article_targets=article_targets,
                concept_slug_by_name=concept_slug_by_name,
            ),
            encoding="utf-8",
        )
        written.append(page)
    return written
