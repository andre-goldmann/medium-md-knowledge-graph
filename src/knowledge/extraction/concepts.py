"""Noun-phrase candidate discovery with frequency and TF-IDF filters.

Candidates are unknown terms proposed for curation: they pass stop-word,
punctuation, minimum length, and corpus frequency filters, and are ranked with
TF-IDF (scikit-learn) before the top `max_candidate_noun_phrases` are stored as
concepts with category='candidate' and status='candidate'.

spaCy noun chunks are used when the injected pipeline provides a dependency
parse; otherwise a deterministic regex-based phrase extractor is used (the
fast test suite runs on spacy.blank("en") without a statistical model).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Sequence

import numpy as np
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

from .normalization import normalize_label

MIN_CANDIDATE_CHARS = 5
MAX_PHRASE_WORDS = 4
DEFAULT_MIN_FREQUENCY = 2

_NP_WORD_RE = re.compile(r"[A-Za-z][A-Za-z\-']*(?:[ \t]+[A-Za-z][A-Za-z\-']*){0,3}")
_WORD_RE = re.compile(r"[A-Za-z][A-Za-z\-']*")

STOP_WORDS = frozenset(ENGLISH_STOP_WORDS)

CANDIDATE_CATEGORY = "candidate"
CANDIDATE_STATUS = "candidate"
CANDIDATE_METHOD = "noun_phrase_tfidf"


@dataclass(frozen=True)
class Candidate:
    name: str
    frequency: int
    score: float


def _is_stop_word(word: str) -> bool:
    return word.lower() in STOP_WORDS


def _trim_stop_edges(words: list[str]) -> list[str]:
    start = 0
    end = len(words)
    while start < end and _is_stop_word(words[start]):
        start += 1
    while end > start and _is_stop_word(words[end - 1]):
        end -= 1
    return words[start:end]


def _noun_phrases_fallback(text: str) -> list[str]:
    """Deterministic phrase extraction when the pipeline has no parser."""
    phrases = []
    for match in _NP_WORD_RE.finditer(text):
        words = _WORD_RE.findall(match.group(0))
        words = _trim_stop_edges(words)
        if not words or len(words) > MAX_PHRASE_WORDS:
            continue
        phrase = " ".join(words)
        if len(phrase.replace(" ", "")) < MIN_CANDIDATE_CHARS:
            continue
        phrases.append(phrase)
    return phrases


class NounPhraseExtractor:
    """Uses spaCy noun chunks when available, falling back to regex phrases."""

    def __init__(self, nlp) -> None:
        self._nlp = nlp
        self._use_spacy_chunks: bool | None = None

    def _supports_noun_chunks(self, doc) -> bool:
        if self._use_spacy_chunks is None:
            try:
                list(doc.noun_chunks)
                self._use_spacy_chunks = True
            except (ValueError, NotImplementedError):
                self._use_spacy_chunks = False
        return self._use_spacy_chunks

    def extract(self, doc) -> list[str]:
        if self._supports_noun_chunks(doc):
            return [chunk.text for chunk in doc.noun_chunks]
        return _noun_phrases_fallback(doc.text)


def _raw_counts_per_text(texts: Sequence[str], nlp) -> list[dict[str, int]]:
    extractor = NounPhraseExtractor(nlp)
    result = []
    for doc in nlp.pipe(texts, batch_size=64):
        counts: dict[str, int] = {}
        for phrase in extractor.extract(doc):
            normalized = normalize_label(phrase)
            if not normalized:
                continue
            counts[normalized] = counts.get(normalized, 0) + 1
        result.append(counts)
    return result


def propose_candidates(
    texts: Sequence[str],
    nlp,
    alias_index: dict[str, str],
    max_candidates: int,
    min_frequency: int = DEFAULT_MIN_FREQUENCY,
) -> list[Candidate]:
    """Rank unknown noun phrases with corpus frequency and TF-IDF filters."""
    candidates, _ = extract_candidate_mentions(texts, nlp, alias_index, max_candidates, min_frequency)
    return candidates


def extract_candidate_mentions(
    texts: Sequence[str],
    nlp,
    alias_index: dict[str, str],
    max_candidates: int,
    min_frequency: int = DEFAULT_MIN_FREQUENCY,
) -> tuple[list[Candidate], list[dict[str, int]]]:
    """Return the accepted candidates and per-text candidate mention counts.

    A text's counts include every accepted candidate that occurs in it; texts
    keep provenance in chunk_concepts.method.
    """
    raw_counts = _raw_counts_per_text(texts, nlp)

    totals: dict[str, int] = {}
    for counts in raw_counts:
        for name, count in counts.items():
            if name in alias_index:
                continue  # known vocabulary is handled by the EntityRuler
            totals[name] = totals.get(name, 0) + count
    totals = {
        name: count
        for name, count in totals.items()
        if count >= min_frequency and not any(ch.isdigit() for ch in name)
    }
    if not totals:
        return [], [dict() for _ in texts]

    # TF-IDF ranking over the stripped prose of all texts.
    vectorizer = TfidfVectorizer(stop_words=list(STOP_WORDS))
    try:
        matrix = vectorizer.fit_transform(list(texts))
    except ValueError:
        return [], [dict() for _ in texts]
    mean_scores = np.asarray(matrix.mean(axis=0)).ravel()
    term_index = vectorizer.vocabulary_

    def score(name: str) -> float:
        return float(
            sum(mean_scores[term_index[word]] for word in name.split() if word in term_index)
        )

    ranked = sorted(totals, key=lambda name: (-score(name), name))[:max_candidates]
    accepted = set(ranked)
    candidates = [Candidate(name, totals[name], score(name)) for name in ranked]

    per_text: list[dict[str, int]] = []
    for counts in raw_counts:
        per_text.append({name: count for name, count in counts.items() if name in accepted})
    return candidates, per_text
