"""The model pass of an ideas run.

One pass decides staleness against the last successful run: when nothing
changed and force was not set, the Agent is skipped and every previous
artifact stays as it was. Otherwise the publication-date window is decided
first (#63): Articles published on or after the cutoff go to the Agent, and
Articles before the day or with no publication date stay out entirely —
they reach neither the payload, nor the Combination checks, nor the Concept
filter. Inside the window the run sends each changed Article in full and
each unchanged Article as its stored brief, asks the named Agent once,
validates the response against the graph, applies the Idea history, and
writes the artifacts. Nothing is written until the Agent's answer is
validated, so a failure leaves every previous artifact in place. A window
that holds no Article writes an Idea report that says so and skips the ask,
leaving the previous Ideas and Idea history in place.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from ..settings import Settings
from ..storage import database
from . import artifacts, prompts
from . import briefs as briefs_module
from . import combination as combination_module
from . import filtering as filtering_module
from . import history as history_module
from . import ranking as ranking_module
from . import state as state_module
from . import window as window_module
from .client import agent_label, build_client
from .gate import GraphCurrency
from .model import apply_history, parse_model_response, validate_ideas
from .report import ReportData, render_empty_window_report, render_report


def run_model_pass(
    settings: Settings,
    *,
    output_dir: Path,
    currency: GraphCurrency,
    agent: str,
    force: bool = False,
    concept_filter: tuple[str, ...] = (),
    cutoff: date = window_module.DEFAULT_AFTER,
    client_factory=None,
) -> int:
    articles = sorted(currency.articles, key=lambda article: article.path)
    article_hashes = {article.path: article.content_hash for article in articles}
    titles = {article.path: article.title for article in articles}
    language = settings.ideas.language

    prior_state = state_module.load_run_state(output_dir)
    staleness = state_module.evaluate_staleness(
        prior_state,
        settings=settings,
        article_hashes=article_hashes,
        concept_filter=concept_filter,
        agent=agent,
        after=cutoff,
    )

    if not staleness.stale and not force:
        print(
            "No new Ideas were generated: nothing changed since the last idea run "
            "(Articles, report language, processing version, Concept filter, "
            "cutoff, platform description, Agent). Use --force to ask the Agent anyway."
        )
        return 0

    if staleness.stale:
        for reason in staleness.reasons:
            print(f"stale: {reason}")

    # The publication-date window: membership is decided before the Agent
    # payload is built (#63). Articles outside the window never reach the
    # Agent, the Combination checks, or the Concept filter.
    window = window_module.resolve_window(
        {
            article.path: (article.published_at, article.email_digest_subject)
            for article in articles
        },
        cutoff=cutoff,
    )
    in_window = [article for article in articles if article.path in window.included_paths]
    in_window_hashes = {article.path: article.content_hash for article in in_window}
    in_window_titles = {article.path: article.title for article in in_window}

    if not in_window:
        output_dir.mkdir(parents=True, exist_ok=True)
        artifacts.report_path(output_dir).write_text(
            render_empty_window_report(
                agent_label(agent),
                window_module.format_after_flag(cutoff),
                tuple((path, titles[path], reason) for path, reason in window.excluded),
            ),
            encoding="utf-8",
        )
        state_module.write_run_state(
            output_dir,
            state_module.build_run_state(
                settings,
                article_hashes=article_hashes,
                concept_filter=concept_filter,
                agent=agent,
                after=cutoff,
            ),
        )
        print(
            f"No Article was published on or after {window_module.format_after_flag(cutoff)}: "
            "no Ideas were proposed and no Agent was asked."
        )
        print(f"Idea report: {artifacts.report_path(output_dir)}")
        return 0

    paths_by_id = {article.article_id: article.path for article in in_window}
    conn = database.connect(settings.paths.database_path)
    try:
        concept_filter_result = filtering_module.resolve_concept_filter(
            conn, words=concept_filter, article_paths_by_id=paths_by_id
        )
        if concept_filter and not concept_filter_result.selected_any:
            _report_empty_filter(concept_filter_result, articles)
            return 0
        pair_index = combination_module.build_pair_evidence_index(
            conn,
            article_ids=frozenset(paths_by_id),
            paths=paths_by_id,
            similarity_threshold=settings.relationships.similar_to.minimum_article_similarity,
        )
    finally:
        conn.close()

    eligible_paths = (
        concept_filter_result.eligible_article_paths if concept_filter else None
    )

    client = build_client(settings, agent=agent, client_factory=client_factory)

    stored_briefs = briefs_module.load_briefs(output_dir)
    history = history_module.load_history(output_dir)
    full_text_paths = _full_text_paths(
        staleness,
        article_hashes=in_window_hashes,
        stored_briefs=stored_briefs,
        language=language,
        included=window.included_paths,
    )
    article_texts = {
        article.path: (settings.paths.articles_dir / article.path).read_text(encoding="utf-8")
        for article in in_window
    }

    system = prompts.system_prompt(
        language=language,
        platform_description=settings.ideas.platform_description,
    )
    user = prompts.user_payload(
        articles=[
            (
                prompts.article_full_entry(
                    path,
                    in_window_titles[path],
                    eligible=eligible_paths is None or path in eligible_paths,
                    text=article_texts[path],
                )
                if path in full_text_paths
                else prompts.article_brief_entry(
                    path,
                    in_window_titles[path],
                    eligible=eligible_paths is None or path in eligible_paths,
                    brief=stored_briefs[path].to_payload(),
                )
            )
            for path in sorted(in_window_hashes)
        ],
        history_names=[entry.name for entry in history],
        language=language,
        max_ideas=settings.ideas.max_ideas,
    )

    response = client.complete(system, user)

    try:
        payload = parse_model_response(response)
    except ValueError as exc:
        raise RuntimeError(f"The ideas model response could not be used: {exc}") from exc
    raw_ideas = [item for item in payload["ideas"] if isinstance(item, dict)]

    outcome = validate_ideas(
        raw_ideas,
        available_articles=in_window_titles,
        eligible_articles=eligible_paths,
        article_texts=article_texts,
    )
    combination_check = combination_module.attach_combination_evidence(
        outcome.ideas,
        index=pair_index,
        ids_by_path={article.path: article.article_id for article in in_window},
    )
    published, history_dropped = apply_history(combination_check.ideas, history)
    dropped = outcome.dropped + combination_check.dropped + history_dropped
    published, over_cap = ranking_module.rank_and_cap(
        published, max_ideas=settings.ideas.max_ideas
    )

    new_briefs = briefs_module.parse_briefs(
        payload.get("briefs"),
        full_text_paths=frozenset(full_text_paths),
        article_hashes=in_window_hashes,
        titles=in_window_titles,
        language=language,
    )
    # The brief store covers the graph: briefs of Articles outside the window
    # stay stored for a later window that includes them again (#63).
    merged_briefs = briefs_module.prune_briefs(
        {**stored_briefs, **new_briefs}, set(article_hashes)
    )

    new_history = history_module.append_published(history, published)

    output_dir.mkdir(parents=True, exist_ok=True)
    briefs_module.write_briefs(output_dir, merged_briefs)
    artifacts.write_json(
        artifacts.ideas_path(output_dir), {"ideas": [idea.to_dict() for idea in published]}
    )
    history_module.write_history(output_dir, new_history)
    artifacts.report_path(output_dir).write_text(
        render_report(
            ReportData(
                agent=agent_label(agent),
                articles=tuple(
                    (path, in_window_titles[path]) for path in sorted(in_window_titles)
                ),
                published=published,
                dropped=dropped,
                rejected_blocks=outcome.rejected_blocks,
                removed_articles=staleness.removed_articles,
                filter_hits=concept_filter_result.hits if concept_filter else (),
                excluded_articles=(
                    tuple(
                        (path, in_window_titles[path])
                        for path in sorted(in_window_titles)
                        if path not in eligible_paths
                    )
                    if eligible_paths is not None
                    else ()
                ),
                outside_articles=tuple(
                    (path, titles[path], reason) for path, reason in window.excluded
                ),
                language=language,
                max_ideas=settings.ideas.max_ideas,
                over_cap=over_cap,
            )
        ),
        encoding="utf-8",
    )
    state_module.write_run_state(
        output_dir,
        state_module.build_run_state(
            settings,
            article_hashes=article_hashes,
            concept_filter=concept_filter,
            agent=agent,
            after=cutoff,
        ),
    )

    window_note = (
        f"{len(window.excluded)} outside the window, " if window.excluded else ""
    )
    print(
        f"Proposed {len(published)} Idea(s) from {len(in_window)} Article(s) "
        f"({window_note}{len(dropped)} dropped, "
        f"{len(outcome.rejected_blocks)} rejected building block(s)); "
        f"{len(full_text_paths)} Article(s) re-read in full, "
        f"{len(in_window) - len(full_text_paths)} sent as briefs."
    )
    print(f"Idea report: {artifacts.report_path(output_dir)}")
    print(f"Ideas: {artifacts.ideas_path(output_dir)}")
    print(f"Idea history: {artifacts.history_path(output_dir)}")
    return 0


def _report_empty_filter(filter_result, articles) -> None:
    """Say the filter selected nothing, list the Articles, skip the model."""
    if filter_result.unmatched_words:
        print(
            "The Concept filter word(s) "
            + ", ".join(f"'{word}'" for word in filter_result.unmatched_words)
            + " matched no concept name or alias: no Articles were selected."
        )
    else:
        print(
            "The Concept filter matched concept(s) "
            + ", ".join(filter_result.matched_concepts)
            + " that no Article mentions: no Articles were selected."
        )
    print("Articles in the graph:")
    for article in articles:
        print(f"- {article.title or article.path} (`{article.path}`)")
    print("The Agent was skipped and nothing was written.")


def _full_text_paths(
    staleness,
    *,
    article_hashes: dict[str, str],
    stored_briefs: dict,
    language: str,
    included: frozenset[str],
) -> set[str]:
    """Which Articles go out with full text: the changed and added ones
    inside the window, plus any Article whose stored brief cannot stand in
    (first reading or the report language changed). Articles outside the
    window are never re-read (#63)."""
    full = {path for path in staleness.changed_articles if path in included}
    for path, content_hash in article_hashes.items():
        brief = stored_briefs.get(path)
        if brief is None or not brief.usable_for(content_hash=content_hash, language=language):
            full.add(path)
    return full
