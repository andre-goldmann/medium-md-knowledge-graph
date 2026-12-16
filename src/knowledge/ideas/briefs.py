"""Article briefs: the stored reading of one Article.

A brief holds a paraphrase, the problem, the approach, and the Mentioned
projects — enough for a later run to use the Article without re-reading it.
Briefs are kept for every Article the graph holds (Concept filters do not
scope the store) and are regenerated only when that Article's hash changes
or the report language changed, which sends the Article in full again.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from . import artifacts
from .model import BuildingBlock


@dataclass(frozen=True)
class ArticleBrief:
    """The stored reading of one Article, in one report language."""

    path: str
    content_hash: str
    language: str
    title: str = ""
    paraphrase: str = ""
    problem: str = ""
    approach: str = ""
    mentioned_projects: tuple[BuildingBlock, ...] = ()

    def usable_for(self, *, content_hash: str, language: str) -> bool:
        """A brief is reusable only for the same text and the same language."""
        return self.content_hash == content_hash and self.language == language

    def to_payload(self) -> dict:
        """The brief as the model payload carries it."""
        return {
            "paraphrase": self.paraphrase,
            "problem": self.problem,
            "approach": self.approach,
            "mentioned_projects": [block.to_dict() for block in self.mentioned_projects],
        }

    def to_dict(self) -> dict:
        payload = self.to_payload()
        payload.update(
            {
                "path": self.path,
                "content_hash": self.content_hash,
                "language": self.language,
                "title": self.title,
            }
        )
        return payload

    @classmethod
    def from_dict(cls, raw: dict) -> "ArticleBrief":
        projects = tuple(
            block
            for block in (
                BuildingBlock.from_dict(item)
                for item in raw.get("mentioned_projects", []) or []
            )
            if block is not None
        )
        return cls(
            path=str(raw.get("path", "")),
            content_hash=str(raw.get("content_hash", "")),
            language=str(raw.get("language", "en")),
            title=str(raw.get("title", "")),
            paraphrase=str(raw.get("paraphrase", "")),
            problem=str(raw.get("problem", "")),
            approach=str(raw.get("approach", "")),
            mentioned_projects=projects,
        )


def load_briefs(output_dir: Path) -> dict[str, ArticleBrief]:
    """The brief store; a missing or malformed file means no briefs yet."""
    payload = artifacts.read_json(artifacts.briefs_path(output_dir))
    if not isinstance(payload, dict):
        return {}
    briefs = payload.get("briefs")
    if not isinstance(briefs, dict):
        return {}
    result: dict[str, ArticleBrief] = {}
    for path, raw in briefs.items():
        if isinstance(raw, dict) and raw.get("path", path):
            brief = ArticleBrief.from_dict(raw)
            result[brief.path or str(path)] = brief
    return result


def write_briefs(output_dir: Path, briefs: dict[str, ArticleBrief]) -> None:
    artifacts.write_json(
        artifacts.briefs_path(output_dir),
        {"briefs": {path: brief.to_dict() for path, brief in sorted(briefs.items())}},
    )


def prune_briefs(briefs: dict[str, ArticleBrief], current_paths: set[str]) -> dict[str, ArticleBrief]:
    """The store covers the Articles the graph holds, no others."""
    return {path: brief for path, brief in briefs.items() if path in current_paths}


def parse_briefs(
    raw_briefs: Any,
    *,
    full_text_paths: frozenset[str],
    article_hashes: Mapping[str, str],
    titles: Mapping[str, str],
    language: str,
) -> dict[str, ArticleBrief]:
    """Keep the briefs the model wrote for the Articles sent in full.

    A brief for any other Article is ignored — a brief is regenerated only
    when that Article's hash (or the language) changed, which is exactly when
    the Article went out with full text.
    """
    if not isinstance(raw_briefs, list):
        return {}
    result: dict[str, ArticleBrief] = {}
    for raw in raw_briefs:
        if not isinstance(raw, dict):
            continue
        path = raw.get("path")
        if not isinstance(path, str) or path not in full_text_paths:
            continue
        projects = tuple(
            block
            for block in (
                BuildingBlock.from_dict(item)
                for item in raw.get("mentioned_projects", []) or []
            )
            if block is not None
        )
        result[path] = ArticleBrief(
            path=path,
            content_hash=article_hashes.get(path, ""),
            language=language,
            title=titles.get(path, ""),
            paraphrase=str(raw.get("paraphrase", "")),
            problem=str(raw.get("problem", "")),
            approach=str(raw.get("approach", "")),
            mentioned_projects=projects,
        )
    return result
