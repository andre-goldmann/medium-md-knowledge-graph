"""The Idea data model and the validation of the model's output.

Everything the model returns is data and is checked before anything is
published: Ideas citing Articles the model was not given are dropped,
repository URLs the grounding Articles do not contain are rejected, ratings
must lie between 1 and 5, and names must not repeat inside a run. Nothing
here trusts the model's prose.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field, replace
from typing import Any, Mapping

_REQUIRED_FIELDS = (
    "name",
    "pitch",
    "problem",
    "solution",
    "building_blocks",
    "target_group",
    "monetization",
    "mvp_scope",
    "effort",
    "rating",
    "rating_rationale",
    "articles",
)


@dataclass(frozen=True)
class BuildingBlock:
    """A Mentioned project an Article names: a building block, never an Idea."""

    name: str
    url: str = ""

    def to_dict(self) -> dict:
        return {"name": self.name, "url": self.url}

    @classmethod
    def from_dict(cls, raw: Any) -> "BuildingBlock | None":
        if not isinstance(raw, dict):
            return None
        name = raw.get("name")
        if not isinstance(name, str) or not name.strip():
            return None
        url = raw.get("url", "")
        if url is None:
            url = ""
        if not isinstance(url, str):
            return None
        return cls(name=name.strip(), url=url.strip())


@dataclass(frozen=True)
class PairEvidence:
    """Why two Articles of a Combination were allowed together (#51)."""

    article_a: str
    article_b: str
    kind: str  # shared_concept | explicit_link | semantic_similarity
    concept: str | None = None
    link_target: str | None = None
    source_section: str | None = None
    target_section: str | None = None
    score: float | None = None

    def to_dict(self) -> dict:
        return {
            "article_a": self.article_a,
            "article_b": self.article_b,
            "kind": self.kind,
            "concept": self.concept,
            "link_target": self.link_target,
            "source_section": self.source_section,
            "target_section": self.target_section,
            "score": self.score,
        }


@dataclass(frozen=True)
class Idea:
    """A proposed product with its grounding Articles and evidence."""

    name: str
    pitch: str
    problem: str
    solution: str
    building_blocks: tuple[BuildingBlock, ...] = ()
    target_group: str = ""
    monetization: str = ""
    mvp_scope: str = ""
    effort: str = ""
    rating: int = 0
    rating_rationale: str = ""
    articles: tuple[str, ...] = ()
    platform_fit: str = ""
    pair_evidence: tuple[PairEvidence, ...] = ()
    builds_on: str = ""

    @property
    def is_combination(self) -> bool:
        return len(self.articles) >= 2

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "pitch": self.pitch,
            "problem": self.problem,
            "solution": self.solution,
            "building_blocks": [block.to_dict() for block in self.building_blocks],
            "target_group": self.target_group,
            "monetization": self.monetization,
            "mvp_scope": self.mvp_scope,
            "effort": self.effort,
            "rating": self.rating,
            "rating_rationale": self.rating_rationale,
            "articles": list(self.articles),
            "platform_fit": self.platform_fit,
            "pair_evidence": [item.to_dict() for item in self.pair_evidence],
            "builds_on": self.builds_on,
        }


@dataclass(frozen=True)
class FilterHit:
    """How one Concept-filter word matched (#53)."""

    word: str
    kind: str  # exact | close_variant | no_match
    concept: str = ""


@dataclass(frozen=True)
class ValidationOutcome:
    """The validated Ideas plus everything the report must explain."""

    ideas: tuple[Idea, ...] = ()
    dropped: tuple[tuple[str, str], ...] = ()  # (idea name, reason)
    rejected_blocks: tuple[tuple[str, str], ...] = ()  # (idea name, reason)


