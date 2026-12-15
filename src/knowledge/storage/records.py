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
    extraction_method: str
    processing_version: str