"""Evaluation harness metrics."""

from knowledge.eval.harness import _evidence_quality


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