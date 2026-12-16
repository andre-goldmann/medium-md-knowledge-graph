"""Pipeline orchestration: the seven-stage knowledge graph build."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Callable

from ..export.obsidian import export_related_dir
from ..extraction.normalization import build_alias_index, load_merged_vocabulary
from ..extraction.vocab_match import build_matchers
from ..ingestion.chunker import Chunker
from ..ingestion.markdown_parser import parse_article
from ..settings import Settings
from ..storage import database
from ..storage.records import EMBEDDING_STAGES, EXPORT_STAGES, RELATIONSHIP_STAGES
from .run_stats import RunStats
from . import stages


def scan_article_files(articles_dir: Path, exclude_dirs: tuple[str, ...] = ("evals",)) -> list[Path]:
    """Recursively find Markdown articles, ignoring hidden and excluded dirs.

    Excluded folders (default: ``evals``) hold benchmark fixtures and labeled
    data — they are evaluation inputs, never articles to ingest.
    """
    if not articles_dir.exists():
        return []
    return sorted(
        path
        for path in articles_dir.rglob("*.md")
        if path.is_file()
        and not any(
            part.startswith(".") or part in set(exclude_dirs)
            for part in path.relative_to(articles_dir).parts
        )
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(65536), b""):
            digest.update(block)
    return digest.hexdigest()


def run_pipeline(
    settings: Settings,
    *,
    nlp=None,
    encode_fn=None,
    tokenizer=None,
    force: bool = False,
    run_export: bool = True,
) -> RunStats:
    """Run stages 1-7 and persist the knowledge graph."""
    stats = RunStats()
    paths = settings.paths
    processing_version = settings.pipeline.processing_version
    model_version = settings.embeddings.model_name

    stages.validate_articles_dir(paths.articles_dir)

    vocabulary = load_merged_vocabulary(paths.concepts_config, paths.corpus_vocabulary_config)
    alias_index = build_alias_index(vocabulary)
    matchers = build_matchers(vocabulary)

    article_files = scan_article_files(paths.articles_dir, paths.exclude_dirs)
    hashes = {
        str(path.relative_to(paths.articles_dir).as_posix()): sha256_file(path)
        for path in article_files
    }
    stats.scanned = len(hashes)

    conn = database.connect(paths.database_path)
    try:
        database.initialize_schema(conn)
        database.ensure_vocabulary(conn, vocabulary)
        plan = stages.stage_plan_incremental(
            conn, hashes, force=force, model_version=model_version, processing_version=processing_version
        )
        stats.skipped = plan.skipped
        stats.removed = plan.removed
        to_process = plan.to_process

        articles_by_path: dict[str, int] = {
            article.path: article.id for article in database.list_articles(conn)
        }
        parsed_by_path = {}
        for rel_path in to_process:
            text = (paths.articles_dir / rel_path).read_text(encoding="utf-8")
            parsed_by_path[rel_path] = parse_article(rel_path, text)
            frontmatter = parsed_by_path[rel_path].frontmatter
            article_id = database.upsert_article(
                conn,
                rel_path,
                hashes[rel_path],
                title=parsed_by_path[rel_path].title,
                author=frontmatter.author,
                source_url=frontmatter.source_url,
                published_at=frontmatter.published_at,
                tags=frontmatter.tags,
                reading_time=frontmatter.reading_time,
                post_id=frontmatter.post_id,
                email_digest_subject=frontmatter.email_digest_subject,
            )
            articles_by_path[rel_path] = article_id
        all_paths = sorted(articles_by_path)

        chunker = None
        nlp_pipeline = None
        if to_process:
            encode_fn, tokenizer = _resolve_models(settings, encode_fn, tokenizer)
            chunker = Chunker(settings.chunking, tokenizer)
            nlp_pipeline = _get_nlp(settings, vocabulary, nlp)
        encode = encode_fn if encode_fn is not None else _lazy_encode_fn(settings)

        for rel_path in to_process:
            stages.stage_process_article(
                conn,
                settings=settings,
                rel_path=rel_path,
                parsed=parsed_by_path[rel_path],
                raw_text=(paths.articles_dir / rel_path).read_text(encoding="utf-8"),
                article_id=articles_by_path[rel_path],
                articles_by_path=articles_by_path,
                all_paths=all_paths,
                hashes=hashes,
                chunker=chunker,
                matchers=matchers,
                nlp_pipeline=nlp_pipeline,
                alias_index=alias_index,
                vocabulary=vocabulary,
                model_version=model_version,
                processing_version=processing_version,
                stats=stats,
            )

        if to_process or stats.removed:
            stages.stage_refresh_link_resolutions(conn, articles_by_path, all_paths)

        stats.concepts_stored = int(
            conn.execute("SELECT COUNT(*) AS n FROM concepts").fetchone()["n"]
        )

        chunk_rows, matrix = stages.stage_embed(
            conn, settings, encode, model_version, processing_version, stats
        )
        stages.stage_relationships(
            conn, settings, chunk_rows, matrix, model_version, processing_version, stats
        )

        corpus_paths = sorted(hashes.keys())
        database.append_processing_stages(
            conn,
            corpus_paths,
            [*EMBEDDING_STAGES, *RELATIONSHIP_STAGES],
            hashes,
            model_version,
            processing_version,
        )

        stages.stage_export(conn, settings, run_export, stats)
        if run_export:
            database.append_processing_stages(
                conn, corpus_paths, list(EXPORT_STAGES), hashes, model_version, processing_version
            )

        conn.commit()
    finally:
        conn.close()
    return stats


def _get_nlp(settings: Settings, vocabulary, nlp):
    if nlp is not None:
        return nlp
    from ..extraction.entities import build_nlp

    return build_nlp(settings.extraction, vocabulary)


def _resolve_models(settings: Settings, encode_fn, tokenizer):
    if encode_fn is not None and tokenizer is not None:
        return encode_fn, tokenizer
    from ..embeddings.encoder import encode_fn_from_model, load_sentence_transformer
    from ..ingestion.chunker import PretrainedTokenizer

    model = load_sentence_transformer(settings.embeddings)
    return (
        encode_fn if encode_fn is not None else encode_fn_from_model(model, settings.embeddings),
        tokenizer if tokenizer is not None else PretrainedTokenizer(model.tokenizer),
    )


def _lazy_encode_fn(settings: Settings) -> Callable:
    encode = None

    def lazy(texts):
        nonlocal encode
        if encode is None:
            from ..embeddings.encoder import build_encode_fn

            encode = build_encode_fn(settings.embeddings)
        return encode(texts)

    return lazy