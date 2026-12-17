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
from . import prompts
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


@dataclass(frozen=True)
class ArticlePayload:
    """What the ideas run needs to ask the Agent and validate Mentioned projects."""

    entries: list[dict]
    texts: dict[str, str]
    full_text_paths: frozenset[str]


def prepare_article_payload(
    output_dir: Path,
    articles_dir: Path,
    *,
    article_hashes: Mapping[str, str],
    titles: Mapping[str, str],
    changed_paths: frozenset[str],
    language: str,
    eligible_paths: frozenset[str] | None,
) -> ArticlePayload:
    """Read in-window Articles, choose full text or stored brief for each."""
    stored = load_briefs(output_dir)
    full_text_paths = _full_text_paths(
        changed_paths=changed_paths,
        article_hashes=article_hashes,
        stored_briefs=stored,
        language=language,
    )
    texts = {
        path: (articles_dir / path).read_text(encoding="utf-8")
        for path in sorted(article_hashes)
    }
    entries: list[dict] = []
    for path in sorted(article_hashes):
        eligible = eligible_paths is None or path in eligible_paths
        title = titles[path]
        if path in full_text_paths:
            entries.append(
                prompts.article_full_entry(
                    path, title, eligible=eligible, text=texts[path]
                )
            )
        else:
            entries.append(
                prompts.article_brief_entry(
                    path,
                    title,
                    eligible=eligible,
                    brief=stored[path].to_payload(),
                )
            )
    return ArticlePayload(entries=entries, texts=texts, full_text_paths=full_text_paths)


def commit_briefs(
    output_dir: Path,
    raw_briefs: Any,
    *,
    full_text_paths: frozenset[str],
    article_hashes: Mapping[str, str],
    titles: Mapping[str, str],
    language: str,
    graph_article_paths: set[str],
) -> None:
    """Merge new briefs, prune to the graph, and write — only after validation."""
    stored = load_briefs(output_dir)
    new_briefs = parse_briefs(
        raw_briefs,
        full_text_paths=full_text_paths,
        article_hashes=article_hashes,
        titles=titles,
        language=language,
    )
    merged = prune_briefs({**stored, **new_briefs}, graph_article_paths)
    write_briefs(output_dir, merged)


def _full_text_paths(
    *,
    changed_paths: frozenset[str],
    article_hashes: Mapping[str, str],
    stored_briefs: dict[str, ArticleBrief],
    language: str,
) -> frozenset[str]:
    full = set(changed_paths)
    for path, content_hash in article_hashes.items():
        brief = stored_briefs.get(path)
        if brief is None or not brief.usable_for(content_hash=content_hash, language=language):
            full.add(path)
    return frozenset(full)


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
