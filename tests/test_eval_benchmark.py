"""Evaluation harness runs on the committed labeled-pair benchmark."""

from __future__ import annotations

from pathlib import Path

from knowledge.eval.harness import evaluate_pairs, load_labeled_pairs
from knowledge.storage import database

LABELED_PAIRS = Path(__file__).resolve().parent / "fixtures" / "labeled_pairs.yaml"


def test_knowledge_eval_metrics_on_benchmark(benchmark_populated):
    pairs = load_labeled_pairs(LABELED_PAIRS)
    conn = database.connect(benchmark_populated.paths.database_path)
    try:
        metrics = evaluate_pairs(conn, pairs)
    finally:
        conn.close()
    assert metrics.pairs_evaluated == len(pairs)
    assert metrics.precision is not None
    assert metrics.recall is not None
    assert 0.0 <= metrics.evidence_quality <= 1.0