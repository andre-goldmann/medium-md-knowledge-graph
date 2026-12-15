"""CLI entry point for the Medium Markdown Knowledge Graph.

Commands:
- knowledge run     executes pipeline stages 1-7 and writes DB, embeddings,
                    concept pages, and related-article reports.
- knowledge report  prints the ranked, evidence-cited report for one article
                    from the existing database without re-running stages.
- knowledge export  regenerates concept pages and reports from the existing
                    database without re-running stages.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .export.article_lookup import find_article
from .export.loaders import load_export_bundle, load_related_edges
from .export.obsidian import write_concept_pages, write_related_reports
from .export.render import render_related_report
from .graph.builder import export_related_dir, run_pipeline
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

    _require_database(settings)
    conn = database.connect(settings.paths.database_path)
    try:
        pairs = load_labeled_pairs(Path(pairs_path))
        metrics = evaluate_pairs(conn, pairs)
    finally:
        conn.close()
    print(metrics_to_json(metrics))
    return 0


def _export(settings) -> int:
    _require_database(settings)
    conn = database.connect(settings.paths.database_path)
    try:
        from .export.loaders import load_export_bundle

        articles_dir = settings.paths.articles_dir
        bundle = load_export_bundle(conn)
        concept_pages = write_concept_pages(
            conn, settings.paths.concepts_dir, articles_dir=articles_dir, bundle=bundle
        )
        reports = write_related_reports(
            conn,
            export_related_dir(settings),
            settings.export.related_top_n,
            articles_dir=articles_dir,
            bundle=bundle,
        )
    finally:
        conn.close()
    print(
        f"Wrote {len(concept_pages)} concept page(s) and {len(reports)} related-article report(s)."
    )
    return 0
