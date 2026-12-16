"""Deterministic vocabulary matching over cleaned prose (stage 3).

Instead of relying on spaCy ruler hits alone, every approved vocabulary
concept is compiled into a tolerant surface-form regex:

- whitespace and hyphens inside a form are interchangeable
  ("Multi-Agent System" matches "multi agent system"),
- an optional plural suffix ("s"/"es") and possessive ("'s") is accepted
  ("Subagents" matches "subagent's"),
- matching is longest-first and non-overlapping, so "Claude Opus 5.5"
  wins over the shorter "Opus" alias,
- case-insensitive by default; concepts flagged ``case_sensitive`` only
  match their exact spelling (guard against ambiguous everyday words
  such as "cursor", "continue", "cargo" or "metal").

A match is never taken inside a word, a hyphenated compound, a URL path
or a file path, which keeps "AI" out of "AISLE" and "Kafka" out of
"kafka-ops-01.md".
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .normalization import ConceptSpec

_WORD_START = r"(?<![\w\-/.])"
_WORD_END = r"(?![\w])"


def form_regex(form: str) -> str:
    """Compile one surface form into a tolerant regex body.

    Ported from the corrected-vault generator (``core.form_regex``):
    hyphen/space equivalence plus optional plural and possessive
    suffixes, anchored by word-boundary lookarounds.
    """
    parts = [part for part in re.split(r"[\s\-]+", form) if part]
    body = r"[\s\-]?".join(re.escape(part) for part in parts)
    if re.search(r"[A-Za-z]$", form):
        suffix = r"(?:s|es)?(?:['’]s)?"
    else:
        suffix = r"(?:['’]s)?"
    return _WORD_START + body + suffix + _WORD_END


@dataclass(frozen=True)
class ConceptMatcher:
    """One compiled matcher: canonical concept name plus its regex."""

    concept: str
    pattern: re.Pattern[str]


@dataclass(frozen=True)
class ConceptMention:
    """A single vocabulary hit inside a piece of text."""

    start: int
    end: int
    concept: str
    surface: str


def build_matchers(vocabulary: list[ConceptSpec]) -> list[ConceptMatcher]:
    """Compile the vocabulary into longest-first matchers.

    Each concept contributes its canonical name (without a trailing
    disambiguator such as "Ownership (Rust)") and every alias.
    """
    matchers: list[ConceptMatcher] = []
    for spec in vocabulary:
        surfaces = [spec.name.split(" (")[0], *spec.aliases]
        seen: set[str] = set()
        flags = re.IGNORECASE if not spec.case_sensitive else 0
        for form in surfaces:
            form = form.strip()
            if not form or form.lower() in seen:
                continue
            seen.add(form.lower())
            pattern = re.compile(form_regex(form), flags)
            matchers.append(ConceptMatcher(concept=spec.name, pattern=pattern))
    matchers.sort(key=lambda matcher: (-len(matcher.pattern.pattern), matcher.concept))
    return matchers


def find_mentions(text: str, matchers: list[ConceptMatcher]) -> list[ConceptMention]:
    """Find non-overlapping vocabulary mentions, longest match first.

    Concept priority is the matcher order (longest regex first), so a
    hit reserves its span and shorter overlapping forms are skipped.
    """
    occupied: list[tuple[int, int]] = []
    mentions: list[ConceptMention] = []
    for matcher in matchers:
        for match in matcher.pattern.finditer(text):
            span = (match.start(), match.end())
            if any(start < span[1] and span[0] < end for start, end in occupied):
                continue
            occupied.append(span)
            mentions.append(
                ConceptMention(
                    start=span[0],
                    end=span[1],
                    concept=matcher.concept,
                    surface=match.group(0),
                )
            )
    mentions.sort(key=lambda mention: (mention.start, mention.end))
    return mentions
