"""Collision-safe slug allocation for export filenames."""

from __future__ import annotations

import re
from pathlib import Path

_SLUG_RE = re.compile(r"[^a-z0-9]+")


def slugify(text: str) -> str:
    return _SLUG_RE.sub("-", text.strip().lower()).strip("-") or "untitled"


def article_stem(path: str) -> str:
    return Path(path).stem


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