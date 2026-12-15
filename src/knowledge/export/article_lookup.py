from __future__ import annotations

import sqlite3

from ..storage.database import ArticleRow, list_articles
from .slugs import article_stem


def find_article(conn: sqlite3.Connection, query: str) -> ArticleRow | None:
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
    stem_matches = [a for a in articles if article_stem(a.path).lower() == lowered]
    if len(stem_matches) == 1:
        return stem_matches[0]
    for article in articles:
        if article.title and article.title.lower() == lowered:
            return article
    return None