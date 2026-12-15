"""Precision, recall, and evidence-quality metrics on labeled article pairs."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import yaml

from ..storage import database

POSITIVE_LABELS = frozenset({"strongly_related", "partially_related"})
NEGATIVE_LABELS = frozenset({"unrelated"})


@dataclass(frozen=True)
class LabeledPair:
    source_path: str
    target_path: str
    label: str


@dataclass(frozen=True)
class EvalMetrics:
    precision: float
    recall: float
    f1: float
    evidence_quality: float
    pairs_evaluated: int


def load_labeled_pairs(path: Path) -> list[LabeledPair]:
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    items = raw.get("pairs") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        raise ValueError("labeled pairs file must contain a 'pairs' list")
    pairs: list[LabeledPair] = []
    for item in items:
        pairs.append(
            LabeledPair(
                source_path=str(item["source_path"]),
                target_path=str(item["target_path"]),
                label=str(item["label"]),
            )
        )
    return pairs


def _path_to_id(conn, path: str) -> int | None:
    row = database.get_article_by_path(conn, path)
    return row.id if row else None


def _predicted_related(conn, source_id: int, target_id: int) -> tuple[bool, float, list[dict[str, Any]]]:
    rows = database.relationships_between(conn, source_id, target_id)
    related = [row for row in rows if row["relationship_type"] == "RELATED_TO"]
    if not related:
        return False, 0.0, []
    best = max(related, key=lambda row: float(row["score"] or 0.0))
    return True, float(best["score"] or 0.0), best["evidence"]


def _evidence_quality(evidence: list[dict[str, Any]]) -> float:
    if not evidence:
        return 0.0
    scored = 0
    for item in evidence:
        if item.get("type") in {"CHUNK_PAIR", "SHARED_CONCEPT", "EXPLICIT_LINK"}:
            scored += 1
        if item.get("score") is not None:
            scored += 1
    return min(1.0, scored / max(len(evidence), 1))


def evaluate_pairs(conn, pairs: Iterable[LabeledPair]) -> EvalMetrics:
    tp = fp = fn = 0
    quality_total = 0.0
    evaluated = 0
    for pair in pairs:
        source_id = _path_to_id(conn, pair.source_path)
        target_id = _path_to_id(conn, pair.target_path)
        if source_id is None or target_id is None:
            continue
        predicted, _, evidence = _predicted_related(conn, source_id, target_id)
        gold_positive = pair.label in POSITIVE_LABELS
        evaluated += 1
        if predicted and gold_positive:
            tp += 1
            quality_total += _evidence_quality(evidence)
        elif predicted and not gold_positive:
            fp += 1
        elif not predicted and gold_positive:
            fn += 1
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    evidence_quality = quality_total / tp if tp else 0.0
    return EvalMetrics(
        precision=precision,
        recall=recall,
        f1=f1,
        evidence_quality=evidence_quality,
        pairs_evaluated=evaluated,
    )


def metrics_to_json(metrics: EvalMetrics) -> str:
    return json.dumps(
        {
            "precision": metrics.precision,
            "recall": metrics.recall,
            "f1": metrics.f1,
            "evidence_quality": metrics.evidence_quality,
            "pairs_evaluated": metrics.pairs_evaluated,
        },
        indent=2,
    )