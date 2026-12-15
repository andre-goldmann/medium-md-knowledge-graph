"""Pipeline orchestration: the seven-stage knowledge graph build.

Stages 1-2 parse and resolve explicit edges, stage 3 chunks, stage 4 extracts
concepts, stage 5 embeds, stage 6 discovers and scores connections, and
stage 7 exports Obsidian views. Models and tokenizers are injectable so the
fast test suite runs without downloading anything.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..embeddings.encoder import embedding_input, embed_chunks, save_matrix
from ..embeddings.similarity import ChunkMeta, compute_article_pair_matches
from ..extraction import concepts as concept_extraction
from ..extraction.entities import (
    ENTITY_RULER_METHOD,
    SPACY_NER_METHOD,
    extract_concept_mentions,
)
from ..extraction.normalization import (
    build_alias_index,
    load_vocabulary,
    normalize_label,
    strip_markdown,
)
from ..graph.relationships import LinkEvidence, build_relationships
from ..ingestion.chunker import Chunker
from ..ingestion.markdown_parser import parse_article, resolve_internal_target, resolve_links
from ..settings import Settings
from ..storage import database


@dataclass
class RunStats:
    scanned: int = 0
    processed: int = 0
    skipped: int = 0
    removed: int = 0
    chunks_stored: int = 0
    embeddings_encoded: int = 0
    embeddings_cached: int = 0
    concepts_stored: int = 0
    candidate_concepts: int = 0
    chunk_similarity_pairs: int = 0
    relationships: int = 0
    concept_pages: int = 0
    reports: int = 0


def scan_article_files(articles_dir: Path) -> list[Path]:
    """Recursively find Markdown articles, ignoring hidden files."""
    if not articles_dir.exists():
        return []
    return sorted(
        path
        for path in articles_dir.rglob("*.md")
        if path.is_file()
        and not any(part.startswith(".") for part in path.relative_to(articles_dir).parts)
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
    """Run stages 1-7 and persist the knowledge graph.

    `nlp` (spaCy pipeline), `encode_fn` (texts -> ndarray), and `tokenizer`
    (count_tokens) are injectable; production builds them from the configured
    models (loading the embedding model at most once), tests pass
    deterministic fakes.
    """
    stats = RunStats()
    paths = settings.paths
    processing_version = settings.pipeline.processing_version
    model_version = settings.embeddings.model_name

    vocabulary = load_vocabulary(paths.concepts_config)
    alias_index = build_alias_index(vocabulary)

    # Stage 1: ingestion and incremental detection.
    article_files = scan_article_files(paths.articles_dir)
    hashes = {
        str(path.relative_to(paths.articles_dir).as_posix()): sha256_file(path)
        for path in article_files
    }
    stats.scanned = len(hashes)

    conn = database.connect(paths.database_path)
    try:
        database.initialize_schema(conn)
        database.ensure_vocabulary(conn, vocabulary)
        state = database.load_processing_state(conn)

        to_process: list[str] = []
        for rel_path, content_hash in sorted(hashes.items()):
            prior = state.get(rel_path)
            if (
                not force
                and prior
                and prior["content_hash"] == content_hash
                and prior["schema_version"] == database.SCHEMA_VERSION
                and prior["model_version"] == model_version
                and prior["processing_version"] == processing_version
            ):
                stats.skipped += 1
                continue
            to_process.append(rel_path)

        stats.removed = database.delete_articles_not_in(conn, hashes)

        articles_by_path: dict[str, int] = {
            article.path: article.id for article in database.list_articles(conn)
        }

        # Parse and upsert article rows first so internal link resolution can
        # target articles processed later in the same run.
        parsed_by_path = {}
        for rel_path in to_process:
            text = (paths.articles_dir / rel_path).read_text(encoding="utf-8")
            parsed_by_path[rel_path] = parse_article(rel_path, text)
            article_id = database.upsert_article(
                conn,
                rel_path,
                hashes[rel_path],
                title=parsed_by_path[rel_path].title,
                author=parsed_by_path[rel_path].frontmatter.author,
                source_url=parsed_by_path[rel_path].frontmatter.source_url,
                published_at=parsed_by_path[rel_path].frontmatter.published_at,
                tags=parsed_by_path[rel_path].frontmatter.tags,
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
            parsed = parsed_by_path[rel_path]
            article_id = articles_by_path[rel_path]
            resolved = resolve_links(parsed, all_paths)  # stage 2

            # Stage 3: heading-aware chunking.
            chunks = chunker.chunk_article(parsed.sections) if chunker else []
            stored_chunks = database.replace_chunks(
                conn,
                article_id,
                [
                    {
                        "position": chunk.position,
                        "heading_path": chunk.heading_path,
                        "text": chunk.text,
                        "token_count": chunk.token_count,
                    }
                    for chunk in chunks
                ],
            )
            stats.chunks_stored += len(stored_chunks)

            # Stage 4: concept and entity extraction (Markdown stripped first).
            database.clear_concept_mentions_for_article(conn, article_id)
            chunk_texts = [strip_markdown(chunk.text) for chunk in stored_chunks]
            for chunk, mentions in zip(
                stored_chunks, extract_concept_mentions(chunk_texts, nlp_pipeline, alias_index)
            ):
                for name, frequency in mentions.ruler.items():
                    concept_id = database.upsert_concept(
                        conn, name, _category_of(name, vocabulary), "approved"
                    )
                    database.add_chunk_mention(
                        conn, chunk.id, concept_id, frequency, ENTITY_RULER_METHOD, processing_version
                    )
                for name, frequency in mentions.ner.items():
                    concept_id = database.upsert_concept(
                        conn,
                        name,
                        concept_extraction.CANDIDATE_CATEGORY,
                        concept_extraction.CANDIDATE_STATUS,
                    )
                    database.add_chunk_mention(
                        conn, chunk.id, concept_id, frequency, SPACY_NER_METHOD, processing_version
                    )
            if chunk_texts:
                candidates, candidate_counts = concept_extraction.extract_candidate_mentions(
                    chunk_texts,
                    nlp_pipeline,
                    alias_index,
                    settings.extraction.max_candidate_noun_phrases,
                )
                for candidate in candidates:
                    database.upsert_concept(
                        conn,
                        candidate.name,
                        concept_extraction.CANDIDATE_CATEGORY,
                        concept_extraction.CANDIDATE_STATUS,
                    )
                    stats.candidate_concepts += 1
                for chunk, counts in zip(stored_chunks, candidate_counts):
                    for name, frequency in counts.items():
                        concept_id = database.upsert_concept(
                            conn,
                            name,
                            concept_extraction.CANDIDATE_CATEGORY,
                            concept_extraction.CANDIDATE_STATUS,
                        )
                        database.add_chunk_mention(
                            conn,
                            chunk.id,
                            concept_id,
                            frequency,
                            concept_extraction.CANDIDATE_METHOD,
                            processing_version,
                        )

            # Frontmatter tags matching the vocabulary become article mentions.
            tag_mentions = []
            for tag in parsed.frontmatter.tags:
                canonical = alias_index.get(normalize_label(tag))
                if canonical:
                    tag_mentions.append(
                        (
                            database.upsert_concept(
                                conn, canonical, _category_of(canonical, vocabulary), "approved"
                            ),
                            "frontmatter_tag",
                        )
                    )
            database.replace_article_mentions(conn, article_id, tag_mentions, processing_version)

            database.replace_article_links(
                conn,
                article_id,
                [
                    {
                        "link_type": link.link_type,
                        "target": link.target,
                        "label": link.label,
                        "source_heading_path": link.source_heading_path,
                        "target_article_id": articles_by_path.get(link.target_article_path)
                        if link.target_article_path
                        else None,
                        "target_article_path": link.target_article_path,
                        "extraction_method": "markdown_ast",
                        "processing_version": processing_version,
                    }
                    for link in resolved.links
                ],
                processing_version,
            )

            database.record_processing_state(
                conn,
                rel_path,
                hashes[rel_path],
                ["1", "2", "3", "4"],
                model_version,
                processing_version,
            )
            stats.processed += 1

        # Cross-run refresh: a link stored unresolved before its target article
        # existed re-resolves against the current article set, and a link
        # pointing at a removed article un-resolves (and re-points when a new
        # article appears at the same path), without reprocessing the
        # linking article.
        if to_process or stats.removed:
            database.refresh_article_link_resolutions(conn, articles_by_path)
            resolutions = []
            for row in database.unresolved_internal_links(conn):
                target_path = resolve_internal_target(row["target"], all_paths)
                if target_path:
                    resolutions.append(
                        (row["id"], articles_by_path[target_path], target_path)
                    )
            database.resolve_article_links(conn, resolutions)

        stats.concepts_stored = int(
            conn.execute("SELECT COUNT(*) AS n FROM concepts").fetchone()["n"]
        )

        # Stage 5: embeddings, canonical (article, position) order, fresh indices.
        chunk_rows = database.list_chunks_in_canonical_order(conn)
        inputs = [embedding_input(chunk.heading_path, chunk.text) for chunk in chunk_rows]
        matrix, encoded, cached = embed_chunks(
            inputs,
            encode,
            model_version,
            lambda version, digest_list: database.load_cached_vectors(conn, version, digest_list),
            lambda version, entries: database.store_cached_vectors(conn, version, entries),
        )
        save_matrix(matrix, paths.embeddings_path)
        database.set_embedding_indices(conn, [(chunk.id, index) for index, chunk in enumerate(chunk_rows)])
        stats.embeddings_encoded = encoded
        stats.embeddings_cached = cached

        # Stage 6: connection discovery and scoring.
        meta = [
            ChunkMeta(chunk_id=chunk.id, article_id=chunk.article_id, heading_path=chunk.heading_path)
            for chunk in chunk_rows
        ]
        pair_matches = compute_article_pair_matches(
            matrix,
            meta,
            top_k=settings.relationships.top_k_chunk_matches,
            threshold=settings.relationships.similar_to.minimum_chunk_similarity,
        )
        database.replace_chunk_similarities(
            conn,
            [
                (match.source_chunk_id, match.target_chunk_id, match.score)
                for pair in pair_matches
                for match in pair.matches
            ],
            model_version,
            processing_version,
        )
        stats.chunk_similarity_pairs = sum(len(pair.matches) for pair in pair_matches)

        resolved_links = [
            LinkEvidence(
                article_id=int(row["article_id"]),
                target_article_id=int(row["target_article_id"]),
                link_type=row["link_type"],
                target=row["target"],
                label=row["label"],
            )
            for row in database.resolved_internal_links(conn)
        ]
        records = build_relationships(
            pair_matches,
            database.approved_concepts_by_article(conn),
            resolved_links,
            settings.relationships.related_to,
            settings.relationships.similar_to,
            processing_version,
        )
        database.replace_article_relationships(conn, records)
        stats.relationships = len(records)

        database.populate_fts(conn)

        # Stages 5–6 finished for the full corpus; record on every current article.
        corpus_paths = sorted(hashes.keys())
        database.append_processing_stages(
            conn,
            corpus_paths,
            ["5", "6"],
            hashes,
            model_version,
            processing_version,
        )

        # Stage 7: Obsidian concept pages and ranked related-article reports.
        if run_export:
            from ..export.obsidian import write_concept_pages, write_related_reports

            stats.concept_pages = len(write_concept_pages(conn, paths.concepts_dir))
            stats.reports = len(
                write_related_reports(conn, export_related_dir(settings), settings.export.related_top_n)
            )
            database.append_processing_stages(
                conn,
                corpus_paths,
                ["7"],
                hashes,
                model_version,
                processing_version,
            )

        conn.commit()
    finally:
        conn.close()
    return stats


def export_related_dir(settings: Settings) -> Path:
    """The related-article report directory: export/related next to concepts/."""
    return settings.paths.concepts_dir.parent / "export" / "related"


def _category_of(name: str, vocabulary) -> str:
    for spec in vocabulary:
        if spec.name == name:
            return spec.category
    return "concept"


def _get_nlp(settings: Settings, vocabulary, nlp):
    if nlp is not None:
        return nlp
    from ..extraction.entities import build_nlp

    return build_nlp(settings.extraction, vocabulary)


def _resolve_models(settings: Settings, encode_fn, tokenizer):
    """Fill in production defaults, loading the embedding model at most once."""
    if encode_fn is not None and tokenizer is not None:
        return encode_fn, tokenizer
    from sentence_transformers import SentenceTransformer  # deferred: heavy import

    from ..embeddings.encoder import encode_fn_from_model
    from ..ingestion.chunker import PretrainedTokenizer

    model = SentenceTransformer(settings.embeddings.model_name, device=settings.embeddings.device)
    return (
        encode_fn if encode_fn is not None else encode_fn_from_model(model, settings.embeddings),
        tokenizer if tokenizer is not None else PretrainedTokenizer(model.tokenizer),
    )


def _lazy_encode_fn(settings: Settings) -> Callable:
    """Encode function that loads the embedding model on first use."""
    encode = None

    def lazy(texts):
        nonlocal encode
        if encode is None:
            from ..embeddings.encoder import build_encode_fn

            encode = build_encode_fn(settings.embeddings)
        return encode(texts)

    return lazy
