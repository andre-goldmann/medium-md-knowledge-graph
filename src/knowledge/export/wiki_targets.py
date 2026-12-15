from __future__ import annotations

from ..storage.database import ArticleRow
from .slugs import allocate_unique_slug, article_stem, colliding_article_stems, slugify


def article_path_export_maps(
    articles: list[ArticleRow],
) -> tuple[dict[int, str], dict[int, str]]:
    """Wiki-link targets and flat report basenames using one collision policy."""
    colliding = colliding_article_stems(article.path for article in articles)
    targets: dict[int, str] = {}
    report_names: dict[int, str] = {}
    used: set[str] = set()
    for article in articles:
        stem_key = article_stem(article.path).lower()
        if stem_key in colliding:
            disambiguator = article.path.removesuffix(".md")
            targets[article.id] = disambiguator
            base = slugify(disambiguator)
        else:
            base = article_stem(article.path)
            targets[article.id] = base
        report_names[article.id] = allocate_unique_slug(base, used, case_insensitive=True)
    return targets, report_names


def article_wiki_targets(articles: list[ArticleRow]) -> dict[int, str]:
    """Vault-relative Obsidian link targets that preserve nested paths when needed."""
    targets, _ = article_path_export_maps(articles)
    return targets


def concept_filename_map(rows) -> dict[int, str]:
    used: set[str] = set()
    mapping: dict[int, str] = {}
    for row in rows:
        mapping[int(row["id"])] = allocate_unique_slug(slugify(row["name"]), used)
    return mapping