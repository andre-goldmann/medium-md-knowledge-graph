from dataclasses import dataclass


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
    vault_files: int = 0
    vault_articles: int = 0
    vault_concepts: int = 0