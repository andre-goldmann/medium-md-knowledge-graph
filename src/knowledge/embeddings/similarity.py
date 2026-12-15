"""Chunk-level cosine similarity and article-level aggregation (stage 6).

Chunk similarity is the dot product of normalized embedding vectors. For each
article pair the top-k cross-article chunk matches above the chunk threshold
are retained; the article similarity score is the mean of those retained
matches, and the matched section headings are kept as evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np


@dataclass(frozen=True)
class ChunkMeta:
    chunk_id: int
    article_id: int
    heading_path: str


@dataclass(frozen=True)
class ChunkMatch:
    source_chunk_id: int
    target_chunk_id: int
    score: float
    source_heading_path: str
    target_heading_path: str


@dataclass(frozen=True)
class ArticlePairMatches:
    article_a_id: int
    article_b_id: int
    article_score: float
    matches: list[ChunkMatch]


def compute_article_pair_matches(
    matrix: np.ndarray,
    chunk_meta: Sequence[ChunkMeta],
    top_k: int,
    threshold: float,
) -> list[ArticlePairMatches]:
    """Retain the top-k cross-article chunk matches per article pair."""
    if len(chunk_meta) < 2:
        return []
    vectors = np.asarray(matrix, dtype=np.float32)
    sims = vectors @ vectors.T

    pair_matches: dict[tuple[int, int], list[ChunkMatch]] = {}
    n = len(chunk_meta)
    for i in range(n):
        for j in range(i + 1, n):
            a, b = chunk_meta[i], chunk_meta[j]
            if a.article_id == b.article_id:
                continue
            score = float(sims[i, j])
            if score < threshold:
                continue
            first, second = (a, b) if a.chunk_id < b.chunk_id else (b, a)
            key = (first.article_id, second.article_id)
            pair_matches.setdefault(key, []).append(
                ChunkMatch(
                    source_chunk_id=first.chunk_id,
                    target_chunk_id=second.chunk_id,
                    score=score,
                    source_heading_path=first.heading_path,
                    target_heading_path=second.heading_path,
                )
            )

    results: list[ArticlePairMatches] = []
    for (article_a, article_b), matches in pair_matches.items():
        matches.sort(key=lambda match: -match.score)
        retained = matches[:top_k]
        score = sum(match.score for match in retained) / len(retained)
        results.append(
            ArticlePairMatches(
                article_a_id=article_a,
                article_b_id=article_b,
                article_score=score,
                matches=retained,
            )
        )
    results.sort(key=lambda pair: (pair.article_a_id, pair.article_b_id))
    return results
