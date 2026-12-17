"""Deterministic vocabulary matching over cleaned prose (stage 3).

Instead of relying on spaCy ruler hits alone, every approved vocabulary
concept is compiled into a tolerant surface-form regex:

- whitespace and hyphens inside a form are interchangeable
  ("Multi-Agent System" matches "multi agent system"),
- an optional plural suffix ("s"/"es") and possessive ("'s") is accepted
  ("Subagents" matches "subagent's"),
- a multi-word form whose last word ends in "s" also matches that word
  with one "s" removed ("AI Agents" matches "AI Agent"); a one-word
  form such as "Kubernetes" stays exact,
- matching is longest-first and non-overlapping, so "Claude Opus 5.5"
  wins over the shorter "Opus" alias,
- case-insensitive by default; concepts flagged ``case_sensitive`` only
  match their exact spelling (guard against ambiguous everyday words
  such as "cursor", "continue", "cargo" or "metal").

A match is never taken inside a word, at either end of a hyphenated
compound, in a URL path or in a file path, which keeps "AI" out of
"AISLE" and "Kafka" out of "kafka-ops-01.md" and
"angular-frontend-patterns".
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .normalization import ConceptSpec

_WORD_START = r"(?<![\w\-/.])"
# No match may end inside a hyphenated compound: a following hyphen glued to
# a word continues the compound ("angular-frontend-patterns" never yields
# "Angular", "kafka-ops-01.md" never yields "Kafka"). A hyphen followed by
# whitespace stays a dash ("Kafka - the good parts" still matches) (#69).
_WORD_END = r"(?![\w]|-(?=\w))"


def form_regex(form: str) -> str:
    """Compile one surface form into a tolerant regex body.

    Hyphen and space are interchangeable. A multi-word form whose last
    word ends in ``s`` is matched from that word with one ``s`` removed,
    so ``AI Agents`` also matches ``AI Agent`` (ADR 0002). The optional
    plural suffix and possessive still apply to that stem, which keeps
    ``AI agents``, ``AI-Agents``, and ``AI Agent's``. A one-word form is
    left whole, so ``Kubernetes`` does not match a shortened stem.
    Word-boundary lookarounds are unchanged.
    """
    parts = [part for part in re.split(r"[\s\-]+", form) if part]
    trailing = ""
    if len(parts) > 1 and len(parts[-1]) > 1 and parts[-1][-1] in "sS":
        trailing = parts[-1][-1]
        parts[-1] = parts[-1][:-1]
    body = r"[\s\-]?".join(re.escape(part) for part in parts)
    if re.search(r"[A-Za-z]$", form):
        plural = rf"(?:{re.escape(trailing)}|es)?" if trailing else r"(?:s|es)?"
        suffix = plural + r"(?:['’]s)?"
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
