"""Stage 5: embedding generation and the cached embedding matrix."""

import numpy as np

from knowledge.embeddings.encoder import EMBEDDING_DIM, embedding_input
from knowledge.graph.builder import run_pipeline
from knowledge.storage import database

ARTICLE_A = "building-event-driven-microservices.md"


def test_embedding_input_prepends_heading_path():
    assert embedding_input("A > B", "body") == "A > B\nbody"
    assert embedding_input("", "body") == "body"


def test_matrix_shape_dtype_and_normalization(settings, corpus, nlp, fake_encode, tokenizer):
    stats = run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    matrix = np.load(settings.paths.embeddings_path)
    assert matrix.dtype == np.float32
    assert matrix.shape == (stats.chunks_stored, EMBEDDING_DIM)
    assert np.allclose(np.linalg.norm(matrix, axis=1), 1.0, atol=1e-5)


def test_embedding_indices_are_contiguous_in_canonical_order(
    settings, corpus, nlp, fake_encode, tokenizer
):
    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    conn = database.connect(settings.paths.database_path)
    try:
        rows = conn.execute(
            "SELECT c.embedding_index, a.path, c.position FROM chunks c"
            " JOIN articles a ON a.id = c.article_id ORDER BY a.path, c.position"
        ).fetchall()
    finally:
        conn.close()
    assert [row["embedding_index"] for row in rows] == list(range(len(rows)))
    positions_by_article: dict[str, list[int]] = {}
    for row in rows:
        positions_by_article.setdefault(row["path"], []).append(row["position"])
    assert all(
        positions == sorted(positions) == list(range(len(positions)))
        for positions in positions_by_article.values()
    )


def test_editing_one_article_reencodes_only_its_chunks(
    settings, corpus, nlp, fake_encode, tokenizer
):
    first = run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    total = first.chunks_stored

    target = settings.paths.articles_dir / ARTICLE_A
    original = target.read_text(encoding="utf-8")
    edited = original.replace(
        "We deploy each service with Docker and watch the release pipeline dashboards.",
        "We deploy each service with Docker and watch the release pipeline dashboards every morning.",
    )
    assert edited != original
    target.write_text(edited, encoding="utf-8")

    second = run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    assert second.processed == 1
    assert second.embeddings_encoded == 1
    assert second.embeddings_cached == total - 1

    conn = database.connect(settings.paths.database_path)
    try:
        indices = [
            row["embedding_index"]
            for row in conn.execute(
                "SELECT c.embedding_index FROM chunks c"
                " JOIN articles a ON a.id = c.article_id ORDER BY a.path, c.position"
            )
        ]
    finally:
        conn.close()
    matrix = np.load(settings.paths.embeddings_path)
    assert indices == list(range(len(indices)))
    assert matrix.shape[0] == len(indices)
