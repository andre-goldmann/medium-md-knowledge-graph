"""SQLite storage facade: one import surface over per-concern modules."""

from __future__ import annotations

from .articles_db import (
    delete_articles_not_in,
    get_article_by_path,
    list_articles,
    upsert_article,
)
from .chunks_db import (
    list_chunks_for_article,
    list_chunks_in_canonical_order,
    replace_chunks,
    set_embedding_indices,
)
from .concepts_db import (
    add_article_mention,
    add_chunk_mention,
    approved_concept_details_by_article,
    approved_concepts_by_article,
    clear_concept_mentions_for_article,
    ensure_vocabulary,
    replace_article_mentions,
    upsert_concept,
)
from .embedding_cache_db import load_cached_vectors, store_cached_vectors
from .fts_db import (
    fts_search_all,
    populate_fts,
    search_articles_fts,
    search_chunks_fts,
    search_concepts_fts,
)
from .links_db import (
    refresh_article_link_resolutions,
    replace_article_links,
    resolve_article_links,
    resolved_internal_links,
    unresolved_internal_links,
)
from .processing_state_db import append_processing_stages, load_processing_state, record_processing_state
from .relationships_db import (
    concept_article_degrees,
    list_relationships,
    load_pair_diagnostics,
    related_articles,
    relationships_between,
    replace_article_relationships,
    replace_chunk_similarities,
    replace_pair_diagnostics,
)
from .schema_core import (
    SCHEMA_VERSION,
    ArticleRow,
    ChunkRow,
    connect,
    initialize_schema,
    utc_now,
)

__all__ = [
    "SCHEMA_VERSION",
    "ArticleRow",
    "ChunkRow",
    "connect",
    "initialize_schema",
    "utc_now",
    "populate_fts",
    "search_articles_fts",
    "search_chunks_fts",
    "search_concepts_fts",
    "fts_search_all",
    "upsert_article",
    "get_article_by_path",
    "list_articles",
    "delete_articles_not_in",
    "replace_chunks",
    "list_chunks_in_canonical_order",
    "list_chunks_for_article",
    "set_embedding_indices",
    "upsert_concept",
    "ensure_vocabulary",
    "add_chunk_mention",
    "replace_article_mentions",
    "approved_concepts_by_article",
    "approved_concept_details_by_article",
    "clear_concept_mentions_for_article",
    "replace_article_links",
    "resolved_internal_links",
    "refresh_article_link_resolutions",
    "unresolved_internal_links",
    "resolve_article_links",
    "replace_chunk_similarities",
    "replace_pair_diagnostics",
    "load_pair_diagnostics",
    "replace_article_relationships",
    "list_relationships",
    "relationships_between",
    "related_articles",
    "concept_article_degrees",
    "load_cached_vectors",
    "store_cached_vectors",
    "load_processing_state",
    "record_processing_state",
    "append_processing_stages",
]