from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ConceptStatus(StrEnum):
    APPROVED = "approved"
    CANDIDATE = "candidate"


class ExtractionMethod(StrEnum):
    ENTITY_RULER = "spacy_entity_ruler"
    SPACY_NER = "spacy_ner"
    NOUN_PHRASE = "noun_phrase_tfidf"
    FRONTMATTER_TAG = "frontmatter_tag"
    MARKDOWN_AST = "markdown_ast"


class PipelineStage(StrEnum):
    STAGE_1 = "1"
    STAGE_2 = "2"
    STAGE_3 = "3"
    STAGE_4 = "4"
    STAGE_5 = "5"
    STAGE_6 = "6"
    STAGE_7 = "7"


PER_ARTICLE_INGEST_STAGES: tuple[PipelineStage, ...] = (
    PipelineStage.STAGE_1,
    PipelineStage.STAGE_2,
    PipelineStage.STAGE_3,
    PipelineStage.STAGE_4,
)
EMBEDDING_STAGES: tuple[PipelineStage, ...] = (PipelineStage.STAGE_5,)
RELATIONSHIP_STAGES: tuple[PipelineStage, ...] = (PipelineStage.STAGE_6,)
EXPORT_STAGES: tuple[PipelineStage, ...] = (PipelineStage.STAGE_7,)


@dataclass(frozen=True)
class ChunkRecord:
    position: int
    heading_path: str
    text: str
    token_count: int


@dataclass(frozen=True)
class LinkRecord:
    link_type: str
    target: str
    label: str
    source_heading_path: str
    target_article_id: int | None
    target_article_path: str | None
    extraction_method: ExtractionMethod
    processing_version: str