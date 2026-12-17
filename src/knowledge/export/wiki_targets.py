from __future__ import annotations

from dataclasses import dataclass

from ..storage.database import ArticleRow
from .slugs import allocate_unique_slug, article_stem, colliding_article_stems, slugify


@dataclass(frozen=True)
class ArticleExportNames:
    """Per-article export names that share one collision policy.

    ``vault_wiki_targets`` address notes in the exported standalone vault,
    where a unique stem is flattened to ``articles/<stem>`` and colliding
    stems keep their source folder. ``source_wiki_targets`` address the
    Article sources in the repository, which always keep their
    subdirectories (``articles/guides/post``) (#70).
    """

    vault_wiki_targets: dict[int, str]
    source_wiki_targets: dict[int, str]
    report_basenames: dict[int, str]


def source_wiki_target(article: ArticleRow) -> str:
    """Wiki target addressing the Article source in the repository (#70)."""
    return f"articles/{article.path.removesuffix('.md')}"


def article_path_export_maps(articles: list[ArticleRow]) -> ArticleExportNames:
    """Wiki-link targets and flat report basenames using one collision policy.

    The standalone vault and the repository need different targets for the
    same Article: the vault note for a unique stem is flattened, while the
    repository source keeps its subdirectory. Colliding stems fall back to
    the full relative path without extension in both maps.
    """
    colliding = colliding_article_stems(article.path for article in articles)
    vault_wiki_targets: dict[int, str] = {}
    source_wiki_targets: dict[int, str] = {}
    report_basenames: dict[int, str] = {}
    used: set[str] = set()
    for article in articles:
        stem_key = article_stem(article.path).lower()
        if stem_key in colliding:
            disambiguator = article.path.removesuffix(".md")
            vault_wiki_targets[article.id] = f"articles/{disambiguator}"
            base = slugify(disambiguator)
        else:
            base = article_stem(article.path)
            vault_wiki_targets[article.id] = f"articles/{base}"
        source_wiki_targets[article.id] = source_wiki_target(article)
        report_basenames[article.id] = allocate_unique_slug(base, used, case_insensitive=True)
    return ArticleExportNames(
        vault_wiki_targets=vault_wiki_targets,
        source_wiki_targets=source_wiki_targets,
        report_basenames=report_basenames,
    )


def concept_filename_map(rows) -> dict[int, str]:
    used: set[str] = set()
    mapping: dict[int, str] = {}
    for row in rows:
        mapping[int(row["id"])] = allocate_unique_slug(slugify(row["name"]), used)
    return mapping