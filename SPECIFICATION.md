# Medium Markdown Knowledge Graph — Final Specification

**Status:** Final Draft (Pre-Implementation)  
**Date:** 2026-12-15  
**Target Runtime:** Local CPU-only Python environment + Obsidian vault

---

## 1. Overview & Goals

The **Medium Markdown Knowledge Graph** is an offline-first, incremental, explainable, Markdown-native system that analyzes a local collection of Medium articles stored as Markdown files and discovers structured, evidence-backed connections between them.

### Core Design Principles
- **Parse, don't extract (first):** Deterministically extract explicit structure—frontmatter, headings, Markdown hyperlinks, wiki-links, tags, and references—before invoking NLP or embedding models.
- **CPU-only & lightweight:** Runs on standard developer hardware without a dedicated GPU, local LLM runtime (Ollama), external graph database (Neo4j), or vector database server (ChromaDB).
- **Explainable by default:** Keep explicit links, shared concepts, and semantic similarity as distinct, inspectable evidence types rather than collapsing them into an opaque single score.
- **Non-destructive:** Original Markdown files in `articles/` are treated as immutable source inputs and are never overwritten.
- **Incremental:** Track file content hashes (SHA-256) and processing versions so only new or modified articles are reprocessed.

---

## 2. Non-Goals & Constraints

- **No GPU / Ollama required** in the core pipeline.
- **No Neo4j or ChromaDB** in the core pipeline (SQLite + NumPy + NetworkX cover collections of up to several thousand articles).
- **No LLM agent in v1:** Agentic Q&A is deferred until the deterministic/embedding graph is built, browsable, and evaluated.
- **No hallucinated relationships:** Graph paths represent corpus connections, not proof of factual claims.

---

## 3. Technology Stack

| Layer | Technology | Role |
|---|---|---|
| Language | Python 3.11+ | Core pipeline & CLI |
| Markdown parsing | `markdown-it-py` (+ YAML frontmatter parser) | Structured parsing of headings, links, code blocks, tags |
| Chunking | Heading-aware, token-limited splitter (`langchain-text-splitters`) | Split long articles within model token limits |
| Entity & concept extraction | `spaCy` (`en_core_web_sm`) + `EntityRuler` | General NER, controlled technical vocabulary, noun phrases |
| Topic candidates | `scikit-learn` (TF-IDF) + spaCy noun phrases | Candidate concept discovery and filtering |
| Semantic embeddings | `sentence-transformers` (`all-MiniLM-L6-v2`, CPU) | 384-dim normalized chunk embeddings (256-token max input) |
| Structured storage & search | SQLite + FTS5 | Metadata, graph edges, evidence, full-text search |
| Vector storage | NumPy (`.npy`) | Compact local embedding matrix indexed by chunk/article |
| Graph traversal | `NetworkX` | Multi-hop path search and neighborhood analysis |
| Configuration | YAML (`PyYAML`) | Controlled concept vocabulary and pipeline settings |
| Navigation & visualization | Obsidian | Browse generated concept pages and wiki-link graphs |
| Optional (future) | DuckDB / approved cloud LLM | Large-scale analytics and tool-using Q&A agent |

---

## 4. Data & Graph Model

### 4.1 Node Types

1. **Article**
   - `id` (integer primary key)
   - `path` (unique relative Markdown path)
   - `title`, `author`, `source_url`, `published_at`
   - `content_hash` (SHA-256 hex digest)
   - `updated_at`

2. **Chunk**
   - `id` (integer primary key)
   - `article_id` (foreign key → `articles.id`)
   - `position` (0-based sequence index within article)
   - `heading_path` (e.g., `"Building Microservices > Communication > Asynchronous Communication"`)
   - `text` (chunk content)
   - `token_count`
   - `embedding_index` (row offset in `data/embeddings.npy`)

3. **Concept**
   - `id` (integer primary key)
   - `name` (canonical normalized name, e.g., `Apache Kafka`)
   - `category` (e.g., `technology`, `architecture`, `concept`, `candidate`)
   - `aliases` (normalized lookup aliases, e.g., `Kafka` → `Apache Kafka`, `DDD` → `Domain-Driven Design`, `K8s` → `Kubernetes`, `Postgres` → `PostgreSQL`)

