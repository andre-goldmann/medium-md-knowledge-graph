"""Opt-in integration test with the real spaCy and MiniLM models.

Run explicitly with `pytest -m slow` (the default suite deselects it). The
test never downloads anything: it skips when either model is not available
locally.
"""

import numpy as np
import pytest

from knowledge.embeddings.encoder import EMBEDDING_DIM
from knowledge.graph.builder import run_pipeline
from knowledge.storage import database

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
SPACY_MODEL = "en_core_web_sm"


def _models_available() -> tuple[bool, str]:
    try:
        import spacy

        spacy.load(SPACY_MODEL)
    except Exception:
        return False, f"spaCy model '{SPACY_MODEL}' is not provisioned"
    try:
        from huggingface_hub import hf_hub_download

        hf_hub_download(repo_id=MODEL_NAME, filename="config.json", local_files_only=True)
    except Exception:
        return False, f"'{MODEL_NAME}' checkpoint is not in the local Hugging Face cache"
    return True, ""


@pytest.mark.slow
def test_real_models_end_to_end(settings, corpus, article_snapshot):
    available, reason = _models_available()
    if not available:
        pytest.skip(reason)

    before = article_snapshot(settings)
    stats = run_pipeline(settings, force=True)  # no injections: real models only

    assert stats.processed == 4
    assert stats.embeddings_cached == 0  # fresh cache in a temporary directory
    assert stats.embeddings_encoded == stats.chunks_stored

    matrix = np.load(settings.paths.embeddings_path)
    assert matrix.dtype == np.float32
    assert matrix.shape == (stats.chunks_stored, EMBEDDING_DIM)
    assert np.allclose(np.linalg.norm(matrix, axis=1), 1.0, atol=1e-5)

    conn = database.connect(settings.paths.database_path)
    try:
        indices = [
            row["embedding_index"]
            for row in conn.execute(
                "SELECT c.embedding_index FROM chunks c"
                " JOIN articles a ON a.id = c.article_id ORDER BY a.path, c.position"
            )
        ]
        ruler_rows = conn.execute(
            "SELECT COUNT(*) FROM chunk_concepts WHERE method = 'spacy_entity_ruler'"
        ).fetchone()[0]
        fts_rows = conn.execute("SELECT COUNT(*) FROM articles_fts").fetchone()[0]
        ab_edges = conn.execute(
            """
            SELECT r.relationship_type FROM article_relationships r
            JOIN articles sa ON sa.id = r.source_id
            JOIN articles ta ON ta.id = r.target_id
            WHERE sa.path = 'building-event-driven-microservices.md'
              AND ta.path = 'streaming-data-with-apache-kafka.md'
            """
        ).fetchall()
        similarities = conn.execute(
            "SELECT COUNT(*) FROM chunk_similarities"
        ).fetchone()[0]
    finally:
        conn.close()

    assert indices == list(range(len(indices)))
    assert ruler_rows > 0
    assert fts_rows == 4
    assert similarities > 0
    edge_types = {row["relationship_type"] for row in ab_edges}
    assert {"LINKS_TO", "SHARES_CONCEPT", "RELATED_TO"} <= edge_types

    kafka_page = (settings.paths.concepts_dir / "apache-kafka.md").read_text(encoding="utf-8")
    assert "# Apache Kafka" in kafka_page
    assert "[[building-event-driven-microservices|" in kafka_page

    report = (
        settings.paths.articles_dir.parent
        / "export"
        / "related"
        / "building-event-driven-microservices.md"
    ).read_text(encoding="utf-8")
    assert "## Explicit links" in report

    # Source articles are never modified.
    assert article_snapshot(settings) == before
