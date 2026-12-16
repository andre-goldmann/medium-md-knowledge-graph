"""CLI entry point for the Medium Markdown Knowledge Graph.

Commands:
- knowledge run     executes pipeline stages 1-7 and writes DB, embeddings,
                    concept pages, and related-article reports.
- knowledge report  prints the ranked, evidence-cited report for one article
                    from the existing database without re-running stages.
- knowledge export  regenerates concept pages and reports from the existing
                    database without re-running stages.
- knowledge verify  runs the connection-validity suite of the two-suite
                    verifier on a labeled-pair benchmark against the stored
                    graph; exits 1 when the suite fails.
- knowledge ideas  proposes product Ideas from the current graph by asking
                    one Agent named on the command (--agent zai asks z.ai,
                    --agent grok asks Grok); refuses when the graph is not
                    current. Takes --after to keep only Articles published on
                    or after a day (day.month.year; default 01.01.2026).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .export.article_lookup import find_article
from .export.loaders import load_export_bundle, load_related_edges
from .export.obsidian import write_export
from .export.render import render_related_report
from .graph.builder import run_pipeline
from .ingestion.chunker import PretrainedTokenizer
from .settings import load_settings
from .storage import database

DEFAULT_CONFIG = Path("config/settings.yaml")


def build_model(embeddings_settings):
    """Load the sentence-transformers model (one-time download accepted)."""
    from .embeddings.encoder import load_sentence_transformer

    return load_sentence_transformer(embeddings_settings)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="knowledge",
        description="Offline-first, explainable Markdown knowledge graph for Medium articles.",
    )
    parser.add_argument("--config", "-c", default=str(DEFAULT_CONFIG), help="Path to settings.yaml")
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_parser = subparsers.add_parser("run", help="Run pipeline stages 1-7 over articles/")
    run_parser.add_argument("--force", action="store_true", help="Reprocess all articles, even unchanged ones")

    report_parser = subparsers.add_parser(
        "report", help="Print the ranked, evidence-cited report for one article"
    )
    report_parser.add_argument("article", help="Article id, path, file stem, or exact title")

    subparsers.add_parser("export", help="Regenerate concept pages and related-article reports")

    search_parser = subparsers.add_parser("search", help="FTS search across articles, chunks, and concepts")
    search_parser.add_argument("query", help="Search query")
    search_parser.add_argument("--limit", type=int, default=10, help="Max hits per category")

    eval_parser = subparsers.add_parser(
        "eval", help="Evaluate relationship quality on labeled article pairs"
    )
    eval_parser.add_argument(
        "--pairs",
        default="tests/fixtures/labeled_pairs.yaml",
        help="YAML file with labeled article pairs",
    )

    verify_parser = subparsers.add_parser(
        "verify",
        help="Run the connection-validity suite on a labeled-pair benchmark; "
        "exit code 1 when the suite fails",
    )
    verify_parser.add_argument(
        "--pairs",
        default="articles/evals/connection-validity.pairs.jsonl",
        help="JSONL benchmark of labeled article pairs (one per line)",
    )

    ideas_parser = subparsers.add_parser(
        "ideas",
        help="Propose product Ideas from the current graph by asking one Agent "
        "named on the command (--agent zai asks z.ai through the pi CLI; "
        "--agent grok asks Grok through the agent CLI)",
    )
    ideas_parser.add_argument(
        "--agent",
        default="",
        metavar="AGENT",
        help="The Agent to ask for Ideas (required; accepted values: zai, grok)",
    )
    ideas_parser.add_argument(
        "--after",
        default="",
        metavar="DAY",
        help="Keep only Articles published on or after this day, written "
        "day.month.year (for example 01.02.2026); the named day is included, "
        "Articles with no publication date stay out, and the default is "
        "01.01.2026 (1 January 2026)",
    )
    ideas_parser.add_argument(
        "--force",
        action="store_true",
        help="Ask the Agent even when nothing is stale",
    )
    ideas_parser.add_argument(
        "--concept",
        action="append",
        default=[],
        dest="concepts",
        metavar="WORD",
        help="Restrict which Articles ground Ideas by Concept (a name or an alias; repeatable)",
    )

    args = parser.parse_args(argv)
    settings = load_settings(args.config)

    try:
        if args.command == "run":
            return _run(settings, force=args.force)
        if args.command == "report":
            return _report(settings, args.article)
        if args.command == "export":
            return _export(settings)
        if args.command == "search":
            return _search(settings, args.query, limit=args.limit)
        if args.command == "eval":
            return _eval(settings, args.pairs)
        if args.command == "verify":
            return _verify(settings, args.pairs)
        if args.command == "ideas":
            return _ideas(
                settings,
                agent=args.agent,
                force=args.force,
                concepts=tuple(args.concepts),
                after=args.after,
            )
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 2


def _require_database(settings) -> Path:
    db_path = Path(settings.paths.database_path)
    if not db_path.exists():
        raise RuntimeError(
            f"No knowledge database found at '{db_path}'. Run 'knowledge run' first."
        )
    return db_path


def _run(settings, *, force: bool) -> int:
    from .embeddings.encoder import encode_fn_from_model

    model = build_model(settings.embeddings)
    stats = run_pipeline(
        settings,
        encode_fn=encode_fn_from_model(model, settings.embeddings),
        tokenizer=PretrainedTokenizer(model.tokenizer),
        force=force,
    )
    print(
        f"Processed {stats.processed} article(s) ({stats.skipped} unchanged, "
        f"{stats.removed} removed) into {settings.paths.database_path}."
    )
    print(
        f"Chunks: {stats.chunks_stored}; embeddings encoded {stats.embeddings_encoded}, "
        f"reused {stats.embeddings_cached} cached vector(s)."
    )
    print(f"Concepts: {stats.concepts_stored} ({stats.candidate_concepts} candidates).")
    print(
        f"Chunk similarity pairs: {stats.chunk_similarity_pairs}; "
        f"article relationships: {stats.relationships}."
    )
    print(f"Exported {stats.concept_pages} concept page(s) and {stats.reports} report(s).")
    if stats.vault_files:
        print(
            f"Vault: {stats.vault_articles} article note(s), {stats.vault_concepts} concept "
            f"page(s) in {settings.paths.vault_dir}."
        )
    return 0


def _report(settings, article_query: str) -> int:
    _require_database(settings)
    conn = database.connect(settings.paths.database_path)
    try:
        article = find_article(conn, article_query)
        if article is None:
            print(f"error: no article matches '{article_query}'.", file=sys.stderr)
            return 1
        bundle = load_export_bundle(conn)
        edges = load_related_edges(conn, article.id)
        print(
            render_related_report(article, edges, settings.export.related_top_n, bundle=bundle),
            end="",
        )
    finally:
        conn.close()
    return 0


def _search(settings, query: str, *, limit: int) -> int:
    import json

    from .graph.traversal import search_entry_point

    _require_database(settings)
    conn = database.connect(settings.paths.database_path)
    try:
        results = search_entry_point(conn, query, limit_per_kind=limit)
    finally:
        conn.close()
    print(json.dumps(results, indent=2))
    return 0


def _eval(settings, pairs_path: str) -> int:
    from pathlib import Path

    from .eval.harness import evaluate_pairs, load_labeled_pairs, metrics_to_json

    pairs_file = Path(pairs_path)
    if not pairs_file.exists():
        raise RuntimeError(f"Pairs file not found: '{pairs_file}'")
    _require_database(settings)
    conn = database.connect(settings.paths.database_path)
    try:
        pairs = load_labeled_pairs(pairs_file)
        metrics = evaluate_pairs(conn, pairs)
    finally:
        conn.close()
    print(metrics_to_json(metrics))
    return 0


def _verify(settings, pairs_path: str) -> int:
    from pathlib import Path

    from .eval.connection_input import build_connection_input, load_pairs_jsonl
    from .eval.verifier import format_report, verify

    pairs_file = Path(pairs_path)
    if not pairs_file.exists():
        raise RuntimeError(f"Pairs file not found: '{pairs_file}'")
    _require_database(settings)
    conn = database.connect(settings.paths.database_path)
    try:
        pairs = load_pairs_jsonl(pairs_file)
        connection = build_connection_input(
            conn,
            pairs,
            settings.paths.concepts_config,
            settings.paths.corpus_vocabulary_config,
        )
        report = verify(connection_validity=connection)
    except ValueError as exc:
        raise RuntimeError(f"invalid pairs file '{pairs_file}': {exc}") from exc
    finally:
        conn.close()
    print(
        f"Verifying {len(pairs)} pair(s) from '{pairs_file}' against "
        f"'{settings.paths.database_path}'."
    )
    print(format_report(report))
    result = report.connection_validity
    return 0 if result is not None and result.passed else 1


def _ideas(
    settings,
    *,
    agent: str,
    force: bool = False,
    concepts: tuple[str, ...] = (),
    after: str = "",
) -> int:
    from .ideas.run import run_ideas

    return run_ideas(
        settings, agent=agent, force=force, concept_filter=concepts, after=after
    )


def _export(settings) -> int:
    _require_database(settings)
    conn = database.connect(settings.paths.database_path)
    try:
        from .export.vault import write_vault

        concept_pages, reports = write_export(conn, settings)
        vault_stats = write_vault(conn, settings)
    finally:
        conn.close()
    print(
        f"Wrote {len(concept_pages)} concept page(s) and {len(reports)} related-article report(s)."
    )
    print(
        f"Vault ({settings.paths.vault_dir}): {vault_stats.article_notes} article note(s), "
        f"{vault_stats.concept_pages} concept page(s), {vault_stats.files_written} file(s) total."
    )
    return 0
