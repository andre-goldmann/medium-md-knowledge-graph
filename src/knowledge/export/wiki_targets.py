from __future__ import annotations

from ..storage.database import ArticleRow
from .slugs import allocate_unique_slug, article_stem, colliding_article_stems, slugify


def article_wiki_targets(articles: list[ArticleRow]) -> dict[int, str]:
    """Vault-relative Obsidian link targets that preserve nested paths when needed."""
    colliding = colliding_article_stems(article.path for article in articles)
    targets: dict[int, str] = {}
    for article in articles:
        if article_stem(article.path).lower() in colliding:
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