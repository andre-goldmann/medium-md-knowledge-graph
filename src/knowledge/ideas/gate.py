"""Graph-currency gate for the ideas command.

The ideas command never re-ingests: it proposes Ideas only from a graph that
matches the Articles on disk. A missing database, an Article added, removed,
or changed since the last graph run, or a stored processing version that
differs from the configured one all make the graph stale, and the command
refuses — telling the developer to run the graph pipeline — without writing
any Idea artifact.

A current graph is also a *completed* build: the processing-state table is
the graph-wide build fingerprint, and it must cover exactly the current
corpus — every Article carries a state row whose content hash matches the
stored Article and in which all seven pipeline stages are completed. A build
that crashed after article ingestion (stages 1–4) or between embeddings and
relationships leaves such a fingerprint behind, and the gate refuses.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from ..graph.builder import scan_article_files, sha256_file
from ..settings import Settings
from ..storage import database
from ..storage.records import PipelineStage

RUN_PIPELINE_HINT = "Run the graph pipeline ('knowledge run') first."

ALL_PIPELINE_STAGES = frozenset(stage.value for stage in PipelineStage)


@dataclass(frozen=True)
class GraphArticle:
    """One Article the graph holds, as the ideas command sees it.

    ``published_at`` and ``email_digest_subject`` are the values the graph
    stored for the Article; the ideas window reads them, never the Markdown
    file (#63).
    """

    article_id: int
    path: str
    title: str
    content_hash: str
    published_at: str = ""
    email_digest_subject: str = ""


@dataclass(frozen=True)
class GraphCurrency:
    """The verdict on whether the graph matches the Articles on disk.

    ``articles`` are the graph's Articles (id, path, title, hash) and
    ``stored_processing_version`` is the processing version recorded by the
    last graph run; both are empty when the graph is missing.
    """

    current: bool
    reasons: tuple[str, ...]
    articles: tuple[GraphArticle, ...] = ()
    stored_processing_version: str = ""


def _append_reasons(
    reasons: list[str], paths: Iterable[str], message: Callable[[str], str]
) -> None:
    """Record one stale-graph reason per path, paths already in report order."""
    reasons.extend(message(path) for path in paths)


def check_graph_currency(settings: Settings) -> GraphCurrency:
    """Compare the graph against the articles directory and the configured
    processing version."""
    db_path = Path(settings.paths.database_path)
    if not db_path.exists() or not _schema_present(db_path):
        return GraphCurrency(
            current=False,
            reasons=(f"no knowledge database found at '{db_path}'",),
        )

    conn = database.connect(db_path)
    try:
        articles = tuple(
            GraphArticle(
                article_id=article.id,
                path=article.path,
                title=article.title,
                content_hash=article.content_hash,
                published_at=article.published_at,
                email_digest_subject=article.email_digest_subject,
            )
            for article in database.list_articles(conn)
        )
        state = database.load_processing_state(conn)
    finally:
        conn.close()

    reasons: list[str] = []

    disk_hashes = {
        str(path.relative_to(settings.paths.articles_dir).as_posix()): sha256_file(path)
        for path in scan_article_files(
            settings.paths.articles_dir, settings.paths.exclude_dirs
        )
    }
    graph_hashes = {article.path: article.content_hash for article in articles}

    added = sorted(set(disk_hashes) - set(graph_hashes))
    _append_reasons(
        reasons, added, lambda path: f"article on disk is not in the graph: {path}"
    )
    removed = sorted(set(graph_hashes) - set(disk_hashes))
    _append_reasons(
        reasons,
        removed,
        lambda path: f"article in the graph is missing from disk: {path}",
    )
    changed = sorted(
        path
        for path in set(disk_hashes) & set(graph_hashes)
        if disk_hashes[path] != graph_hashes[path]
    )
    _append_reasons(
        reasons, changed, lambda path: f"article changed since the last graph run: {path}"
    )

    stored_versions = {row["processing_version"] for row in state.values()}
    if len(stored_versions) == 1:
        stored_processing_version = next(iter(stored_versions))
    else:
        stored_processing_version = ""
    configured_version = settings.pipeline.processing_version
    if articles and not state:
        reasons.append("graph articles carry no processing state")
        stored_processing_version = ""
    elif stored_processing_version != configured_version and articles:
        reasons.append(
            f"graph processing version '{stored_processing_version}' does not match "
            f"the configured '{configured_version}'"
        )

    # The graph-wide build fingerprint: per-Article state must cover the whole
    # graph with matching hashes and every pipeline stage completed. Ingestion
    # commits article rows and versions before embeddings and relationships
    # run, so versions alone cannot distinguish a finished build from a
    # crashed one (#66).
    _append_reasons(
        reasons,
        sorted(set(graph_hashes) - set(state)),
        lambda path: f"article in the graph has no processing state: {path}",
    )
    _append_reasons(
        reasons,
        sorted(
            path
            for path in set(graph_hashes) & set(state)
            if state[path]["content_hash"] != graph_hashes[path]
        ),
        lambda path: f"article processing state does not match the stored article: {path}",
    )
    _append_reasons(
        reasons,
        sorted(
            path
            for path in set(graph_hashes) & set(state)
            if not ALL_PIPELINE_STAGES <= set(state[path]["stages_completed"])
        ),
        lambda path: f"graph build for '{path}' did not complete every pipeline stage",
    )

    return GraphCurrency(
        current=not reasons,
        reasons=tuple(reasons),
        articles=articles,
        stored_processing_version=stored_processing_version,
    )


def format_currency_error(currency: GraphCurrency) -> str:
    """The refusal message for a stale graph, ending in the single command
    that makes the graph current."""
    lines = ["The knowledge graph is not current; no Ideas were proposed."]
    lines.extend(f"- {reason}" for reason in currency.reasons)
    lines.append(RUN_PIPELINE_HINT)
    return "\n".join(lines)


def _schema_present(db_path: Path) -> bool:
    """A database file without the articles/processing_state tables is no
    graph at all."""
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        tables = {row[0] for row in rows}
        return "articles" in tables and "processing_state" in tables
    finally:
        conn.close()
