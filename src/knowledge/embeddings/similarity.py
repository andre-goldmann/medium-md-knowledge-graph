"""Chunk-level cosine similarity and article-level aggregation (stage 6).

Chunk similarity is the dot product of normalized embedding vectors. For each
article pair the top-k cross-article chunk matches above the chunk threshold
are retained; the article similarity score is the mean of those retained
matches, and the matched section headings are kept as evidence.
"""

from __future__ import annotations

import heapq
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

    pair_heaps: dict[tuple[int, int], list[tuple]] = {}
    for i, a in enumerate(chunk_meta[:-1]):
        scores = vectors[i + 1 :] @ vectors[i]
        for offset in np.nonzero(scores >= threshold)[0]:
            b = chunk_meta[i + 1 + int(offset)]
            if a.article_id == b.article_id:
                continue
            lo_id, hi_id = sorted((a.article_id, b.article_id))
            key = (lo_id, hi_id)
            if a.article_id <= b.article_id:
                source, target = a, b
            else:
                source, target = b, a
            match = ChunkMatch(
                source_chunk_id=source.chunk_id,
                target_chunk_id=target.chunk_id,
                score=float(scores[offset]),
                source_heading_path=source.heading_path,
                target_heading_path=target.heading_path,
            )
            entry = (-match.score, match.source_chunk_id, match.target_chunk_id, match)
            heap = pair_heaps.setdefault(key, [])
            if len(heap) < top_k:
                heapq.heappush(heap, entry)
            elif entry[0] < heap[0][0]:
                heapq.heapreplace(heap, entry)

    results: list[ArticlePairMatches] = []
    for (article_a, article_b), heap in pair_heaps.items():
        matches = [item[3] for item in sorted(heap, key=lambda item: (item[0], item[1], item[2]))]
        retained = matches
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
