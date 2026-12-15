"""Guardrails: pipeline and storage must use ConceptStatus / ExtractionMethod enums."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARDED_SOURCES = (
    ROOT / "src" / "knowledge" / "graph" / "stages.py",
    ROOT / "src" / "knowledge" / "graph" / "builder.py",
    ROOT / "src" / "knowledge" / "storage" / "concepts_db.py",
    ROOT / "src" / "knowledge" / "extraction" / "entities.py",
)

STATUS_LITERALS = ('"approved"', '"candidate"')
METHOD_LITERALS = ('"frontmatter_tag"',)


def test_pipeline_and_storage_avoid_raw_status_and_method_literals():
    offenders: list[str] = []
    for path in GUARDED_SOURCES:
        text = path.read_text(encoding="utf-8")
        for literal in STATUS_LITERALS:
            if literal in text:
                offenders.append(f"{path.name} contains {literal}")
        for literal in METHOD_LITERALS:
            if literal in text:
                offenders.append(f"{path.name} contains raw {literal} method literal")
    assert offenders == [], (
        "Use ConceptStatus and ExtractionMethod in pipeline writes:\n" + "\n".join(offenders)
    )