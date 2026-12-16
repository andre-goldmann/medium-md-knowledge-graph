"""The model pass of an ideas run.

One pass: read the Articles the current graph holds, hand them to the
configured local model as data, validate the response against the graph, and
write the three artifacts — the Idea report, the Ideas from this run, and
the Idea history. Nothing is written until the model call and the validation
have succeeded, so a failure leaves every previous artifact in place.

Staleness, Article briefs, and the skip path arrive with #50; Combination
evidence with #51; ranking and platform-fit marks with #52; the Concept
filter with #53.
"""

from __future__ import annotations

from pathlib import Path

from ..settings import Settings
from . import artifacts, history as history_module, prompts
from .gate import GraphCurrency
from .model import parse_model_response, validate_ideas
from .report import ReportData, render_report


def run_model_pass(
    settings: Settings,
    *,
    output_dir: Path,
    currency: GraphCurrency,
    force: bool = False,
    concept_filter: tuple[str, ...] = (),
    client_factory=None,
) -> int:
    from .client import build_client

    client = build_client(settings, client_factory)

    articles = sorted(currency.articles, key=lambda article: article.path)
    article_texts = {
        article.path: (settings.paths.articles_dir / article.path).read_text(
            encoding="utf-8"
        )
        for article in articles
    }
    history = history_module.load_history(output_dir)

    system = prompts.system_prompt(
        language=settings.ideas.language,
        platform_description=settings.ideas.platform_description,
    )
    user = prompts.user_payload(
        articles=[
            prompts.article_full_entry(
                article.path,
                article.title,
                eligible=True,
                text=article_texts[article.path],
            )
            for article in articles
        ],
        history_names=[entry.name for entry in history],
        language=settings.ideas.language,
        max_ideas=settings.ideas.max_ideas,
    )

    response = client.complete(system, user)

    try:
        raw_ideas = parse_model_response(response)
    except ValueError as exc:
        raise RuntimeError(f"The ideas model response could not be used: {exc}") from exc

    outcome = validate_ideas(
        raw_ideas,
        available_articles={article.path: article.title for article in articles},
        eligible_articles=None,
        article_texts=article_texts,
    )
    published = outcome.ideas

    new_history = history_module.append_published(history, published)

    output_dir.mkdir(parents=True, exist_ok=True)
    artifacts.write_json(
        artifacts.ideas_path(output_dir), {"ideas": [idea.to_dict() for idea in published]}
    )
    history_module.write_history(output_dir, new_history)
    artifacts.report_path(output_dir).write_text(
        render_report(
            ReportData(
                articles=tuple((article.path, article.title) for article in articles),
                published=published,
                dropped=outcome.dropped,
                rejected_blocks=outcome.rejected_blocks,
                language=settings.ideas.language,
                max_ideas=settings.ideas.max_ideas,
            )
        ),
        encoding="utf-8",
    )

    print(
        f"Proposed {len(published)} Idea(s) from {len(articles)} Article(s) "
        f"({len(outcome.dropped)} dropped, {len(outcome.rejected_blocks)} rejected building block(s))."
    )
    print(f"Idea report: {artifacts.report_path(output_dir)}")
    print(f"Ideas: {artifacts.ideas_path(output_dir)}")
    print(f"Idea history: {artifacts.history_path(output_dir)}")
    return 0
