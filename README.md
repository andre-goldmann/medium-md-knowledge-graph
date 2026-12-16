# Medium Markdown Knowledge Graph

An offline-first, CPU-only, explainable knowledge graph for analyzing and connecting Medium articles stored as Markdown files, with Obsidian-compatible exports.

See [`SPECIFICATION.md`](SPECIFICATION.md) for the complete architecture, data model, pipeline design, and roadmap.

## Status

First Milestone implemented: the `knowledge` CLI runs pipeline stages 1–7 end to end and produces a populated SQLite knowledge graph, an embedding store, ranked evidence-backed related-article reports, and Obsidian-compatible concept pages — without modifying source articles.

## One-time setup

1. **Install the package** (Python 3.11+):

   ```bash
   pip install -e ".[dev]"
   ```

2. **Provision the spaCy model** (one-time download, pinned wheel URL):

   ```bash
   pip install -e ".[models]"
   # equivalent: pip install https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
   ```

3. **Sentence Transformer embeddings**: `sentence-transformers/all-MiniLM-L6-v2` downloads automatically on the first `knowledge run` (one-time, CPU-only).

## Usage

Add Markdown articles to `articles/` (they are treated as immutable inputs and are never modified), then:

```bash
# Run all pipeline stages 1-7: parse, chunk, extract, embed, connect, export.
knowledge run
# Re-run everything even if nothing changed:
knowledge run --force

# Print the ranked, evidence-cited related-article report for one article
# (by id, path, file stem, or exact title) from the existing database.
knowledge report building-event-driven-microservices

# Regenerate concepts/*.md and export/related/*.md from the existing database
# without re-running pipeline stages.
knowledge export
```

Use `--config path/to/settings.yaml` to point the CLI at a different configuration.

### Available commands

| Command | What it does |
|---|---|
| `knowledge run` | Run pipeline stages 1–7: parse, chunk, extract, embed, connect, export (incremental) |
| `knowledge run --force` | Re-run everything even if nothing changed |
| `knowledge report <id\|path\|title>` | Ranked, evidence-cited related-article report for one article |
| `knowledge export` | Regenerate `concepts/*.md` and `export/related/*.md` without re-running pipeline stages |
| `knowledge search "<query>"` | FTS5 search across articles, chunks, and concepts, returning ranked hits |
| `knowledge eval --pairs file.yaml` | Evaluate relationship quality on labeled article pairs |
| `knowledge verify [--pairs file.jsonl]` | Run the connection-validity suite of the two-suite verifier on the labeled-pair benchmark (default: `articles/evals/connection-validity.pairs.jsonl`) against the stored graph; exits 1 when the suite fails |

### Beyond the CLI

- **Obsidian vault**: `concepts/` and `export/related/` are Obsidian-compatible with `[[wikilinks]]`. Open the repo folder as a vault to get a clickable knowledge graph of your articles.
- **Direct SQL**: `data/knowledge.db` is plain SQLite (articles, chunks, concepts, links, similarities, FTS tables) — queryable with any tool.
- **Grow it**: drop new Markdown into `articles/` and re-run `knowledge run` — only changed articles are reprocessed and embeddings are cached.

## Outputs

| Artifact | Location | Description |
|---|---|---|
| Knowledge graph | `data/knowledge.db` | SQLite database with articles, chunks, concepts, links, similarities, relationships, processing state, and FTS5 search tables |
| Embeddings | `data/embeddings.npy` | Float32 `(num_chunks, 384)` L2-normalized MiniLM vectors, indexed by `chunks.embedding_index` |
| Concept pages | `concepts/<concept-slug>.md` | Obsidian pages listing linked articles, aliases, and category |
| Related-article reports | `export/related/<article-slug>.md` | Ranked reports grouped by evidence type (explicit links, shared concepts, similar passages) |

Configuration lives in `config/settings.yaml` (paths, chunking, thresholds, `processing_version`) and `config/concepts.yaml` (controlled vocabulary and aliases).

## Tests

```bash
pytest               # fast default suite: blank spaCy pipeline + deterministic fake embeddings, no downloads
pytest -m slow       # opt-in end-to-end integration test using the real models (skipped when absent)
```
