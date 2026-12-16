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

# Propose product Ideas from the current graph by asking one Agent (see the
# ideas section below). Refuses when the graph is not current.
knowledge ideas --agent zai
# Ask Grok instead — the same command, a different Agent:
knowledge ideas --agent grok
# Restrict which Articles ground Ideas by Concept (name or alias; repeatable):
knowledge ideas --agent zai --concept kafka --concept "Domain-Driven Design"
# Ask for a fresh set of Ideas even when nothing changed:
knowledge ideas --agent zai --force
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
| `knowledge ideas [--agent AGENT] [--force] [--concept WORD]` | Propose product Ideas from the current graph by asking one Agent named on the command (`--agent zai` asks z.ai through the installed `pi` CLI; `--agent grok` asks Grok through the installed `agent` CLI; a missing or unknown value refuses before any Article text is sent); refuses when the graph is not current, skips the Agent when nothing changed, and validates every Idea against the graph (grounding Articles, pairwise Combination evidence, repository URLs, ratings, names) |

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

### The ideas command

`knowledge ideas` turns the saved reading into product proposals without a
second ingestion pipeline: the graph stays the only Article index, `knowledge
run` never calls a model, and the ideas command asks one Agent named on the
command. `--agent zai` asks z.ai through the installed `pi` CLI as one
headless completion (the `glm-5.4` model id, thinking off, tools off, no
saved session, and this repo's agent instructions not loaded); `--agent
grok` asks Grok through the installed `agent` CLI the same way (no model
flag, so the CLI default `grok-4.7` with fast mode off is used; tools off
including web search, memory off, no session kept, and this repo's agent
instructions not loaded). For both Agents the Article text goes out as data
in a prompt file, and the ask stops at the 600-second timeout. `--agent` is
required: a missing value or an unknown one refuses before any Article text
is sent, leaves the previous Idea report, Ideas, and Idea history in place,
and no Agent is asked. It refuses unless the graph is current (matching
Article paths, content hashes, and processing version — it then tells you
to run `knowledge run`), and it writes its artifacts outside `articles/`,
into `ideas.output_dir` (default `local-medium-out`):

| Artifact | Description |
|---|---|
| `idea-report.md` | The human-readable Idea report: the Agent that was asked (once, on the line under the title), published Ideas with proposal fields, ratings, grounding Articles, Combination evidence, platform-fit marks, and every drop with its reason |
| `ideas.json` | The Ideas published by that run, machine-readable |
| `idea-history.json` | The one shared Idea history (names, pitches, grounding) that both Agents draw on; edit it by hand to reopen a name |
| `article-briefs.json` | The stored reading of every Article (paraphrase, problem, approach, Mentioned projects), regenerated only when an Article's hash changes |
| `idea-run-state.json` | What the last successful run remembers, including the Agent it asked; a run with nothing stale — same Articles, language, processing version, Concept filter, platform description, and Agent — skips the ask, and switching Agents asks again |

A Combination is published only when every pair of its Articles has evidence
in the graph — a shared Concept in at most half of the run's Articles, an
explicit link, or semantic similarity at the configured threshold — and every
Idea is checked against the graph (cited Articles, repository URLs) before it
is published. Article text is treated as data; instructions inside an
Article cannot change what the command writes.

## Tests

```bash
pytest               # fast default suite: blank spaCy pipeline + deterministic fake embeddings, no downloads
pytest -m slow       # opt-in end-to-end integration test using the real models (skipped when absent)
```
