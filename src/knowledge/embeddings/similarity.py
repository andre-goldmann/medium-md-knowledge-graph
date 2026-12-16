"""Chunk-level cosine similarity and article-level aggregation (stage 6).

Chunk similarity is the dot product of normalized embedding vectors. For each
article pair the top-k cross-article chunk matches above the chunk threshold
are retained as evidence; the article similarity score is the mean of the
top-k cross-article chunk matches without a threshold, so pairs just below the
evidence cutoff still carry their true semantic score for rules and
recalibration (``chunk_similarity`` evidence stays thresholded).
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
    raw_score: float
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
    raw_heaps: dict[tuple[int, int], list[tuple]] = {}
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
            entry = (match.score, match.source_chunk_id, match.target_chunk_id, match)
            heap = pair_heaps.setdefault(key, [])
            if len(heap) < top_k:
                heapq.heappush(heap, entry)
            elif entry[0] > heap[0][0]:
                heapq.heapreplace(heap, entry)
        # Unthresholded top-k per pair for the article semantic score.
        for offset in np.nonzero(scores >= 0.0)[0]:
            b = chunk_meta[i + 1 + int(offset)]
            if a.article_id == b.article_id:
                continue
            key = tuple(sorted((a.article_id, b.article_id)))
            entry = (float(scores[offset]), min(a.chunk_id, b.chunk_id), max(a.chunk_id, b.chunk_id))
            heap = raw_heaps.setdefault(key, [])
            if len(heap) < top_k:
                heapq.heappush(heap, entry)
            elif entry[0] > heap[0][0]:
                heapq.heapreplace(heap, entry)

    results: list[ArticlePairMatches] = []
    for key in sorted(set(pair_heaps) | set(raw_heaps)):
        heap = pair_heaps.get(key, [])
        matches = [item[3] for item in sorted(heap, key=lambda item: (-item[0], item[1], item[2]))]
        raw_heap = raw_heaps[key]
        raw_score = sum(item[0] for item in raw_heap) / len(raw_heap)
        score = sum(match.score for match in matches) / len(matches) if matches else 0.0
        results.append(
            ArticlePairMatches(
                article_a_id=key[0],
                article_b_id=key[1],
                article_score=score,
                raw_score=raw_score,
                matches=matches,
            )
        )
    return results
