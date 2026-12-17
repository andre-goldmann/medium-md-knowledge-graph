"""The ideas run: one module behind the entry the reader and the tests use.

Order of operations, each refusing before the next:

1. The output directory must sit outside the articles directory (a run must
   never write into the source library).
2. The graph must be current — a missing database, Articles added, removed,
   or changed since the last graph run, or a stored processing version that
   differs from the configured one all refuse the run without writing
   anything, leaving any previous Idea artifacts in place. This check keeps
   the currency error even when --agent is also missing or unknown.
3. The Agent named on --agent must be an accepted value; the refusal happens
   before any Article text is sent and leaves previous artifacts in place.
4. The --after day must be a real day written day.month.year; the refusal
   also happens before any Article text is sent and leaves previous
   artifacts in place (#63).
5. A current graph with no Articles writes an Idea report that says so (and
   names the Agent) and skips the ask.
6. Otherwise the run decides staleness, keeps only the Articles published on
   or after the cutoff day, asks the named Agent once about those, validates
   its output against the graph, and writes the artifacts.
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
from . import state as state_module
from . import window as window_module
from .client import agent_label, build_client, validate_agent
from .gate import GraphCurrency, check_graph_currency, format_currency_error
from .model import parse_model_response, validate_ideas
from .report import ReportData, render_empty_window_report, render_no_articles_report, render_report
from .window import DEFAULT_AFTER, parse_after_flag


def run_ideas(
    settings: Settings,
    *,
    agent: str,
    force: bool = False,
    concept_filter: tuple[str, ...] = (),
    after: str = "",
    client_factory=None,
) -> int:
    """Run one ideas invocation; returns the process exit code.

    ``agent`` names the Agent to ask (required; accepted value: ``zai``);
    ``force`` calls the Agent even when nothing is stale (#50);
    ``concept_filter`` restricts which Articles ground Ideas (#53);
    ``after`` is the publication-date cutoff as typed on --after
    (day.month.year; empty means the default day, 1 January 2026) (#63);
    ``client_factory`` builds the Agent client (#60) — the CLI passes the
    pi client, tests a fake.
    """
    output_dir = Path(settings.ideas.output_dir)
    _reject_output_dir(output_dir, settings.paths.articles_dir)

    currency = check_graph_currency(settings)
    if not currency.current:
        raise RuntimeError(format_currency_error(currency))

    agent = validate_agent(agent)

    cutoff = parse_after_flag(after) if after.strip() else DEFAULT_AFTER

    if not currency.articles:
        output_dir.mkdir(parents=True, exist_ok=True)
        artifacts.report_path(output_dir).write_text(
            render_no_articles_report(agent_label(agent)), encoding="utf-8"
        )
        print("No Articles were found; no Ideas were proposed and no Agent was asked.")
        return 0

    return _run_with_articles(
        settings,
        output_dir=output_dir,
        currency=currency,
        agent=agent,
        force=force,
        concept_filter=concept_filter,
        cutoff=cutoff,
        client_factory=client_factory,
    )


def _run_with_articles(
    settings: Settings,
    *,
    output_dir: Path,
    currency: GraphCurrency,
    agent: str,
    force: bool,
    concept_filter: tuple[str, ...],
    cutoff: date,
    client_factory,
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
            generic_df_ratio=settings.relationships.concepts.generic_df_ratio,
            omitted_concepts=frozenset(concept_filter_result.matched_concepts),
        )
    finally:
        conn.close()

    eligible_paths = (
        concept_filter_result.eligible_article_paths if concept_filter else None
    )

    history = history_module.load_history(output_dir)
    changed_in_window = frozenset(
        path for path in staleness.changed_articles if path in window.included_paths
    )
    article_payload = briefs_module.prepare_article_payload(
        output_dir,
        settings.paths.articles_dir,
        article_hashes=in_window_hashes,
        titles=in_window_titles,
        changed_paths=changed_in_window,
        language=language,
        eligible_paths=eligible_paths,
    )

    client = build_client(settings, agent=agent, client_factory=client_factory)
    system = prompts.system_prompt(
        language=language,
        platform_description=settings.ideas.platform_description,
    )
    user = prompts.user_payload(
        articles=article_payload.entries,
        history_names=history_module.history_names(history),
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
        article_texts=article_payload.texts,
    )
    combination_check = combination_module.attach_combination_evidence(
        outcome.ideas,
        index=pair_index,
        ids_by_path={article.path: article.article_id for article in in_window},
    )

    output_dir.mkdir(parents=True, exist_ok=True)

    briefs_module.commit_briefs(
        output_dir,
        payload.get("briefs"),
        full_text_paths=article_payload.full_text_paths,
        article_hashes=in_window_hashes,
        titles=in_window_titles,
        language=language,
        graph_article_paths=set(article_hashes),
    )

    history_outcome = history_module.publish(
        output_dir,
        history,
        combination_check.ideas,
        max_ideas=settings.ideas.max_ideas,
    )
    published = history_outcome.published
    dropped = (
        outcome.dropped + combination_check.dropped + history_outcome.dropped
    )

    artifacts.write_json(
        artifacts.ideas_path(output_dir), {"ideas": [idea.to_dict() for idea in published]}
    )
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
                over_cap=history_outcome.over_cap,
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

    full_count = len(article_payload.full_text_paths)
    window_note = (
        f"{len(window.excluded)} outside the window, " if window.excluded else ""
    )
    print(
        f"Proposed {len(published)} Idea(s) from {len(in_window)} Article(s) "
        f"({window_note}{len(dropped)} dropped, "
        f"{len(outcome.rejected_blocks)} rejected building block(s)); "
        f"{full_count} Article(s) re-read in full, "
        f"{len(in_window) - full_count} sent as briefs."
    )
    print(f"Idea report: {artifacts.report_path(output_dir)}")
    print(f"Ideas: {artifacts.ideas_path(output_dir)}")
    print(f"Idea history: {artifacts.history_path(output_dir)}")
    return 0


def _reject_output_dir(output_dir: Path, articles_dir: Path) -> None:
    """Idea outputs are written outside the articles directory, so a run can
    never mix results into the source."""
    resolved_output = output_dir.resolve()
    resolved_articles = articles_dir.resolve()
    if resolved_output == resolved_articles or resolved_articles in resolved_output.parents:
        raise RuntimeError(
            f"The Idea output directory '{output_dir}' must be outside the "
            f"articles directory '{articles_dir}'."
        )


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