### 4.2 Edge Types

| Edge Type | Endpoints | Source |
|---|---|---|
| `HAS_CHUNK` | Article → Chunk | Stage 3 (Chunking) |
| `MENTIONS` | Chunk / Article → Concept | Stage 4 (Concept extraction) |
| `LINKS_TO` | Article → Article / URL | Stage 2 (Explicit link parsing) |
| `SEMANTICALLY_SIMILAR` | Chunk ↔ Chunk / Article ↔ Article | Stage 5–6 (Cosine similarity) |
| `SHARES_CONCEPT` | Article ↔ Article | Stage 6 (Concept overlap / Jaccard) |
| `RELATED_TO` | Article ↔ Article | Stage 6 (Aggregated evidence-backed edge) |

### 4.3 Evidence & Provenance Contract

Every derived relationship edge must store:
- `source_id`, `target_id`
- `relationship_type`
- `score` (numeric, channel-specific)
- `evidence` (JSON array of structured evidence items)
- `extraction_method` (e.g., `explicit_link`, `spacy_entity_ruler`, `minilm_chunk_cosine`)
- `processing_version` (pipeline/model version identifier)

Example serialized edge:
```json
{
  "source": "article-123",
  "target": "article-456",
  "relationship": "RELATED_TO",
  "evidence": [
    {
      "type": "SHARED_CONCEPT",
      "concept": "Apache Kafka"
    },
    {
      "type": "SEMANTIC_SIMILARITY",
      "source_section": "Kafka Integration",
      "target_section": "Spring Boot Consumers",
      "score": 0.89
    }
  ]
}
```

---

## 5. Storage Schema

### 5.1 SQLite Tables (`data/knowledge.db`)

- `articles` — article metadata, relative path, SHA-256 content hash, timestamps.
- `chunks` — heading-aware text chunks, article FK, position, heading path, token count, `embedding_index`.
- `concepts` — canonical concept names, category, status (`approved` | `candidate`).
- `concept_aliases` — alias-to-concept mapping for deterministic normalization.
- `chunk_concepts` — `(chunk_id, concept_id, frequency, method)` mentions with provenance.
- `article_concepts` — article-level concept mentions (e.g. frontmatter tags matching the vocabulary).
- `article_links` — explicit Markdown hyperlinks, wiki-links, tags, and external references parsed from source files.
- `embedding_cache` — content-hash keyed reuse of chunk embedding vectors per model version.
- `chunk_similarities` — top-k chunk-to-chunk semantic similarity pairs with scores and model version.
- `article_relationships` — derived article-level edges (`RELATED_TO`, `SEMANTICALLY_SIMILAR`, `SHARES_CONCEPT`, `LINKS_TO`) with score, JSON evidence payload, method, and processing version.
- `processing_state` — per-article pipeline stage checkpoints, content hash, and schema/model versions for incremental runs.
- **FTS5 virtual tables** — `articles_fts`, `chunks_fts`, and `concepts_fts` for fast BM25/full-text entry-point search.

### 5.2 Embedding Storage (`data/embeddings.npy`)

- Float32 NumPy matrix of shape `(num_chunks, 384)` containing L2-normalized vectors.
- Indexed via `chunks.embedding_index`.
- Article-level similarity is derived from normalized chunk embeddings (e.g., mean of top-k strongest cross-article chunk matches, plus optional mean-pooled article vector).

---

## 6. Seven-Stage Processing Pipeline

### Stage 1: Ingestion & Incremental Detection (`ingestion/markdown_parser.py`)
- Recursively scan `articles/` for `*.md` files, skipping hidden path segments.
- Remove database rows for articles no longer present on disk during incremental runs.
- Compute SHA-256 hash per file and compare against `processing_state`.
- Skip unchanged files unless `--force` or a new `processing_version` is active.
- Parse YAML frontmatter (title, author, source URL, publication date, tags) and Markdown AST (headings, paragraphs, links, fenced code blocks).
- Never modify source files in `articles/`.

