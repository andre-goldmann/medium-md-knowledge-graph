"""The Idea history: the names and short pitches already proposed.

A later run omits names already in the history (before the cap is applied),
points overlapping-but-extended proposals at the earlier Idea, and reacts to
the developer deleting a name by allowing that name to be proposed again —
all of it driven by this file, which the developer can edit by hand.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import artifacts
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


def names(history: tuple[HistoryEntry, ...]) -> set[str]:
    return {entry.name.lower() for entry in history}


def append_published(
    history: tuple[HistoryEntry, ...], ideas: tuple[Idea, ...]
) -> tuple[HistoryEntry, ...]:
    """Extend the history with this run's published Ideas, keeping earlier
    entries (and their order) untouched."""
    known = names(history)
    entries = list(history)
    for idea in ideas:
        if idea.name.lower() in known:
            continue
        known.add(idea.name.lower())
        entries.append(HistoryEntry.from_idea(idea))
    return tuple(entries)
