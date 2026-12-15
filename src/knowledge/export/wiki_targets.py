from __future__ import annotations

from ..storage.database import ArticleRow
from .slugs import allocate_unique_slug, article_stem, slugify


def article_wiki_targets(articles: list[ArticleRow]) -> dict[int, str]:
    """Vault-relative Obsidian link targets that preserve nested paths when needed."""
    stem_counts: dict[str, int] = {}
    for article in articles:
        key = article_stem(article.path).lower()
        stem_counts[key] = stem_counts.get(key, 0) + 1
    targets: dict[int, str] = {}
    for article in articles:
        if stem_counts[article_stem(article.path).lower()] > 1:
            targets[article.id] = article.path.removesuffix(".md")
        else:
            targets[article.id] = article_stem(article.path)
    return targets


def concept_filename_map(rows) -> dict[int, str]:
    used: set[str] = set()
    mapping: dict[int, str] = {}
    for row in rows:
        mapping[int(row["id"])] = allocate_unique_slug(slugify(row["name"]), used)
    return mapping