"""Ranking the published Ideas.

After the Idea history is applied, the report keeps at most the configured
number of Ideas (15 by default), highest rating first. A Combination
outranks a single-Article Idea only when their ratings are equal; equal
ratings of the same kind are ordered by Idea name. Platform fit is a mark
plus one sentence naming which part of the configured platform the Idea
would help — it never touches the rating, and Ideas without the mark stay
on the list.
"""

from __future__ import annotations

from .model import Idea


def sort_ideas(ideas: tuple[Idea, ...]) -> tuple[Idea, ...]:
    """Rating from highest to lowest; within one rating, Combinations before
    single-Article Ideas; within one rating and kind, by Idea name."""

    def sort_key(idea: Idea):
        return (-idea.rating, 0 if idea.is_combination else 1, idea.name)

    return tuple(sorted(ideas, key=sort_key))


def rank_and_cap(ideas: tuple[Idea, ...], *, max_ideas: int) -> tuple[tuple[Idea, ...], int]:
    """Order the Ideas and keep at most ``max_ideas``; returns the kept Ideas
    and how many were cut by the cap (they were never published)."""
    ordered = sort_ideas(ideas)
    kept = tuple(ordered[: max(0, max_ideas)])
    return kept, len(ordered) - len(kept)
