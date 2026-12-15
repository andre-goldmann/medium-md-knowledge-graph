"""Pure Markdown renderers for Obsidian export (no database access)."""

from __future__ import annotations

from ..storage.database import ArticleRow
from ..storage.records import EvidenceType
from .loaders import ConceptPageData, ExportBundle, RelatedEdgeView
from .slugs import article_stem, slugify


def render_concept_page(data: ConceptPageData, *, article_targets: dict[int, str]) -> str:
    lines = [f"# {data.name}", ""]
    lines.append(f"- Category: {data.category}")
    lines.append(f"- Status: {data.status}")
    if data.aliases:
        lines.append(f"- Aliases: {', '.join(data.aliases)}")
    lines.append("")
    lines.append("## Articles")
    if data.articles:
        for article in data.articles:
            target = article_targets.get(article.id, article_stem(article.path))
            title = article.title or article.path
            lines.append(f"- [[{target}|{title}]]")
    else:
        lines.append("- No articles mention this concept yet.")
    lines.append("")
    return "\n".join(lines)


def _wiki_link(article: ArticleRow, article_targets: dict[int, str]) -> str:
    display = article.title or article.path
    target = article_targets.get(article.id, article_stem(article.path))
    return f"[[{target}|{display}]]"


def render_related_report(
    article: ArticleRow,
    related_edges: list[RelatedEdgeView],
    top_n: int,
    *,
    bundle: ExportBundle,
) -> str:
    articles_by_id = bundle.articles_by_id
    article_targets = bundle.article_targets
    concept_slug_by_name = bundle.concept_slug_by_name
    ranked = related_edges[:top_n]
    explicit: list[str] = []
    shared: list[str] = []
    passages: list[str] = []
    for rank, edge in enumerate(ranked, start=1):
        other_id = edge.target_id if edge.source_id == article.id else edge.source_id
        other = articles_by_id.get(other_id)
        if other is None:
            continue
        score = f"{edge.score:.2f}"
        for item in edge.evidence:
            kind = item.get("type")
            if kind == EvidenceType.EXPLICIT_LINK:
                explicit.append(
                    f"{rank}. {_wiki_link(other, article_targets)} — score {score} — "
                    f"{item.get('link_type', 'link')} \"{item.get('label', '')}\" -> {item.get('target', '')}"
                )
            elif kind == EvidenceType.SHARED_CONCEPT:
                concept_name = item.get("concept", "")
                slug = concept_slug_by_name.get(concept_name, slugify(concept_name))
                shared.append(
                    f"{rank}. {_wiki_link(other, article_targets)} — score {score} — "
                    f"shares concept [[{slug}|{concept_name}]]"
                )
            elif kind == EvidenceType.SEMANTIC_SIMILARITY:
                passages.append(
                    f"{rank}. {_wiki_link(other, article_targets)} — score {score} — "
                    f"\"{item.get('source_section', '')}\" <-> \"{item.get('target_section', '')}\" "
                    f"(similarity {item.get('score', 0):.2f})"
                )

    lines = [f"# Related articles: {article.title or article.path}", ""]
    if not ranked:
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