"""The ideas run: orchestration of one `knowledge ideas` invocation.

Order of operations, each refusing before the next:

1. The output directory must sit outside the articles directory (a run must
   never write into the source library).
2. The graph must be current — a missing database, Articles added, removed,
   or changed since the last graph run, or a stored processing version that
   differs from the configured one all refuse the run without writing
   anything, leaving any previous Idea artifacts in place.
3. A current graph with no Articles writes an Idea report that says so and
   skips the model.
4. Otherwise the run decides staleness, calls the configured local model,
   validates its output against the graph, and writes the artifacts.
"""

from __future__ import annotations

from pathlib import Path

from ..settings import Settings
from . import artifacts
from .gate import check_graph_currency, format_currency_error
from .report import render_no_articles_report


def run_ideas(settings: Settings, *, force: bool = False, concept_filter: tuple[str, ...] = (), client_factory=None) -> int:
    """Run one ideas invocation; returns the process exit code.

    ``force`` calls the model even when nothing is stale (#50);
    ``concept_filter`` restricts which Articles ground Ideas (#53);
    ``client_factory`` builds the model client (#49) — the CLI passes the
    HTTP client, tests a fake.
    """
    output_dir = Path(settings.ideas.output_dir)
    _reject_output_dir(output_dir, settings.paths.articles_dir)

    currency = check_graph_currency(settings)
    if not currency.current:
        raise RuntimeError(format_currency_error(currency))

    if not currency.articles:
        output_dir.mkdir(parents=True, exist_ok=True)
        artifacts.report_path(output_dir).write_text(
            render_no_articles_report(), encoding="utf-8"
        )
        print("No Articles were found; no Ideas were proposed and the model was not called.")
        return 0

    from . import engine

    return engine.run_model_pass(
        settings,
        output_dir=output_dir,
        currency=currency,
        force=force,
        concept_filter=concept_filter,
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
