"""The idea-run state: what the last successful run remembers.

A later run compares itself against this state — Article hashes, report
language, processing version, Concept filter, publication-date cutoff, the
platform description, and the Agent that was asked — and skips the Agent
when nothing differs and force was not set. Anything that changed makes the
run stale and the Agent is asked again. A remembered run with no cutoff
(one from before the window existed) counts as stale too. Both Agents share
the one Idea history.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from pathlib import Path

from ..settings import Settings
from . import artifacts


@dataclass(frozen=True)
class IdeaRunState:
    """The fingerprint of one successful idea run."""

    language: str = "en"
    processing_version: str = ""
    platform_description: str = ""
    concept_filter: tuple[str, ...] = ()
    after: str = ""
    article_hashes: dict[str, str] = field(default_factory=dict)
    agent: str = ""
    completed_at: str = ""


def normalize_filter(words: tuple[str, ...]) -> tuple[str, ...]:
    """The comparable form of a Concept filter: lowercase, trimmed, in order."""
    return tuple(word.strip().lower() for word in words if word.strip())


def load_run_state(output_dir: Path) -> IdeaRunState | None:
    payload = artifacts.read_json(artifacts.run_state_path(output_dir))
    if not isinstance(payload, dict):
        return None
    hashes = payload.get("article_hashes")
    if not isinstance(hashes, dict):
        hashes = {}
    concept_filter = payload.get("concept_filter")
    if not isinstance(concept_filter, list):
        concept_filter = []
    return IdeaRunState(
        language=str(payload.get("language", "en")),
        processing_version=str(payload.get("processing_version", "")),
        platform_description=str(payload.get("platform_description", "")),
        concept_filter=normalize_filter(tuple(str(word) for word in concept_filter)),
        after=str(payload.get("after", "")),
        article_hashes={
            str(path): str(content_hash) for path, content_hash in hashes.items()
        },
        agent=str(payload.get("agent", "")),
        completed_at=str(payload.get("completed_at", "")),
    )


def write_run_state(output_dir: Path, state: IdeaRunState) -> None:
    artifacts.write_json(
        artifacts.run_state_path(output_dir),
        {
            "language": state.language,
            "processing_version": state.processing_version,
            "platform_description": state.platform_description,
            "concept_filter": list(state.concept_filter),
            "after": state.after,
            "article_hashes": state.article_hashes,
            "agent": state.agent,
            "completed_at": state.completed_at,
        },
    )


def _completed_at() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def build_run_state(
    settings: Settings,
    *,
    article_hashes: dict[str, str],
    concept_filter: tuple[str, ...],
    agent: str,
    after: date,
) -> IdeaRunState:
    from .window import format_after_flag

    return IdeaRunState(
        language=settings.ideas.language,
        processing_version=settings.pipeline.processing_version,
        platform_description=settings.ideas.platform_description,
        concept_filter=normalize_filter(concept_filter),
        after=format_after_flag(after),
        article_hashes=dict(article_hashes),
        agent=agent,
        completed_at=_completed_at(),
    )


@dataclass(frozen=True)
class Staleness:
    """Whether the Agent must be asked again, and what changed."""

    stale: bool
    reasons: tuple[str, ...] = ()
    changed_articles: tuple[str, ...] = ()
    removed_articles: tuple[str, ...] = ()


def evaluate_staleness(
    state: IdeaRunState | None,
    *,
    settings: Settings,
    article_hashes: dict[str, str],
    concept_filter: tuple[str, ...],
    agent: str = "",
    after: date,
) -> Staleness:
    """Compare the last successful run against this one.

    ``article_hashes`` are the current graph's Article hashes; a first run
    (no state) is always stale. The Agent is part of the comparison: asking
    a different Agent than last time makes the run stale, and so does a
    previous run that remembers no Agent (one from before Agents existed).
    The publication-date cutoff is part of it too: a different ``--after``
    makes the run stale, and so does a previous run that remembers no
    cutoff (one from before the window existed).
    """
    if state is None:
        return Staleness(
            stale=True,
            reasons=("no previous idea run",),
            changed_articles=tuple(sorted(article_hashes)),
            removed_articles=(),
        )

    reasons: list[str] = []
    if state.language != settings.ideas.language:
        reasons.append(f"report language changed from '{state.language}'")
    if state.processing_version != settings.pipeline.processing_version:
        reasons.append(
            f"processing version changed from '{state.processing_version}' "
            f"to '{settings.pipeline.processing_version}'"
        )
    if state.platform_description != settings.ideas.platform_description:
        reasons.append("platform description changed")
    if state.agent != agent:
        reasons.append("Agent changed")

    current_filter = normalize_filter(concept_filter)
    if state.concept_filter != current_filter:
        reasons.append(
            "Concept filter changed from "
            f"[{', '.join(state.concept_filter) or 'none'}] to "
            f"[{', '.join(current_filter) or 'none'}]"
        )

    from .window import format_after_flag

    current_after = format_after_flag(after)
    if state.after != current_after:
        reasons.append(f"cutoff changed from {state.after or 'none'} to {current_after}")

    previous = state.article_hashes
    added = sorted(set(article_hashes) - set(previous))
    removed = sorted(set(previous) - set(article_hashes))
    changed = sorted(
        path
        for path in set(article_hashes) & set(previous)
        if article_hashes[path] != previous[path]
    )
    for path in added:
        reasons.append(f"article added: {path}")
    for path in removed:
        reasons.append(f"article removed: {path}")
    for path in changed:
        reasons.append(f"article changed: {path}")

    return Staleness(
        stale=bool(reasons),
        reasons=tuple(reasons),
        changed_articles=tuple(sorted(set(added) | set(changed))),
        removed_articles=tuple(removed),
    )
