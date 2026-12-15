"""Concept vocabulary loading and alias normalization (pipeline stage 4)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Sequence

import yaml

_HYPHEN_RE = re.compile(r"[-_]+")
_WHITESPACE_RE = re.compile(r"\s+")

_FENCE_RE = re.compile(r"```.*?```", re.DOTALL)
_IMAGE_RE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_WIKI_RE = re.compile(r"\[\[([^\[\]|#]+)(?:#[^\[\]|]*)?(?:\|([^\[\]]*))?\]\]")
_REF_LINK_RE = re.compile(r"\[([^\]]+)\]\[[^\]]*\]")
_AUTOLINK_RE = re.compile(r"<https?://[^>]+>")
_INLINE_CODE_RE = re.compile(r"`([^`]*)`")
_EMPHASIS_RE = re.compile(r"(\*\*\*|\*\*|\*|___|__|_|~~)(.+?)\1")
_HTML_RE = re.compile(r"</?[a-zA-Z][^>]*>")
_LIST_MARKER_RE = re.compile(r"(?m)^\s*(?:[-*+]|\d+[.)])\s+")
_BLOCKQUOTE_RE = re.compile(r"(?m)^\s*>\s?")


def _wiki_link_text(match: re.Match) -> str:
    """Prose of a wiki-link: its label; unlabeled targets are navigation."""
    return (match.group(2) or "").strip()


def strip_markdown(text: str) -> str:
    """Strip Markdown syntax while preserving readable prose (code is dropped).

    Wiki-links contribute their label only: an unlabeled target slug such as
    ``angular-frontend-patterns`` is a reference, not prose, and would otherwise
    leak slug fragments into concept extraction.
    """
    text = _FENCE_RE.sub(" ", text)
    text = _IMAGE_RE.sub(r"\1", text)
    text = _WIKI_RE.sub(_wiki_link_text, text)
    text = _LINK_RE.sub(r"\1", text)
    text = _REF_LINK_RE.sub(r"\1", text)
    text = _AUTOLINK_RE.sub(" ", text)
    text = _INLINE_CODE_RE.sub(r"\1", text)
    text = _EMPHASIS_RE.sub(r"\2", text)
    text = _HTML_RE.sub(" ", text)
    text = _LIST_MARKER_RE.sub("", text)
    text = _BLOCKQUOTE_RE.sub("", text)
    return _WHITESPACE_RE.sub(" ", text).strip()


@dataclass(frozen=True)
class ConceptSpec:
    name: str
    category: str
    aliases: tuple[str, ...] = field(default_factory=tuple)


def normalize_label(text: str) -> str:
    """Normalize a concept name, alias, or tag for deterministic matching.

    Lowercases, replaces hyphens/underscores with spaces (Medium tags are
    hyphenated), and collapses whitespace.
    """
    lowered = text.strip().lower()
    lowered = _HYPHEN_RE.sub(" ", lowered)
    return _WHITESPACE_RE.sub(" ", lowered).strip()


def load_vocabulary(path: str | Path) -> list[ConceptSpec]:
    """Load the controlled concept vocabulary from config/concepts.yaml."""
    with Path(path).open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    specs: list[ConceptSpec] = []
    for entry in raw.get("concepts", []) or []:
        name = str(entry.get("name") or "").strip()
        if not name:
            continue
        aliases = tuple(str(alias).strip() for alias in entry.get("aliases", []) or [] if str(alias).strip())
        specs.append(ConceptSpec(name=name, category=str(entry.get("category") or "concept"), aliases=aliases))
    return specs


def build_alias_index(vocabulary: Sequence[ConceptSpec]) -> dict[str, str]:
    """Map every normalized name/alias surface form to the canonical name."""
    index: dict[str, str] = {}
    for spec in vocabulary:
        index[normalize_label(spec.name)] = spec.name
        for alias in spec.aliases:
            index[normalize_label(alias)] = spec.name
    return index
