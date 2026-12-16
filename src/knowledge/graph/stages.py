"""Explicit pipeline stage functions (inputs/outputs) for stages 1–7."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..embeddings.encoder import embedding_input, embed_chunks, save_matrix
from ..embeddings.similarity import ChunkMeta, compute_article_pair_matches
from ..extraction import concepts as concept_extraction
from ..extraction.entities import extract_concept_mentions
from ..extraction.normalization import ConceptSpec, normalize_label, strip_markdown
from ..extraction.vocab_match import ConceptMention, find_mentions
from ..graph.relationships import ConceptMentionStats, LinkEvidence, build_relationships
from ..ingestion.chunker import Chunker
from ..ingestion.markdown_parser import ProseBlock, resolve_internal_target, resolve_links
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


# ---------------------------------------------------------------------------
# Quote extraction (ported from the corrected-vault generator)


_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z*\[\(\"“])")
_QUOTE_MARKUP_RE = re.compile(r"[*_]")
_MAX_QUOTE_LEN = 240


def _raw_sentences(raw_line: str) -> list[str]:
    stripped = raw_line.strip()
    stripped = re.sub(r"^(#{1,6}\s+|>\s+|[-*+]\s+|\d+\.\s+)", "", stripped)
    return [part for part in _SENT_SPLIT.split(stripped) if part.strip()]


def pick_quote(raw_line: str, needle: re.Pattern[str] | None = None) -> str | None:
    """Pick a verbatim sentence from the raw line containing the mention."""
    best: str | None = None
    for sentence in _raw_sentences(raw_line):
        plain = _QUOTE_MARKUP_RE.sub("", sentence)
        if needle is not None and not needle.search(plain) and not needle.search(sentence):
            continue
        quote = sentence.strip()
        if len(quote) > _MAX_QUOTE_LEN:
            match = needle.search(quote) if needle is not None else None
            center = match.start() if match else 0
            start = max(0, center - _MAX_QUOTE_LEN // 2)
            quote = quote[start : start + _MAX_QUOTE_LEN]
            quote = quote[quote.find(" ") + 1 :] if start > 0 else quote
            quote = quote[: quote.rfind(" ")] if len(quote) >= _MAX_QUOTE_LEN - 1 else quote
        if "](" in quote or len(quote) < 12:
            best = best or quote
            continue
        return quote.strip()
    return best.strip() if best else None


def _article_mention_blocks(parsed) -> list[ProseBlock]:
    """Title (as heading) plus all prose blocks, in document order."""
    title_block = ProseBlock(
        heading_path="",
        line_no=0,
        text=parsed.title,
        raw_line=f"# {parsed.title}",
        kind="heading",
    )
    return [title_block, *parsed.prose_blocks]


def collect_article_vocabulary_mentions(
    parsed,
    matchers,
    *,
    salient_min_count: int,
    raw_text: str,
) -> dict[str, dict]:
    """Aggregate vocabulary mentions over the title and all prose blocks.

    Returns concept name -> {frequency, in_heading, salient, forms, quotes}.
    Salient: frequency >= salient_min_count or any heading hit (title counts
    as a heading). Quotes are verbatim sentences from raw source lines,
    verified to appear in the original article text.
    """
    mentions: dict[str, dict] = {}
    for block in _article_mention_blocks(parsed):
        for hit in find_mentions(block.text, matchers):
            stats = mentions.setdefault(
                hit.concept,
                {"frequency": 0, "in_heading": False, "forms": set(), "quote_lines": []},
            )
            stats["frequency"] += 1
            stats["forms"].add(hit.surface)
            if block.kind == "heading":
                stats["in_heading"] = True
            stats["quote_lines"].append(block.raw_line)
    result: dict[str, dict] = {}
    for name, stats in mentions.items():
        salient = stats["frequency"] >= salient_min_count or stats["in_heading"]
        needle = re.compile(
            "|".join(re.escape(form) for form in sorted(stats["forms"], key=len, reverse=True)),
            re.IGNORECASE,
        )
        quotes: list[str] = []
        for raw_line in stats["quote_lines"]:
            quote = pick_quote(raw_line, needle)
            if quote and quote not in quotes and quote in raw_text:
                quotes.append(quote)
            if len(quotes) >= 2:
                break
        result[name] = {
            "frequency": stats["frequency"],
            "in_heading": stats["in_heading"],
            "salient": salient,
            "quotes": quotes,
        }
    return result


def stage_process_article(
    conn,
    *,
    settings: Settings,
    rel_path: str,
    parsed,
    raw_text: str,
    article_id: int,
    articles_by_path: dict[str, int],
    all_paths: list[str],
    hashes: dict[str, str],
    chunker: Chunker | None,
    matchers,
    nlp_pipeline,
    alias_index,
    vocabulary,
    model_version: str,
    processing_version: str,
    stats: RunStats,
) -> None:
    resolved = resolve_links(parsed, all_paths)
    chunks = chunker.chunk_prose_blocks(parsed.prose_blocks) if chunker else []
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

    # --- Article-level vocabulary matching (provenance + salience + quotes) ---
    concepts_settings = settings.relationships.concepts
    article_mentions = collect_article_vocabulary_mentions(
        parsed,
        matchers,
        salient_min_count=concepts_settings.salient_min_count,
        raw_text=raw_text,
    )
    vocab_mention_rows = []
    for name, detail in sorted(article_mentions.items()):
        concept_id = database.upsert_concept(
            conn, name, _category_of(name, vocabulary), ConceptStatus.APPROVED
        )
        vocab_mention_rows.append(
            (
                concept_id,
                detail["frequency"],
                detail["in_heading"],
                detail["salient"],
                detail["quotes"],
            )
        )

    # --- Chunk-level mentions: vocabulary matches + candidate discovery ---
    chunk_texts = [strip_markdown(chunk.text) for chunk in stored_chunks]
    for chunk in stored_chunks:
        chunk_hit_counts: dict[str, int] = {}
        for hit in find_mentions(chunk.text, matchers):
            chunk_hit_counts[hit.concept] = chunk_hit_counts.get(hit.concept, 0) + 1
        for name, frequency in sorted(chunk_hit_counts.items()):
            concept_id = database.upsert_concept(
                conn, name, _category_of(name, vocabulary), ConceptStatus.APPROVED
            )
            database.add_chunk_mention(
                conn,
                chunk.id,
                concept_id,
                frequency,
                ExtractionMethod.VOCAB_MATCH,
                processing_version,
            )
    if chunk_texts and nlp_pipeline is not None:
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

    # --- Frontmatter tag mentions (provenance only) ---
    tag_concept_ids = []
    for tag in parsed.frontmatter.tags:
        canonical = alias_index.get(normalize_label(tag))
        if canonical:
            tag_concept_ids.append(
                database.upsert_concept(
                    conn,
                    canonical,
                    _category_of(canonical, vocabulary),
                    ConceptStatus.APPROVED,
                )
            )
    database.replace_article_mentions(
        conn, article_id, vocab_mention_rows, tag_concept_ids, processing_version
    )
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


def _concept_stats_from_rows(rows: dict) -> dict[str, ConceptMentionStats]:
    return {
        name: ConceptMentionStats(
            frequency=stats["frequency"],
            in_heading=stats["in_heading"],
            salient=stats["salient"],
            quotes=tuple(stats["quotes"]),
        )
        for name, stats in rows.items()
    }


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
    concept_details = {
        article.id: {} for article in database.list_articles(conn)
    }
    for article_id, rows in database.approved_concept_details_by_article(conn).items():
        concept_details[article_id] = _concept_stats_from_rows(rows)
    records, diagnostics = build_relationships(
        pair_matches,
        concept_details,
        resolved_links,
        settings.relationships,
        processing_version,
        return_diagnostics=True,
    )
    database.replace_article_relationships(conn, records)
    database.replace_pair_diagnostics(conn, diagnostics)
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
    from ..export.obsidian import write_export
    from ..export.vault import write_vault

    concept_pages, reports = write_export(conn, settings)
    vault_stats = write_vault(conn, settings)
    stats.concept_pages = len(concept_pages)
    stats.reports = len(reports)
    stats.vault_files = vault_stats.files_written
    stats.vault_articles = vault_stats.article_notes
    stats.vault_concepts = vault_stats.concept_pages
