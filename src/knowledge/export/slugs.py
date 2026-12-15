"""Collision-safe slug allocation for export filenames."""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(text: str) -> str:
    return _SLUG_RE.sub("-", text.strip().lower()).strip("-") or "untitled"


def article_stem(path: str) -> str:
    return Path(path).stem


def colliding_article_stems(paths: Iterable[str]) -> set[str]:
    """Lowercased article stems that appear more than once in ``paths``."""
    counts: dict[str, int] = {}
    for path in paths:
        key = article_stem(path).lower()
        counts[key] = counts.get(key, 0) + 1
    return {stem for stem, count in counts.items() if count > 1}


def allocate_unique_slug(
    base: str,
    used: set[str],
    *,
    case_insensitive: bool = False,
) -> str:
    """Return a slug unique within ``used``, mutating ``used`` to reserve it."""
    name = base
    suffix = 2

    def key(value: str) -> str:
        return value.lower() if case_insensitive else value

    while key(name) in used:
        name = f"{base}-{suffix}"
        suffix += 1
    used.add(key(name))
    return name