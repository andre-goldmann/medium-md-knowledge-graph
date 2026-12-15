"""Obsidian exports and ranked related-article reports (pipeline stage 7).

Concept overview pages are written to concepts/<concept-slug>.md and ranked,
evidence-cited related-article reports to export/related/<article-slug>.md.
Generated files never touch the source articles directory.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

from ..storage.database import ArticleRow, list_articles

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(text: str) -> str:
    """Obsidian-friendly slug: lowercase alphanumeric words joined by dashes."""
    return _SLUG_RE.sub("-", text.strip().lower()).strip("-") or "untitled"


def article_stem(path: str) -> str:
    return Path(path).stem


def _article_titles(conn: sqlite3.Connection) -> dict[int, ArticleRow]:
    return {article.id: article for article in list_articles(conn)}


def render_concept_page(conn: sqlite3.Connection, concept_row: sqlite3.Row) -> str:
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
            lines.append(
                f"- [[{article_stem(article['path'])}|{article['title'] or article['path']}]]"
            )
    else:
        lines.append("- No articles mention this concept yet.")
    lines.append("")
    return "\n".join(lines)


def write_concept_pages(conn: sqlite3.Connection, concepts_dir: str | Path) -> list[Path]:
    """Write one Obsidian concept page per concept, returning written paths."""
    concepts_dir = Path(concepts_dir)
    concepts_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    rows = conn.execute("SELECT * FROM concepts ORDER BY name").fetchall()
    for row in rows:
        page = concepts_dir / f"{slugify(row['name'])}.md"
        page.write_text(render_concept_page(conn, row), encoding="utf-8")
        written.append(page)
    return written


def _wiki_link(article: ArticleRow) -> str:
    display = article.title or article.path
    return f"[[{article_stem(article.path)}|{display}]]"


def render_related_report(conn: sqlite3.Connection, article: ArticleRow, top_n: int) -> str:
    """Render the ranked, evidence-cited related-article report for one article."""
    articles = _article_titles(conn)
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
                    f"{rank}. {_wiki_link(other)} — score {score} — "
                    f"{item.get('link_type', 'link')} \"{item.get('label', '')}\" -> {item.get('target', '')}"
                )
            elif kind == "SHARED_CONCEPT":
                shared.append(
                    f"{rank}. {_wiki_link(other)} — score {score} — shares concept [[{slugify(item['concept'])}|{item['concept']}]]"
                )
            elif kind == "SEMANTIC_SIMILARITY":
                passages.append(
                    f"{rank}. {_wiki_link(other)} — score {score} — "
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


def write_related_reports(conn: sqlite3.Connection, export_dir: str | Path, top_n: int) -> list[Path]:
    """Write export/related/<article-slug>.md for every article."""
    export_dir = Path(export_dir)
    export_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for article in list_articles(conn):
        page = export_dir / f"{article_stem(article.path)}.md"
        page.write_text(render_related_report(conn, article, top_n), encoding="utf-8")
        written.append(page)
    return written


def find_article(conn: sqlite3.Connection, query: str) -> ArticleRow | None:
    """Locate an article by id, relative path, file stem, or exact title."""
    articles = list_articles(conn)
    stripped = query.strip()
    if stripped.isdigit():
        target_id = int(stripped)
        for article in articles:
            if article.id == target_id:
                return article
    lowered = stripped.lower()
    for article in articles:
        if article.path.lower() == lowered:
            return article
    for article in articles:
        if article_stem(article.path).lower() == lowered:
            return article
    for article in articles:
        if article.title and article.title.lower() == lowered:
            return article
    return None
