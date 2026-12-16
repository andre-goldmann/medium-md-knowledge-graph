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
    VOCAB_MATCH = "vocabulary_match_longest_first"


class EvidenceType(StrEnum):
    EXPLICIT_LINK = "EXPLICIT_LINK"
    SHARED_CONCEPT = "SHARED_CONCEPT"
    SEMANTIC_SIMILARITY = "SEMANTIC_SIMILARITY"
    GENERIC_CONCEPTS_IGNORED = "GENERIC_CONCEPTS_IGNORED"
    RULE = "RULE"


class PipelineStage(StrEnum):
    INGEST_ARTICLE = "1"
    CHUNK_ARTICLE = "2"
    EXTRACT_CONCEPTS = "3"
    STORE_LINKS = "4"
    EMBED = "5"
    RELATIONSHIPS = "6"
    EXPORT = "7"


PER_ARTICLE_INGEST_STAGES: tuple[PipelineStage, ...] = (
    PipelineStage.INGEST_ARTICLE,
    PipelineStage.CHUNK_ARTICLE,
    PipelineStage.EXTRACT_CONCEPTS,
    PipelineStage.STORE_LINKS,
)
EMBEDDING_STAGES: tuple[PipelineStage, ...] = (PipelineStage.EMBED,)
RELATIONSHIP_STAGES: tuple[PipelineStage, ...] = (PipelineStage.RELATIONSHIPS,)
EXPORT_STAGES: tuple[PipelineStage, ...] = (PipelineStage.EXPORT,)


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