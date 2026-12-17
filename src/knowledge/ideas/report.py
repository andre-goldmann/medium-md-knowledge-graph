"""Idea report rendering.

The report is the human-readable account of one ideas run: the Articles it
read, the Ideas it proposes (with the proposal fields presented as the
model's proposal, never as claims the Articles made), the evidence behind
each Combination, and everything the command dropped and why.

Sections render only when they carry content: a first run shows no removed
Articles and no Concept filter, a filtered run lists what the filter left
out, a run with a window lists the Articles outside it with their reasons,
and a run whose library is empty says so and stops there. When every
Article falls outside the window, the report says so and lists them all —
no Ideas were proposed and no Agent was asked. Every report names the Agent
that was asked (or would have been asked) once, on the line directly under
the title.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .model import FilterHit, Idea, PairEvidence


@dataclass(frozen=True)
class ReportData:
    """Everything one report renders."""

    agent: str = ""  # glossary name of the Agent asked this run
    articles: tuple[tuple[str, str], ...] = ()  # (path, title) read this run
    published: tuple[Idea, ...] = ()
    dropped: tuple[tuple[str, str], ...] = ()
    rejected_blocks: tuple[tuple[str, str], ...] = ()
    removed_articles: tuple[str, ...] = ()
    filter_hits: tuple[FilterHit, ...] = ()
    excluded_articles: tuple[tuple[str, str], ...] = ()
    outside_articles: tuple[tuple[str, str, str], ...] = ()  # (path, title, reason) outside the window
    language: str = "en"
    max_ideas: int | None = None
    over_cap: int = 0


def render_no_articles_report(agent_label: str) -> str:
    """The report for a current graph that holds no Articles."""
    return f"# Idea Report\nAgent: {agent_label}\n\nNo Articles were found.\n"


def render_empty_window_report(
    agent_label: str,
    cutoff: str,
    outside_articles: tuple[tuple[str, str, str], ...],
) -> str:
    """The report for a window that holds no Article: every Article is
    named with the reason it is out, and no Agent was asked (#63)."""
    lines = ["# Idea Report", f"Agent: {agent_label}", ""]
    lines.append(
        f"No Article was published on or after {cutoff}: no Ideas were proposed "
        "and no Agent was asked."
    )
    lines.append("")
    lines.append(_OUTSIDE_WINDOW_HEADER)
    for path, title, reason in outside_articles:
        lines.append(f"- {title or path} (`{path}`) — {reason}")
    return "\n".join(lines) + "\n"


_OUTSIDE_WINDOW_HEADER = "## Articles outside the window (not sent to the Agent)"


def render_report(data: ReportData) -> str:
    lines: list[str] = ["# Idea Report"]
    if data.agent:
        lines.append(f"Agent: {data.agent}")
    lines.append("")

    if not data.articles:
        lines.append("No Articles were found.")
        return "\n".join(lines) + "\n"

    cap = f" of at most {data.max_ideas}" if data.max_ideas is not None else ""
    published_count = len(data.published)
    idea_word = "Idea" if published_count == 1 else "Ideas"
    lines.append(
        f"{len(data.articles)} Article(s) read; "
        f"{published_count} {idea_word}{cap} proposed; {len(data.dropped)} dropped."
    )
    if data.over_cap:
        lines.append(
            f"{data.over_cap} Idea(s) with lower ratings were cut by the cap "
            f"of {data.max_ideas} and were not published."
        )
    lines.append("")

    lines.append("## Articles read")
    for path, title in data.articles:
        lines.append(f"- {title or path} (`{path}`)")
    lines.append("")

    if data.outside_articles:
        lines.append(_OUTSIDE_WINDOW_HEADER)
        for path, title, reason in data.outside_articles:
            lines.append(f"- {title or path} (`{path}`) — {reason}")
        lines.append("")

    if data.removed_articles:
        lines.append("## Articles removed since the previous idea run")
        for path in data.removed_articles:
            lines.append(f"- `{path}`")
        lines.append("")

    if data.filter_hits:
        lines.append("## Concept filter")
        for hit in data.filter_hits:
            if hit.kind == "exact":
                lines.append(f"- '{hit.word}' matched the concept {hit.concept} (exact hit)")
            elif hit.kind == "close_variant":
                lines.append(
                    f"- '{hit.word}' matched the concept {hit.concept} via alias (close variant)"
                )
            else:
                lines.append(
                    f"- '{hit.word}' matched no concept name or alias (selects nothing)"
                )
        lines.append("")

    if data.excluded_articles:
        lines.append("## Articles outside the filter (ground no Idea)")
        for path, title in data.excluded_articles:
            lines.append(f"- {title or path} (`{path}`)")
        lines.append("")

    lines.append("## Ideas")
    if not data.published:
        lines.append("_No Ideas were published from this run._")
        lines.append("")
    titles = dict(data.articles)
    for index, idea in enumerate(data.published, start=1):
        lines.extend(_render_idea(index, idea, titles))
        lines.append("")

    if data.dropped:
        lines.append("## Dropped Ideas")
        for name, reason in data.dropped:
            lines.append(f"- {name}: {reason}")
        lines.append("")

    if data.rejected_blocks:
        lines.append("## Rejected building blocks")
        for idea_name, reason in data.rejected_blocks:
            lines.append(f"- In {idea_name}: {reason}")
        lines.append("")

    return "\n".join(lines).rstrip("\n") + "\n"


_KIND_LABELS = {
    "shared_concept": "shared concept",
    "explicit_link": "explicit link",
    "semantic_similarity": "semantic similarity",
}


def _render_idea(index: int, idea: Idea, titles: dict[str, str]) -> list[str]:
    kind = "Combination" if idea.is_combination else "Single-article Idea"
    lines = [f"### {index}. {idea.name} ({kind})", ""]
    if idea.pitch:
        lines.append(f"Pitch: {idea.pitch}")
    if idea.problem:
        lines.append(f"Problem: {idea.problem}")
    lines.append(f"Rating: {idea.rating}/5 — {idea.rating_rationale or '(no rationale)'}")
    lines.append("")
    lines.append("Articles:")
    for path in idea.articles:
        lines.append(f"- {titles.get(path, path) or path} (`{path}`)")
    if idea.building_blocks:
        lines.append("")
        lines.append("Building blocks (Mentioned projects):")
        for block in idea.building_blocks:
            if block.url:
                lines.append(f"- {block.name} ({block.url})")
            else:
                lines.append(f"- {block.name}")
    if idea.pair_evidence:
        lines.append("")
        lines.append("Combination evidence:")
        for item in idea.pair_evidence:
            lines.append(f"- {_render_evidence(item)}")
    if idea.builds_on:
        lines.append("")
        lines.append(f"Builds on the earlier Idea '{idea.builds_on}'.")
    lines.append("")
    lines.append("Proposal (the model's proposal, not claims the articles made):")
    for label, value in (
        ("Solution", idea.solution),
        ("Target group", idea.target_group),
        ("Monetization", idea.monetization),
        ("MVP scope", idea.mvp_scope),
        ("Effort", idea.effort),
    ):
        if value:
            lines.append(f"- {label}: {value}")
    if idea.platform_fit:
        lines.append(f"- Platform fit: {idea.platform_fit}")
    else:
        lines.append("- Platform fit: none")
    return lines


def _render_evidence(item: PairEvidence) -> str:
    pair = f"`{item.article_a}` + `{item.article_b}`"
    label = _KIND_LABELS.get(item.kind, item.kind)
    if item.kind == "shared_concept":
        return f"{pair} — {label}: {item.concept}"
    if item.kind == "explicit_link":
        return f"{pair} — {label}: links to `{item.link_target}`"
    score = f" (score {item.score})" if item.score is not None else ""
    return f"{pair} — {label}: '{item.source_section}' / '{item.target_section}'{score}"
