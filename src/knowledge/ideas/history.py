"""The Idea history: the names and short pitches already proposed.

A later run omits names already in the history (before the cap is applied),
points overlapping-but-extended proposals at the earlier Idea, and reacts to
the developer deleting a name by allowing that name to be proposed again —
all of it driven by this file, which the developer can edit by hand.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import replace
from pathlib import Path

from . import artifacts
from . import ranking as ranking_module
from .model import BuildingBlock, Idea


@dataclass(frozen=True)
class HistoryEntry:
    """One previously proposed Idea, as the history remembers it."""

    name: str
    pitch: str = ""
    articles: tuple[str, ...] = ()
    building_blocks: tuple[BuildingBlock, ...] = ()

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "pitch": self.pitch,
            "articles": list(self.articles),
            "building_blocks": [block.to_dict() for block in self.building_blocks],
        }

    @classmethod
    def from_idea(cls, idea: Idea) -> "HistoryEntry":
        return cls(
            name=idea.name,
            pitch=idea.pitch,
            articles=idea.articles,
            building_blocks=idea.building_blocks,
        )


@dataclass(frozen=True)
class PublishOutcome:
    """Ideas kept for this run plus history-related drops and cap overflow."""

    published: tuple[Idea, ...]
    dropped: tuple[tuple[str, str], ...]
    over_cap: int


def load_history(output_dir: Path) -> tuple[HistoryEntry, ...]:
    """The history as stored; a missing or malformed file is an empty
    history (deleting the file reopens every name)."""
    payload = artifacts.read_json(artifacts.history_path(output_dir))
    if not isinstance(payload, dict):
        return ()
    entries: list[HistoryEntry] = []
    for raw in payload.get("ideas", []) or []:
        if not isinstance(raw, dict) or not isinstance(raw.get("name"), str):
            continue
        articles = tuple(
            item for item in raw.get("articles", []) or [] if isinstance(item, str)
        )
        blocks = tuple(
            block
            for block in (
                BuildingBlock.from_dict(item) for item in raw.get("building_blocks", []) or []
            )
            if block is not None
        )
        entries.append(
            HistoryEntry(
                name=raw["name"],
                pitch=str(raw.get("pitch", "")),
                articles=articles,
                building_blocks=blocks,
            )
        )
    return tuple(entries)


def write_history(output_dir: Path, history: tuple[HistoryEntry, ...]) -> None:
    artifacts.write_json(
        artifacts.history_path(output_dir),
        {"ideas": [entry.to_dict() for entry in history]},
    )


def history_names(history: tuple[HistoryEntry, ...]) -> list[str]:
    return [entry.name for entry in history]


def publish(
    output_dir: Path,
    history: tuple[HistoryEntry, ...],
    ideas: tuple[Idea, ...],
    *,
    max_ideas: int,
) -> PublishOutcome:
    """Omit and rename against the history, cap, append, and write the file."""
    after_history, history_dropped = _apply_omit_and_rename(ideas, history)
    published, skipped, over_cap = ranking_module.select_published(
        after_history, max_ideas=max_ideas
    )
    write_history(output_dir, _append_published(history, published))
    return PublishOutcome(
        published=published,
        dropped=history_dropped + skipped,
        over_cap=over_cap,
    )


def _append_published(
    history: tuple[HistoryEntry, ...], ideas: tuple[Idea, ...]
) -> tuple[HistoryEntry, ...]:
    known = {entry.name.lower() for entry in history}
    entries = list(history)
    for idea in ideas:
        if idea.name.lower() in known:
            continue
        known.add(idea.name.lower())
        entries.append(HistoryEntry.from_idea(idea))
    return tuple(entries)


def _apply_omit_and_rename(
    ideas: tuple[Idea, ...],
    prior_history: tuple[HistoryEntry, ...],
) -> tuple[tuple[Idea, ...], tuple[tuple[str, str], ...]]:
    history_by_name = {entry.name.lower(): entry for entry in prior_history}
    taken_names = set(history_by_name)
    published: list[Idea] = []
    dropped: list[tuple[str, str]] = []
    for idea in ideas:
        entry = history_by_name.get(idea.name.lower())
        if entry is None:
            published.append(idea)
            taken_names.add(idea.name.lower())
            continue
        if _extends(entry, idea):
            new_name = _fresh_name(idea.name, taken_names)
            taken_names.add(new_name.lower())
            published.append(replace(idea, name=new_name, builds_on=entry.name))
            continue
        dropped.append(
            (idea.name, "name already in the Idea history (proposed on an earlier run)")
        )
    return tuple(published), tuple(dropped)


def _extends(entry: HistoryEntry, idea: Idea) -> bool:
    if set(idea.articles) - set(entry.articles):
        return True
    entry_urls = {block.url for block in entry.building_blocks if block.url}
    entry_names = {block.name for block in entry.building_blocks}
    for block in idea.building_blocks:
        if block.url and block.url not in entry_urls:
            return True
        if not block.url and block.name not in entry_names:
            return True
    return False


def _fresh_name(name: str, taken: set[str]) -> str:
    candidate = name
    counter = 2
    while candidate.lower() in taken:
        candidate = f"{name} ({counter})"
        counter += 1
    return candidate