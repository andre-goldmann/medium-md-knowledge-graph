"""Explicit pipeline stage functions (inputs/outputs) for stages 1–7."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..embeddings.encoder import embedding_input, embed_chunks, save_matrix
from ..embeddings.similarity import ChunkMeta, compute_article_pair_matches
from ..extraction import concepts as concept_extraction
from ..extraction.entities import extract_concept_mentions
from ..extraction.normalization import normalize_label, strip_markdown
from ..graph.relationships import LinkEvidence, build_relationships
from ..ingestion.chunker import Chunker
from ..ingestion.markdown_parser import resolve_internal_target, resolve_links
from ..settings import Settings
from ..storage import database
from ..storage.records import (
    ChunkRecord,
    ConceptStatus,
    ExtractionMethod,
    LinkRecord,
    PER_ARTICLE_INGEST_STAGES,
)
from .run_stats import RunStats


def _category_of(name: str, vocabulary) -> str:
    for spec in vocabulary:
        if spec.name == name:
            return spec.category
    return "concept"


@dataclass
class IngestionPlan:
    hashes: dict[str, str]
    to_process: list[str]
    skipped: int
    removed: int


def validate_articles_dir(articles_dir: Path) -> None:
    if not articles_dir.exists() or not articles_dir.is_dir():
        raise RuntimeError(
            f"Configured articles_dir '{articles_dir}' does not exist or is not a directory."
        )


def stage_plan_incremental(
    conn,
    hashes: dict[str, str],
    *,
    force: bool,
    model_version: str,
    processing_version: str,
) -> IngestionPlan:
    state = database.load_processing_state(conn)
    to_process: list[str] = []
    skipped = 0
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
            skipped += 1
            continue
        to_process.append(rel_path)
    removed = database.delete_articles_not_in(conn, hashes)
    return IngestionPlan(hashes=hashes, to_process=to_process, skipped=skipped, removed=removed)


def stage_process_article(
    conn,
    *,
    settings: Settings,
    rel_path: str,
    parsed,
    article_id: int,
    articles_by_path: dict[str, int],
    all_paths: list[str],
    hashes: dict[str, str],
    chunker: Chunker | None,
    nlp_pipeline,
    alias_index,
    vocabulary,
    model_version: str,
    processing_version: str,
    stats: RunStats,
) -> None:
    resolved = resolve_links(parsed, all_paths)
    chunks = chunker.chunk_article(parsed.sections) if chunker else []
    stored_chunks = database.replace_chunks(
        conn,
        article_id,
        [
            ChunkRecord(
                position=chunk.position,
                heading_path=chunk.heading_path,
                text=chunk.text,
                token_count=chunk.token_count,
            )
            for chunk in chunks
        ],
    )
    stats.chunks_stored += len(stored_chunks)
    database.clear_concept_mentions_for_article(conn, article_id)
    chunk_texts = [strip_markdown(chunk.text) for chunk in stored_chunks]
    for chunk, mentions in zip(
        stored_chunks, extract_concept_mentions(chunk_texts, nlp_pipeline, alias_index)
    ):
        for name, frequency in mentions.ruler.items():
            concept_id = database.upsert_concept(
                conn, name, _category_of(name, vocabulary), ConceptStatus.APPROVED
            )
            database.add_chunk_mention(
                conn,
                chunk.id,
                concept_id,
                frequency,
                ExtractionMethod.ENTITY_RULER,
                processing_version,
            )
        for name, frequency in mentions.ner.items():
            concept_id = database.upsert_concept(
                conn,
                name,
                concept_extraction.CANDIDATE_CATEGORY,
                ConceptStatus.CANDIDATE,
            )
            database.add_chunk_mention(
                conn,
                chunk.id,
                concept_id,
                frequency,
                ExtractionMethod.SPACY_NER,
                processing_version,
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
                ConceptStatus.CANDIDATE,
            )
            stats.candidate_concepts += 1
        for chunk, counts in zip(stored_chunks, candidate_counts):
            for name, frequency in counts.items():
                concept_id = database.upsert_concept(
                    conn,
                    name,
                    concept_extraction.CANDIDATE_CATEGORY,
                    ConceptStatus.CANDIDATE,
                )
                database.add_chunk_mention(
                    conn,
                    chunk.id,
                    concept_id,
                    frequency,
                    ExtractionMethod.NOUN_PHRASE,
                    processing_version,
                )
    tag_mentions = []
    for tag in parsed.frontmatter.tags:
        canonical = alias_index.get(normalize_label(tag))
        if canonical:
            tag_mentions.append(
                (
                    database.upsert_concept(
                        conn,
                        canonical,
                        _category_of(canonical, vocabulary),
                        ConceptStatus.APPROVED,
                    ),
                    ExtractionMethod.FRONTMATTER_TAG,
                )
            )
    database.replace_article_mentions(conn, article_id, tag_mentions, processing_version)
    database.replace_article_links(
        conn,
        article_id,
        [
            LinkRecord(
                link_type=link.link_type,
                target=link.target,
                label=link.label,
                source_heading_path=link.source_heading_path,
                target_article_id=articles_by_path.get(link.target_article_path)
                if link.target_article_path
                else None,
                target_article_path=link.target_article_path,
                extraction_method=ExtractionMethod.MARKDOWN_AST,
                processing_version=processing_version,
            )
            for link in resolved.links
        ],
        processing_version,
    )
    database.record_processing_state(
        conn,
        rel_path,
        hashes[rel_path],
        list(PER_ARTICLE_INGEST_STAGES),
        model_version,
        processing_version,
    )
    stats.processed += 1


def stage_refresh_link_resolutions(conn, articles_by_path: dict[str, int], all_paths: list[str]) -> None:
    database.refresh_article_link_resolutions(conn, articles_by_path)
    resolutions = []
    for row in database.unresolved_internal_links(conn):
        target_path = resolve_internal_target(
            row["target"], all_paths, source_path=row["source_path"]
        )
        if target_path:
            resolutions.append((row["id"], articles_by_path[target_path], target_path))
    database.resolve_article_links(conn, resolutions)


def stage_embed(
    conn,
    settings: Settings,
    encode: Callable,
    model_version: str,
    processing_version: str,
    stats: RunStats,
) -> list:
    chunk_rows = database.list_chunks_in_canonical_order(conn)
    inputs = [embedding_input(chunk.heading_path, chunk.text) for chunk in chunk_rows]
    matrix, encoded, cached = embed_chunks(
        inputs,
        encode,
        model_version,
        lambda version, digest_list: database.load_cached_vectors(conn, version, digest_list),
        lambda version, entries: database.store_cached_vectors(conn, version, entries),
    )
    save_matrix(matrix, settings.paths.embeddings_path)
    database.set_embedding_indices(conn, [(chunk.id, index) for index, chunk in enumerate(chunk_rows)])
    stats.embeddings_encoded = encoded
    stats.embeddings_cached = cached
    return chunk_rows, matrix


def stage_relationships(
    conn,
    settings: Settings,
    chunk_rows,
    matrix,
    model_version: str,
    processing_version: str,
    stats: RunStats,
) -> None:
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


def stage_export(
    conn,
    settings: Settings,
    run_export: bool,
    stats: RunStats,
) -> None:
    if not run_export:
        return
    from ..export.loaders import load_export_bundle
    from ..export.obsidian import write_concept_pages, write_related_reports

    articles_dir = settings.paths.articles_dir
    bundle = load_export_bundle(conn)
    stats.concept_pages = len(
        write_concept_pages(
            conn, settings.paths.concepts_dir, articles_dir=articles_dir, bundle=bundle
        )
    )
    related_dir = settings.paths.concepts_dir.parent / "export" / "related"
    stats.reports = len(
        write_related_reports(
            conn,
            related_dir,
            settings.export.related_top_n,
            articles_dir=articles_dir,
            bundle=bundle,
        )
    )