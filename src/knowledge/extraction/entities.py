"""spaCy pipeline construction and controlled-vocabulary entity extraction.

The pipeline is injectable: production uses en_core_web_sm with an EntityRuler
(before="ner", overwrite_ents=True) built from the controlled vocabulary; the
fast test suite passes spacy.blank("en") as the base pipeline and never
downloads a model.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence

import spacy

from ..storage.records import ExtractionMethod
from .normalization import ConceptSpec, normalize_label

CONCEPT_LABEL = "CONCEPT"
ENTITY_RULER_METHOD = ExtractionMethod.ENTITY_RULER
SPACY_NER_METHOD = ExtractionMethod.SPACY_NER

# spaCy labels we keep as named-entity mentions (others are discarded explicitly).
NER_ACCEPTED_LABELS = frozenset(
    {
        "PERSON",
        "ORG",
        "GPE",
        "PRODUCT",
        "EVENT",
        "FAC",
        "NORP",
        "WORK_OF_ART",
        "LAW",
        "LANGUAGE",
    }
)
NER_REJECTED_LABELS = frozenset(
    {
        "DATE",
        "TIME",
        "PERCENT",
        "MONEY",
        "CARDINAL",
        "ORDINAL",
        "QUANTITY",
    }
)
MIN_NER_SURFACE_CHARS = 2


def _surface_pattern(surface: str) -> list[dict]:
    """Token pattern for one surface form: LOWER matches, ORTH "-" for hyphens.

    Matcher values are compared against ``token.lower_`` verbatim, so every
    LOWER value must already be lowercase.
    """
    tokens: list[dict] = []
    for word in surface.split():
        for index, part in enumerate(word.split("-")):
            if index:
                tokens.append({"ORTH": "-"})
            if part:
                tokens.append({"LOWER": part.lower()})
    return tokens


def build_ruler_patterns(vocabulary: Sequence[ConceptSpec]) -> list[dict]:
    """EntityRuler patterns for every concept name and alias (LOWER token match).

    spaCy's tokenizer splits hyphenated words ("Domain-Driven" becomes
    ["Domain", "-", "Driven"]), so hyphenated surfaces are emitted as explicit
    token sequences with ORTH "-" separators.
    """
    patterns: list[dict] = []
    seen: set[tuple[tuple[str, str], ...]] = set()
    for spec in vocabulary:
        surfaces = [spec.name, *spec.aliases]
        for surface in surfaces:
            token_patterns = _surface_pattern(surface)
            signature = tuple(
                (attribute, value)
                for entry in token_patterns
                for attribute, value in entry.items()
            )
            if not signature or signature in seen:
                continue
            seen.add(signature)
            patterns.append(
                {
                    "label": CONCEPT_LABEL,
                    "pattern": token_patterns,
                }
            )
    return patterns


def build_nlp(extraction_settings, vocabulary: Sequence[ConceptSpec], base_nlp=None):
    """Build the extraction pipeline, preferring an injected base pipeline."""
    if base_nlp is None:
        try:
            base_nlp = spacy.load(extraction_settings.spacy_model)
        except OSError as exc:
            raise RuntimeError(
                f"spaCy model '{extraction_settings.spacy_model}' is not installed. "
                "Provision it once per the README (pinned model wheel URL) before running the pipeline."
            ) from exc
    ruler_config = {"overwrite_ents": True}
    if "ner" in base_nlp.pipe_names:
        base_nlp.add_pipe("entity_ruler", before="ner", config=ruler_config)
    else:
        base_nlp.add_pipe("entity_ruler", config=ruler_config)
    ruler = base_nlp.get_pipe("entity_ruler")
    ruler.add_patterns(build_ruler_patterns(vocabulary))
    return base_nlp


class NlpLike(Protocol):
    def pipe(self, texts, **kwargs): ...


@dataclass(frozen=True)
class ChunkEntityMentions:
    """Vocabulary hits from EntityRuler and general-NER surfaces stored separately."""

    ruler: dict[str, int]
    ner: dict[str, int]


def _ner_surface_allowed(label: str, surface: str) -> bool:
    if label in NER_REJECTED_LABELS or label not in NER_ACCEPTED_LABELS:
        return False
    text = surface.strip()
    return len(text) >= MIN_NER_SURFACE_CHARS


def extract_concept_mentions(
    texts: Sequence[str],
    nlp: NlpLike,
    alias_index: dict[str, str],
    batch_size: int = 64,
) -> list[ChunkEntityMentions]:
    """Per text: vocabulary mentions (EntityRuler) and general NER entity surfaces."""
    mentions: list[ChunkEntityMentions] = []
    for doc in nlp.pipe(texts, batch_size=batch_size):
        ruler_counts: dict[str, int] = {}
        ner_counts: dict[str, int] = {}
        for ent in doc.ents:
            if ent.label_ == CONCEPT_LABEL:
                canonical = alias_index.get(normalize_label(ent.text))
                if canonical is None:
                    continue
                ruler_counts[canonical] = ruler_counts.get(canonical, 0) + 1
                continue
            if not _ner_surface_allowed(ent.label_, ent.text):
                continue
            canonical = alias_index.get(normalize_label(ent.text))
            if canonical is not None:
                ruler_counts[canonical] = ruler_counts.get(canonical, 0) + 1
                continue
            name = ent.text.strip()
            ner_counts[name] = ner_counts.get(name, 0) + 1
        mentions.append(ChunkEntityMentions(ruler=ruler_counts, ner=ner_counts))
    return mentions
