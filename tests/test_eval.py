"""Evaluation harness metrics."""

import json

from knowledge.eval.harness import EvalMetrics, _evidence_quality, metrics_to_json


def test_evidence_quality_counts_semantic_similarity():
    evidence = [
        {
            "type": "SEMANTIC_SIMILARITY",
            "source_section": "A > Intro",
            "target_section": "B > Intro",
            "score": 0.91,
        },
    ]
    assert _evidence_quality(evidence) > 0.0
    assert _evidence_quality(evidence) == 1.0


def test_metrics_json_keys_match_spec_section_11():
    payload = json.loads(
        metrics_to_json(EvalMetrics(precision=0.5, recall=0.5, evidence_quality=0.8, pairs_evaluated=3))
    )
    assert set(payload.keys()) == {"precision", "recall", "evidence_quality"}