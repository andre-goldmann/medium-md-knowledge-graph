"""Pure Markdown renderers for Obsidian export (no database access)."""

from __future__ import annotations

from ..storage.database import ArticleRow
from ..storage.records import EvidenceType
from .loaders import ConceptPageData, ExportBundle, RelatedEdgeView
from .slugs import slugify

RELATIONSHIP_HEADINGS = {
    "RELATED_TO": "Related articles (RELATED_TO)",
    "SHARES_CONCEPT": "Shared concepts (SHARES_CONCEPT)",
    "SEMANTICALLY_SIMILAR": "Semantically similar (SEMANTICALLY_SIMILAR)",
    "LINKS_TO": "Explicit links (LINKS_TO)",
}
_RELATIONSHIP_ORDER = ["RELATED_TO", "SHARES_CONCEPT", "SEMANTICALLY_SIMILAR", "LINKS_TO"]


def render_concept_page(data: ConceptPageData, *, article_targets: dict[int, str]) -> str:
    lines = ["---", f"title: \"{data.name}\"", "type: concept", f"category: {data.category}"]
    if data.aliases:
        lines.append("aliases:")
        lines.extend(f"  - {alias}" for alias in data.aliases)
    lines.append("---")
    lines.append("")
    lines.append(f"# {data.name}")
    lines.append("")
    lines.append(f"- Category: {data.category}")
    lines.append(f"- Status: {data.status}")
    if data.aliases:
        lines.append(f"- Aliases: {', '.join(data.aliases)}")
    lines.append("")
    lines.append("## Articles")
    if data.articles:
        for article in data.articles:
            target = article_targets.get(
                article.id, f"articles/{article.path.removesuffix('.md')}"
            )
            title = article.title or article.path
            lines.append(f"- [[{target}|{title}]]")
    else:
        lines.append("- No articles mention this concept yet.")
    lines.append("")
    return "\n".join(lines)


def _wiki_link(article: ArticleRow, article_targets: dict[int, str]) -> str:
    display = article.title or article.path
    target = article_targets.get(
        article.id, f"articles/{article.path.removesuffix('.md')}"
    )
    return f"[[{target}|{display}]]"


def _concept_link(concept_name: str, concept_slug_by_name: dict[str, str]) -> str:
    slug = concept_slug_by_name.get(concept_name, slugify(concept_name))
    return f"[[concepts/{slug}|{concept_name}]]"


def _edge_partner(article: ArticleRow, edge: RelatedEdgeView, articles_by_id) -> ArticleRow | None:
    other_id = edge.target_id if edge.source_id == article.id else edge.source_id
    return articles_by_id.get(other_id)


def _evidence_line(edge: RelatedEdgeView, item: dict, other_link: str, concepts) -> str:
    kind = item.get("type")
    score = f"{edge.score:.2f}"
    if kind == EvidenceType.RULE:
        rules = ", ".join(item.get("rules", [])) or "no rule"
        return (
            f"- {other_link} — score {score} — rules: `{rules}` "
            f"(semantic {item.get('semantic_score', 0):.2f}, "
            f"IDF sum {item.get('specific_idf_sum', 0):.2f}, "
            f"{item.get('specific_shared_concepts', 0)} specific shared concepts)"
        )
    if kind == EvidenceType.EXPLICIT_LINK:
        return (
            f"- {other_link} — score {score} — "
            f"{item.get('link_type', 'link')} \"{item.get('label', '')}\" -> {item.get('target', '')}"
        )
    if kind == EvidenceType.SHARED_CONCEPT:
        concept_name = item.get("concept", "")
        line = (
            f"- {other_link} — score {score} — shares concept {_concept_link(concept_name, concepts)}"
        )
        source_quotes = item.get("source_quotes") or []
        target_quotes = item.get("target_quotes") or []
        if source_quotes:
            line += f" — quote: \"{source_quotes[0]}\""
        elif target_quotes:
            line += f" — quote: \"{target_quotes[0]}\""
        return line
    if kind == EvidenceType.SEMANTIC_SIMILARITY:
        return (
            f"- {other_link} — score {score} — "
            f"\"{item.get('source_section', '')}\" <-> \"{item.get('target_section', '')}\" "
            f"(similarity {item.get('score', 0):.2f})"
        )
    if kind == EvidenceType.GENERIC_CONCEPTS_IGNORED:
        return (
            f"- {other_link} — score {score} — generic concepts ignored: "
            f"{', '.join(item.get('concepts', []))}"
        )
    return f"- {other_link} — score {score}"


def render_related_report(
    article: ArticleRow,
    related_edges: list[RelatedEdgeView],
    top_n: int,
    *,
    bundle: ExportBundle,
) -> str:
    articles_by_id = bundle.articles_by_id
    # Reports live in the repository and must address the Article sources,
    # subdirectories included — not the flattened standalone-vault notes (#70).
    article_targets = bundle.source_article_targets
    concept_slug_by_name = bundle.concept_slug_by_name

    # Group every relationship before capping: the loader sorts by type, so
    # truncating the sorted list first would let a large early category
    # consume the whole allowance and hide later categories despite their
    # separate per-category limits (#71).
    by_type: dict[str, list[RelatedEdgeView]] = {}
    for edge in related_edges:
        by_type.setdefault(edge.relationship_type, []).append(edge)

    lines = [f"# Related articles: {article.title or article.path}", ""]
    if not related_edges:
        lines.append("No related articles found.")
        lines.append("")
        return "\n".join(lines)

    for relationship_type in _RELATIONSHIP_ORDER:
        edges = by_type.get(relationship_type, [])[:top_n]
        if not edges:
            continue
        lines.append(f"## {RELATIONSHIP_HEADINGS[relationship_type]}")
        for edge in edges:
            other = _edge_partner(article, edge, articles_by_id)
            if other is None:
                continue
            other_link = _wiki_link(other, article_targets)
            for item in edge.evidence:
                if item.get("type") == EvidenceType.GENERIC_CONCEPTS_IGNORED:
                    continue
                lines.append(_evidence_line(edge, item, other_link, concept_slug_by_name))
        lines.append("")
    return "\n".join(lines)