### Stage 2: Explicit Edge Parsing (`ingestion/markdown_parser.py`)
- Extract internal Markdown links (including reference-style definitions), Obsidian `[[wiki-links]]` from prose only, external Medium/reference URLs, and frontmatter tags.
- Resolve internal references relative to the linking article's directory where applicable; URL-decode percent-encoded paths.
- Store resolved internal links in `article_links`; vocabulary-matched frontmatter tags also create article-level `article_concepts` mentions.
- Re-resolve stored internal links on later runs when target articles are added or removed, without reprocessing the source file.

### Stage 3: Markdown-Aware Chunking (`ingestion/chunker.py`)
- Split Markdown first by heading hierarchy (`#`, `##`, `###`, `####`), preserving full heading path metadata (`Title > Section > Subsection > Subsubsection`).
- Apply recursive token-limited splitting to oversized sections using the embedding model's tokenizer:
  - Target chunk size: **180–200 tokens** (leaving room for heading context within MiniLM's 256-token limit).
  - Overlap: **~30 tokens**.
  - Separators: `["\n\n", "\n", ". ", " ", ""]`.
- Keep fenced code blocks intact where possible and filter out trivial/empty chunks.

### Stage 4: Concept & Entity Extraction (`extraction/`)
- Strip Markdown syntax cleanly while preserving readable prose.
- Run spaCy `en_core_web_sm` with a custom `EntityRuler` (`before="ner"`, `overwrite_ents=True`) populated from `config/concepts.yaml`.
- Normalize extracted entities through `concept_aliases` (`normalization.py`).
- Extract candidate noun phrases (`concepts.py`) filtered by stop words, punctuation, minimum length, frequency, and TF-IDF; store unknown terms as `candidate` concepts pending curation.

### Stage 5: CPU Embedding Generation (`embeddings/encoder.py`)
- Prepend each chunk's heading path to its text (within the 256-token budget).
- Encode in batches on CPU with `sentence-transformers/all-MiniLM-L6-v2` and `normalize_embeddings=True`.
- Persist vectors to `data/embeddings.npy` and record `embedding_index` in `chunks`.

### Stage 6: Connection Discovery & Scoring (`embeddings/similarity.py`, `graph/relationships.py`, `graph/builder.py`)
- **Chunk similarity:** Compute cosine similarity via dot product of normalized chunk vectors; retain top-k cross-article chunk matches above threshold.
- **Article semantic similarity:** Aggregate chunk matches (e.g., mean of top-3 best-matching chunks per article pair) and retain top matching section pairs as evidence.
- **Concept similarity:** Compute Jaccard overlap of approved concepts between articles (`|A ∩ B| / |A ∪ B|`) and list shared concepts as evidence.
- **Separate evidence channels:** Store explicit links, shared concepts, and semantic similarity independently; synthesize `RELATED_TO` edges using configurable rules from `config/settings.yaml` (calibrated empirically rather than fixed a priori).

### Stage 7: Obsidian Export (`export/obsidian.py`)
- Generate concept overview pages in `concepts/<concept-slug>.md` listing linked articles, aliases, and category.
- Generate non-destructive related-article sidecar/index views (or dedicated export folder) with Obsidian `[[wiki-links]]` grouped by evidence type (explicit links, shared concepts, similar passages) and citing matching section headings and scores.
- Never overwrite original files under `articles/`. Export destinations must not **equal** `articles_dir`, must not sit **inside** it, and must not **contain** it (`export/validation.py` enforces this before writes).

---

## 7. Search, Graph Traversal & Optional Agent Layer

### 7.1 Local Search & Traversal (`graph/traversal.py`)
- **Entry-point search:** SQLite FTS5 across articles, chunks, and concepts. Combining FTS with embedding similarity retrieval is deferred; track in a follow-up issue when needed.
- **Path search:** Load graph into NetworkX and run bounded shortest-path / BFS traversal (max **3–4 hops**).
- **Shortcut mitigation:** Exclude or down-weight overly generic high-degree concept nodes so paths remain meaningful.

### 7.2 Phase 4 CLI and Agent Tool Contract
The CLI exposes the same evidence the agent layer uses (see `knowledge search` and `knowledge eval` in section 9). When `features.phase4_agent_tools` is enabled, an optional approved cloud LLM may query the graph exclusively through deterministic, evidence-returning helpers in `agent/tools.py`:
- `resolve_article_id(query)` — map an article path, stem, or title to `articles.id` (same resolution rules as `knowledge report`).
- `full_text_search(query, limit_per_kind)` — FTS5 across articles, chunks, and concepts (`graph/traversal.search_entry_point`).
- `search_articles(query)` / `search_concepts(query)` — filtered views of FTS results.
- `find_related_articles(article_id)`
- `find_path(source_id, target_id)`
- `get_article_sections(article_id)`
- `get_relationship_evidence(source_id, target_id)`

Every answer must cite machine-checkable chunk/edge evidence and refuse unsupported claims.

---

## 8. Configuration

### `config/concepts.yaml`
Defines the controlled concept vocabulary, categories, and aliases used by `EntityRuler` and normalization.

### `config/settings.yaml`
Defines paths (`articles`, `concepts`, `data/knowledge.db`, `data/embeddings.npy`), chunking under `chunking` (`target_tokens`, `overlap_tokens`, `max_tokens`; aliases `chunk_size` and `chunk_overlap` are accepted), embedding model (`sentence-transformers/all-MiniLM-L6-v2`, `device: cpu`, `batch_size`), spaCy model (`en_core_web_sm`), relationship rule thresholds (numeric defaults ship uncalibrated; section 11 describes calibration with `knowledge eval`), traversal limits (`traversal.max_hops`, `traversal.max_concept_degree`), and feature flags such as `features.phase4_agent_tools`.

---

## 9. First Milestone (CLI Scope)

The first milestone delivers a local CLI (`knowledge`) that reads a Markdown directory and produces:
1. A populated SQLite knowledge graph (`data/knowledge.db`) and embedding store (`data/embeddings.npy`).
2. A ranked, evidence-backed related-article report for each article (`knowledge report`, plus `export/related/*.md` from `knowledge run` / `knowledge export`).
3. Obsidian-compatible concept pages (`concepts/*.md`) with numeric suffixes when slug collisions occur, without modifying source articles.

CLI commands:
- `knowledge run` — full pipeline stages 1–7; writes `data/knowledge.db`, `data/embeddings.npy`, `concepts/*.md`, and related-article reports.
- `knowledge report <article>` — print one ranked, evidence-cited related-article report from the existing database (article query: id, path, stem, or exact title).
- `knowledge export` — regenerate concept pages and related reports from the database without re-running embeddings or relationship discovery. Export output paths must not equal `articles_dir`, must not sit inside it, and must not contain it.
- `knowledge search <query>` — read-only FTS5 search across articles, chunks, and concepts; prints JSON grouped by kind (`--limit` per category, default 10).
- `knowledge eval [--pairs path]` — score stored `RELATED_TO` edges against labeled pairs (precision, recall, evidence quality); default pairs file `tests/fixtures/labeled_pairs.yaml`.

---

## 10. Project Structure

```text
.
├── articles/                  # Immutable source Medium Markdown files
├── concepts/                  # Generated Obsidian concept overview pages
├── config/
│   ├── concepts.yaml          # Controlled concept vocabulary & aliases
│   └── settings.yaml          # Pipeline, model, and threshold settings
├── data/                      # Runtime artifacts (knowledge.db, embeddings.npy)
├── src/
│   └── knowledge/
│       ├── __init__.py
│       ├── cli.py             # CLI entry point
│       ├── ingestion/
│       │   ├── __init__.py
│       │   ├── markdown_parser.py
│       │   └── chunker.py
│       ├── extraction/
│       │   ├── __init__.py
│       │   ├── entities.py
│       │   ├── concepts.py
│       │   └── normalization.py
│       ├── embeddings/
│       │   ├── __init__.py
│       │   ├── encoder.py
│       │   └── similarity.py
│       ├── graph/
│       │   ├── __init__.py
│       │   ├── builder.py
│       │   ├── relationships.py
│       │   └── traversal.py
│       ├── storage/
│       │   ├── __init__.py
│       │   └── database.py
│       └── export/
│           ├── __init__.py
│           └── obsidian.py
├── tests/                     # Unit, integration, and evaluation tests
├── SPECIFICATION.md           # This specification
├── README.md                  # Quick project overview
├── pyproject.toml             # Package metadata & declared dependencies
└── .gitignore
```

---

## 11. Evaluation & Quality Criteria

### Graph & Relationship Evaluation
- Build a benchmark of **50–100 manually labeled article pairs** categorized as `strongly_related`, `partially_related`, or `unrelated`.
- The committed benchmark lives at `tests/fixtures/labeled_pairs.yaml` (paired with `tests/fixtures/benchmark_articles/` and the core synthetic corpus). Run `knowledge eval --pairs tests/fixtures/labeled_pairs.yaml` after a pipeline build to report **precision**, **recall**, and **evidence quality** (whether cited sections and concepts genuinely justify the link).
- **Threshold calibration** on a production corpus remains open: update `config/settings.yaml` relationship thresholds using `knowledge eval` when production labels are available.
- The committed connection-validity benchmark for the real Medium corpus lives at `articles/evals/connection-validity.pairs.jsonl` (81 labeled pairs with shared concepts, labeler quotes, and hard negatives; its format and provenance are documented in `articles/evals/README.md`). Run `knowledge verify` after a pipeline build to score the graph's stored links against it; the command loads the benchmark via `knowledge.eval.connection_input`, runs the two-suite verifier, prints the per-pair report, and exits 1 when the suite fails. Pairs whose articles are not in the corpus fail as "article not ingested", so the benchmark is meaningful only over a corpus that contains its articles.

### Two-Suite Verifier
`knowledge.eval.verifier` is the single place a suite passes or fails. It scores two independent claims and never blends them; the two results are printed separately, each case with its own pass or fail, and any failed case fails its suite. `knowledge verify` is its command line: it feeds the connection-validity suite from the JSONL benchmark and the database (articles, `RELATED_TO`, `SHARES_CONCEPT`, `SEMANTICALLY_SIMILAR`, and `LINKS_TO` rows, plus the alias table from `config/concepts.yaml`) and prints the report; answer faithfulness stays `NOT RUN` until reader responses exist.
- **Answer faithfulness** — each answer check (one question, one article, the reference answer, the passages from that article; question type and difficulty carried unscored) is scored from the reader's cited chunk ids, chunk texts, chunk articles, and a refused flag. A positive case passes only when the reader did not refuse and every required passage, after collapsing extra whitespace, lies wholly inside one cited chunk of that check's article; joining chunks never creates a match. A negative passes only when the reader refused and every cited chunk belongs to the named article. A cited chunk from any other article fails the case, as does a check whose article was not ingested. The suite is not run until reader responses are supplied; an unrun suite is not a pass.
- **Connection validity** — each labeled pair (two articles, a relation, the listed shared concepts, the labeler's quotes, and whether it is a hard negative) is scored from the links the graph stored for the Medium collection. `RELATED_TO` is the same-theme link and `SHARES_CONCEPT` is the shared-concept link. A strongly related pair needs both links with every listed shared concept named by its canonical name or an alias (extra concepts allowed; a loose name counts as absent). A partially related pair needs the shared-concept link and must not carry the same-theme link. An unrelated pair — hard negatives included, under the same rule — must carry neither. A pair with either article not ingested fails before links are considered; article order is ignored; a stored link counts by its presence, not its score. Similarity edges, explicit links, and the labeler's quotes are reported (hard negatives with a forbidden link, similarity/explicit link counts by relation — each stored edge counts once, bucketed by the relation of the benchmark pair it connects; per-pair quote-hit notes) and never change a verdict. A supplied input with zero cases or pairs passes vacuously and renders its zero count; an unrun suite is not a pass.

### Future Agent Evaluation (Phase 4+)
- **Path accuracy**
- **Citation precision**
- **Refusal correctness** (refusing unsupported claims)
- **False refusal rate**

---

## 12. Phased Roadmap

1. **Phase 1 — Foundation:** Markdown ingestion, explicit link parsing, heading-aware chunking, incremental hashing, and SQLite schema.
2. **Phase 2 — Concepts:** spaCy NER, `EntityRuler` controlled vocabulary, alias normalization, and candidate noun-phrase extraction.
3. **Phase 3 — Semantics & Export:** CPU Sentence Transformers embeddings, chunk/article similarity, evidence-backed relationships, and Obsidian export.
4. **Phase 4 — Search, Evaluation & Optional Agent:** SQLite FTS5 search, NetworkX multi-hop traversal, labeled-pair evaluation harness, and optional tool-using LLM layer.
