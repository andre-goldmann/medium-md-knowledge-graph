"""CPU embedding generation with a persistent vector cache (pipeline stage 5).

Chunks are embedded as heading path + chunk text within the 256-token budget,
in batches, L2-normalized. The matrix is rebuilt in canonical
(article path, position) order with fresh contiguous indices; unchanged chunks
reuse cached vectors keyed by (embedding input hash, model version).
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable, Sequence

import numpy as np

EMBEDDING_DIM = 384

EncodeFn = Callable[[Sequence[str]], np.ndarray]


def embedding_input(heading_path: str, text: str) -> str:
    """The text handed to the encoder: heading context prepended to the chunk."""
    return f"{heading_path}\n{text}" if heading_path else text


def input_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def normalize_rows(matrix: np.ndarray) -> np.ndarray:
    """L2-normalize every row of the matrix (zero rows stay zero)."""
    matrix = np.asarray(matrix, dtype=np.float32)
    if matrix.size == 0:
        return matrix.reshape(0, EMBEDDING_DIM).astype(np.float32)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0.0] = 1.0
    return (matrix / norms).astype(np.float32)


def embed_chunks(
    inputs: Sequence[str],
    encode_fn: EncodeFn,
    model_version: str,
    fetch_cache: Callable[[str, Sequence[str]], dict[str, bytes]],
    store_cache: Callable[[str, Sequence[tuple[str, int, bytes]]], None],
) -> tuple[np.ndarray, int, int]:
    """Build the embedding matrix for all chunk inputs in canonical order.

    Returns (matrix, encoded_count, cached_count). Misses are encoded in a
    single batched pass and written back to the cache.
    """
    hashes = [input_hash(text) for text in inputs]
    matrix = np.zeros((len(inputs), EMBEDDING_DIM), dtype=np.float32)
    if not inputs:
        return matrix, 0, 0

    cached = fetch_cache(model_version, hashes)
    misses: list[int] = [i for i, digest in enumerate(hashes) if digest not in cached]
    if misses:
        vectors = np.asarray(encode_fn([inputs[i] for i in misses]), dtype=np.float32).reshape(len(misses), -1)
        for row, i in enumerate(misses):
            matrix[i] = vectors[row]
    for i, digest in enumerate(hashes):
        if digest in cached:
            matrix[i] = np.frombuffer(cached[digest], dtype=np.float32)
    if misses:
        store_cache(
            model_version,
            [(hashes[i], matrix.shape[1], matrix[i].astype(np.float32).tobytes()) for i in misses],
        )
    return normalize_rows(matrix), len(misses), len(inputs) - len(misses)


def save_matrix(matrix: np.ndarray, embeddings_path: str | Path) -> None:
    """Persist the float32 embedding matrix, creating parent directories."""
    path = Path(embeddings_path)
    if path.parent and not path.parent.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, np.asarray(matrix, dtype=np.float32))


def encode_fn_from_model(model, embeddings_settings) -> EncodeFn:
    """Batched CPU encoding from a loaded SentenceTransformer model."""
    batch_size = embeddings_settings.batch_size
    normalize = embeddings_settings.normalize

    def encode(texts: Sequence[str]) -> np.ndarray:
        return model.encode(
            list(texts),
            batch_size=batch_size,
            normalize_embeddings=normalize,
            convert_to_numpy=True,
        )

    return encode


def load_sentence_transformer(embeddings_settings):
    """Load the configured sentence-transformers model (heavy import)."""
    from sentence_transformers import SentenceTransformer  # deferred: heavy import

    return SentenceTransformer(embeddings_settings.model_name, device=embeddings_settings.device)


def build_encode_fn(embeddings_settings) -> EncodeFn:
    """Production encoder: loads the model once, then encodes in batches."""
    return encode_fn_from_model(load_sentence_transformer(embeddings_settings), embeddings_settings)
