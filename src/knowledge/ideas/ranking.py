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


def select_published(
    ideas: tuple[Idea, ...], *, max_ideas: int
) -> tuple[tuple[Idea, ...], tuple[tuple[str, str], ...], int]:
    """Walk the rank order and keep an Idea while the published set is under
    the global cap, the Idea is not a third Single-article Idea for its
    Article, and the Idea is not a second Combination for that exact set of
    Articles.

    A skipped Idea frees its slot for the next Idea. Once the global cap is
    full, every further Idea counts only toward the cap and is not also
    recorded as a named skip. Combinations do not count toward the two
    Single-article Ideas an Article may have.
    """
    ordered = sort_ideas(ideas)
    kept: list[Idea] = []
    skipped: list[tuple[str, str]] = []
    over_cap = 0
    singles: dict[str, int] = {}
    combination_sets: set[frozenset[str]] = set()
    limit = max(0, max_ideas)
    for idea in ordered:
        if len(kept) >= limit:
            over_cap += 1
            continue
        if idea.is_combination:
            article_set = frozenset(idea.articles)
            if article_set in combination_sets:
                named = " + ".join(f"'{path}'" for path in sorted(article_set))
                skipped.append(
                    (idea.name, f"the set of Articles {named} already has a Combination")
                )
                continue
            combination_sets.add(article_set)
            kept.append(idea)
            continue
        article = idea.articles[0] if idea.articles else ""
        if singles.get(article, 0) >= 2:
            skipped.append(
                (
                    idea.name,
                    f"the Article '{article}' already has two Single-article Ideas",
                )
            )
            continue
        singles[article] = singles.get(article, 0) + 1
        kept.append(idea)
    return tuple(kept), tuple(skipped), over_cap
