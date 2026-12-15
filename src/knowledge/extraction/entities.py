"""spaCy pipeline construction and controlled-vocabulary entity extraction.

The pipeline is injectable: production uses en_core_web_sm with an EntityRuler
(before="ner", overwrite_ents=True) built from the controlled vocabulary; the
fast test suite passes spacy.blank("en") as the base pipeline and never
downloads a model.
"""

from __future__ import annotations

from typing import Protocol, Sequence

import spacy

from .normalization import ConceptSpec, normalize_label

CONCEPT_LABEL = "CONCEPT"
ENTITY_RULER_METHOD = "spacy_entity_ruler"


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


def extract_concept_mentions(
    texts: Sequence[str],
    nlp: NlpLike,
    alias_index: dict[str, str],
    batch_size: int = 64,
) -> list[dict[str, int]]:
    """Per text: canonical concept name -> occurrence frequency.

    Entities come from the EntityRuler vocabulary match and are normalized
    through the alias index.
    """
    mentions: list[dict[str, int]] = []
    for doc in nlp.pipe(texts, batch_size=batch_size):
        counts: dict[str, int] = {}
        for ent in doc.ents:
            if ent.label_ != CONCEPT_LABEL:
                continue
            canonical = alias_index.get(normalize_label(ent.text))
            if canonical is None:
                continue
            counts[canonical] = counts.get(canonical, 0) + 1
        mentions.append(counts)
    return mentions
