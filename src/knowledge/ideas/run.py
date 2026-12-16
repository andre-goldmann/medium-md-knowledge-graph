"""The ideas run: orchestration of one `knowledge ideas` invocation.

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

from pathlib import Path

from ..settings import Settings
from . import artifacts
from .client import agent_label, validate_agent
from .gate import check_graph_currency, format_currency_error
from .report import render_no_articles_report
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

    from . import engine

    return engine.run_model_pass(
        settings,
        output_dir=output_dir,
        currency=currency,
        agent=agent,
        force=force,
        concept_filter=concept_filter,
        cutoff=cutoff,
        client_factory=client_factory,
    )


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
