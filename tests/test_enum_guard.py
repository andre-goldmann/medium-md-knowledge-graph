"""Guardrails: pipeline code must use ConceptStatus / ExtractionMethod enums."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PIPELINE_SOURCES = (
    ROOT / "src" / "knowledge" / "graph" / "stages.py",
)


def test_pipeline_avoids_raw_concept_status_literals():
    offenders: list[str] = []
    for path in PIPELINE_SOURCES:
        text = path.read_text(encoding="utf-8")
        for literal in ('"approved"', '"candidate"'):
            if literal in text:
                offenders.append(f"{path.name} contains {literal}")
        if '"frontmatter_tag"' in text:
            offenders.append(f"{path.name} contains raw frontmatter_tag method literal")
    assert offenders == [], (
        "Use ConceptStatus and ExtractionMethod in pipeline writes:\n" + "\n".join(offenders)
    )