def parse_model_response(text: str) -> dict:
    """Extract the JSON object from the model's response.

    Raises ``ValueError`` when no JSON object with an ``ideas`` list can be
    read; callers turn that into a failure without writing anything.
    """
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", stripped)
        stripped = re.sub(r"\s*```\s*$", "", stripped)
    start = stripped.find("{")
    if start < 0:
        raise ValueError("the model response contains no JSON object")
    try:
        payload, _ = json.JSONDecoder().raw_decode(stripped[start:])
    except json.JSONDecodeError as exc:
        raise ValueError(f"the model response is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict) or "ideas" not in payload:
        raise ValueError("the model response JSON has no 'ideas' key")
    ideas = payload["ideas"]
    if not isinstance(ideas, list):
        raise ValueError("the model response 'ideas' is not a list")
    return payload


def validate_ideas(
    raw_ideas: list[dict],
    *,
    available_articles: Mapping[str, str],
    eligible_articles: frozenset[str] | None,
    article_texts: Mapping[str, str],
    prior_history: tuple[Any, ...] = (),
) -> ValidationOutcome:
    """Validate the model's Ideas against the graph.

    ``available_articles`` maps every Article path the model was given to its
    title; ``eligible_articles`` (``None`` = all) is the subset allowed to
    ground Ideas; ``article_texts`` carries the raw Article text for
    repository-URL checks; ``prior_history`` holds the earlier Idea entries
    whose names must not repeat (an extended overlap is renamed and pointed
    at the earlier Idea).
    """
    ideas: list[Idea] = []
    dropped: list[tuple[str, str]] = []
    rejected_blocks: list[tuple[str, str]] = []
    seen_names: dict[str, str] = {}

    for raw in raw_ideas:
        name = _clean_name(raw)
        if name is None:
            dropped.append(("<unnamed>", "missing a non-empty 'name'"))
            continue
        if name.lower() in seen_names:
            dropped.append(
                (name, f"duplicates the Idea '{seen_names[name.lower()]}' in this run")
            )
            continue
        seen_names[name.lower()] = name

        missing = [key for key in _REQUIRED_FIELDS if key not in raw]
        if missing:
            dropped.append((name, "missing field(s): " + ", ".join(missing)))
            continue

        articles = _clean_articles(raw)
        if not articles:
            dropped.append((name, "cites no grounding article"))
            continue
        unavailable = [path for path in articles if path not in available_articles]
        if unavailable:
            dropped.append(
                (name, "cites an article the model was not given: " + ", ".join(unavailable))
            )
            continue
        if eligible_articles is not None:
            outside = [path for path in articles if path not in eligible_articles]
            if outside:
                dropped.append(
                    (name, "cites an article outside the Concept filter: " + ", ".join(outside))
                )
                continue

        rating = _clean_rating(raw)
        if rating is None:
            dropped.append((name, f"rating {raw.get('rating')!r} is not an integer from 1 to 5"))
            continue

        blocks, block_reasons = _validate_blocks(raw, articles, article_texts)
        rejected_blocks.extend((name, reason) for reason in block_reasons)

        ideas.append(
            Idea(
                name=name,
                pitch=str(raw.get("pitch", "")),
                problem=str(raw.get("problem", "")),
                solution=str(raw.get("solution", "")),
                building_blocks=tuple(blocks),
                target_group=str(raw.get("target_group", "")),
                monetization=str(raw.get("monetization", "")),
                mvp_scope=str(raw.get("mvp_scope", "")),
                effort=str(raw.get("effort", "")),
                rating=rating,
                rating_rationale=str(raw.get("rating_rationale", "")),
                articles=tuple(articles),
                platform_fit=str(raw.get("platform_fit", "") or "").strip(),
            )
        )

    return ValidationOutcome(
        ideas=tuple(ideas),
        dropped=tuple(dropped),
        rejected_blocks=tuple(rejected_blocks),
    )


def apply_history(
    ideas: tuple[Idea, ...],
    prior_history: tuple[Any, ...],
) -> tuple[tuple[Idea, ...], tuple[tuple[str, str], ...]]:
    """Omit names already in the Idea history; rename the overlaps that add
    an Article or a Mentioned project and point them at the earlier Idea.

    Runs before the cap is applied, so a slot is never spent on a proposal
    the developer has already seen.
    """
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


def _extends(entry, idea: Idea) -> bool:
    """An overlap that adds an Article or a Mentioned project."""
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
    """A deterministic new name that collides with nothing taken."""
    candidate = name
    counter = 2
    while candidate.lower() in taken:
        candidate = f"{name} ({counter})"
        counter += 1
    return candidate


def _clean_name(raw: dict) -> str | None:
    name = raw.get("name")
    if not isinstance(name, str):
        return None
    name = name.strip()
    return name or None


def _clean_articles(raw: dict) -> list[str]:
    articles = raw.get("articles")
    if not isinstance(articles, list):
        return []
    paths: list[str] = []
    for item in articles:
        if isinstance(item, str) and item.strip():
            path = item.strip()
            if path not in paths:
                paths.append(path)
    return paths


def _clean_rating(raw: dict) -> int | None:
    rating = raw.get("rating")
    if isinstance(rating, bool):
        return None
    if isinstance(rating, float) and rating.is_integer():
        rating = int(rating)
    if not isinstance(rating, int):
        return None
    return rating if 1 <= rating <= 5 else None


def _validate_blocks(
    raw: dict, articles: list[str], article_texts: Mapping[str, str]
) -> tuple[list[BuildingBlock], list[str]]:
    """Keep the Mentioned projects whose repository URL appears in the
    grounding Articles; reject invented URLs with a reason."""
    raw_blocks = raw.get("building_blocks")
    if not isinstance(raw_blocks, list):
        return [], []
    grounding_text = "\n".join(
        article_texts.get(path, "") for path in articles
    )
    blocks: list[BuildingBlock] = []
    reasons: list[str] = []
    for raw_block in raw_blocks:
        block = BuildingBlock.from_dict(raw_block)
        if block is None:
            continue
        if block.url and block.url not in grounding_text:
            reasons.append(
                f"rejected building block '{block.name}': repository URL "
                f"'{block.url}' does not appear in the grounding articles"
            )
            continue
        blocks.append(block)
    return blocks, reasons
