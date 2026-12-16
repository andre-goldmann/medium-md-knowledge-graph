from __future__ import annotations

from dataclasses import dataclass

from ..storage.database import ArticleRow
from .slugs import allocate_unique_slug, article_stem, colliding_article_stems, slugify


@dataclass(frozen=True)
class ArticleExportNames:
    """Per-article export names that share one collision policy."""

    wiki_targets: dict[int, str]
    report_basenames: dict[int, str]


def article_path_export_maps(articles: list[ArticleRow]) -> ArticleExportNames:
    """Wiki-link targets and flat report basenames using one collision policy.

    Wiki targets are path-qualified (``articles/<stem>``) so links resolve in
    both the repository vault and the exported standalone vault; colliding
    stems fall back to the full relative path without extension.
    """
    colliding = colliding_article_stems(article.path for article in articles)
    wiki_targets: dict[int, str] = {}
    report_basenames: dict[int, str] = {}
    used: set[str] = set()
    for article in articles:
        stem_key = article_stem(article.path).lower()
        if stem_key in colliding:
            disambiguator = article.path.removesuffix(".md")
            wiki_targets[article.id] = disambiguator
            base = slugify(disambiguator)
        else:
            base = article_stem(article.path)
            wiki_targets[article.id] = f"articles/{base}"
        report_basenames[article.id] = allocate_unique_slug(base, used, case_insensitive=True)
    return ArticleExportNames(wiki_targets=wiki_targets, report_basenames=report_basenames)


def concept_filename_map(rows) -> dict[int, str]:
    used: set[str] = set()
    mapping: dict[int, str] = {}
    for row in rows:
        mapping[int(row["id"])] = allocate_unique_slug(slugify(row["name"]), used)
    return mapping