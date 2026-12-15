# Medium Markdown Knowledge Graph: Chat History

**Export date:** 2026-12-15  
**Scope:** All six user requests in this conversation and the corresponding assistant guidance. This is a structured, content-preserving export, **not a word-for-word transcript**. Examples and code are included where useful.

---

## Turn 1: How to analyze and connect Medium Markdown articles

**User:** I stored medium articles as markdown files, what is the best way to analyse them and to connect them if contens are similar

**Assistant:** Recommended a local AI-assisted knowledge graph for semantic similarity, topic relationships, complementary knowledge, contradictions, and clusters.

### Initial tool proposal

| Tool | Purpose |
|---|---|
| Obsidian | Browse Markdown and visualize wiki-links |
| Ollama | Local embeddings and language models |
| ChromaDB | Embedding similarity search |
| Neo4j | Optional advanced graph queries |
| BERTopic | Optional topic discovery |
| Open WebUI | Optional chat with the collection |

### Initial pipeline

1. Extract title, author, URL, publication date, topics and technologies from Markdown.
2. Embed article content, ideally by section.
3. Find semantically similar articles via cosine similarity.
4. Optionally classify links as `SIMILAR_TO`, `EXTENDS`, `COMPLEMENTS`, `CONTRADICTS`, `PREREQUISITE_FOR`, or `ALTERNATIVE_TO`.
5. Generate a dedicated `Related Articles` section with Obsidian wiki-links.
6. Optionally represent relationships in Neo4j.

Example metadata:

```yaml
title: "Building Microservices with Spring Boot"
author: "John Doe"
source: "https://medium.com/..."
published: "2025-06-12"
topics:
  - Spring Boot
  - Microservices
  - Distributed Systems
technologies:
  - Java
  - Kafka
  - PostgreSQL
```

Example relationship:

```yaml
source: spring-boot-microservices.md
target: kafka-event-driven.md
relationship: COMPLEMENTS
similarity: 0.83
reason: >
  The first article explains microservice architecture
  while the second explains asynchronous communication.
```

Example generated links:

```markdown
## Related Articles

### Similar
- [[Microservices Architecture Patterns]]

### Complementary
- [[Event-Driven Architecture with Kafka]]
- [[Distributed Transactions with Saga]]

### Alternatives
- [[Modular Monolith Architecture]]
```

The assistant recommended topic overview pages (`topics/spring-boot.md`, `topics/microservices.md`, etc.) and an incremental pipeline that detects changed files. It suggested starting with Obsidian, Ollama and ChromaDB and postponing Neo4j. Similarity values were illustrative. The assistant asked approximately how many articles the user had.

---

## Turn 2: Avoid Ollama on a weak GPU

**User:** as my pc does not have a strong graphic card it is maybe not the best way to go with ollama

**Assistant:** Agreed that a GPU is unnecessary and recommended CPU-based Sentence Transformers.

| Method | GPU required? | Role |
|---|---|---|
| TF-IDF + cosine | No | Fast lexical baseline |
| Sentence Transformers | No | Semantic similarity; preferred |
| BERTopic | No | Topic clustering |
| spaCy | No | Entities and keywords |
| Cloud embeddings | No local GPU | Optional service |
| Ollama on CPU | No | Possible but potentially slow |

Recommended English model: `sentence-transformers/all-MiniLM-L6-v2`, approximately 22 million parameters and 384-dimensional embeddings.

Install:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install sentence-transformers scikit-learn
```

Minimal prototype:

```python
from pathlib import Path
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

model = SentenceTransformer(
    "sentence-transformers/all-MiniLM-L6-v2", device="cpu"
)
files = list(Path("articles").rglob("*.md"))
texts = [file.read_text(encoding="utf-8") for file in files]
embeddings = model.encode(texts, batch_size=16, show_progress_bar=True)
similarities = cosine_similarity(embeddings)

for i, file in enumerate(files):
    print(f"\nArticle: {file.name}")
    related = sorted(enumerate(similarities[i]),
                     key=lambda x: x[1], reverse=True)
    for j, score in related[1:6]:
        if score > 0.65:
            print(f"  {files[j].name}: {score:.2f}")
```

The assistant warned that the prototype truncates long articles, and that 0.65 is an experimental threshold. For a few thousand articles, NumPy and SQLite could replace ChromaDB. Suggested local stack: Markdown + Python + Sentence Transformers + SQLite + Obsidian. The assistant proposed concept-centric links and asked whether the articles were primarily English or multilingual.

---

## Turn 3: Splitting long articles

**User:** Explain how to split long articles

**Assistant:** Recommended **Markdown-aware chunking**, splitting by headings before applying recursive size limits. The MiniLM model's default maximum input is 256 tokens, so long articles must be chunked.

| Strategy | Assessment |
|---|---|
| Fixed word count | Simple but breaks concepts |
| Recursive paragraphs/sentences | Good |
| Markdown headings + recursive split | Preferred |

Initial parameters: 150–200 words or, better, 150–200 tokens; approximately 30-token overlap; preserve headings, title and preferably code blocks; avoid very short chunks.

Example source:

```markdown
# Building Microservices

## Introduction
Microservices are an architectural style...

## Communication
Microservices communicate using REST APIs...

### Synchronous Communication
REST and gRPC are commonly used...

### Asynchronous Communication
Kafka and RabbitMQ enable asynchronous...

## Testing
Testing distributed systems requires...
```

Each chunk should retain the article title and heading path.

Install:

```bash
pip install langchain-text-splitters sentence-transformers
```

Split by Markdown headings:

```python
from pathlib import Path
from langchain_text_splitters import (
    MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter
)

markdown = Path("article.md").read_text(encoding="utf-8")
headers = [
    ("#", "Title"),
    ("##", "Section"),
    ("###", "Subsection"),
    ("####", "Subsubsection"),
]
header_splitter = MarkdownHeaderTextSplitter(
    headers_to_split_on=headers, strip_headers=False
)
sections = header_splitter.split_text(markdown)
```

Use the model tokenizer for oversized sections:

```python
from sentence_transformers import SentenceTransformer

model = SentenceTransformer(
    "sentence-transformers/all-MiniLM-L6-v2", device="cpu"
)
text_splitter = RecursiveCharacterTextSplitter(
    chunk_size=200,
    chunk_overlap=30,
    length_function=lambda text: len(
        model.tokenizer.encode(text, add_special_tokens=False)
    ),
    separators=["\n\n", "\n", ". ", " ", ""]
)
chunks = text_splitter.split_documents(sections)
```

Embed chunks with heading context:

```python
texts = []
for chunk in chunks:
    metadata = chunk.metadata
    context = " > ".join(
        str(metadata[key])
        for key in ["Title", "Section", "Subsection", "Subsubsection"]
        if key in metadata
    )
    texts.append(f"{context}\n\n{chunk.page_content}")

embeddings = model.encode(
    texts, batch_size=16, normalize_embeddings=True,
    show_progress_bar=True
)
print(f"Generated {len(embeddings)} embeddings")
```

Heading context counts toward the token budget. For code-heavy articles, use a parser that keeps fenced blocks intact.

Chunk comparison allows discovery of shared subtopics even when whole articles differ. The assistant proposed storing both strongest passage overlap and overall article similarity, and gave this prototype:

```python
import numpy as np

def article_similarity(embeddings_a, embeddings_b):
    similarity_matrix = embeddings_a @ embeddings_b.T
    best_matches = similarity_matrix.max(axis=1)
    top_matches = np.sort(best_matches)[-3:]
    return float(top_matches.mean())
```

It assumes normalized embeddings and overweights a few strong matches. Store evidence such as source/target section names and scores, then generate explainable Obsidian links. The final proposed pipeline was Markdown parsing, chunking, CPU embeddings, NumPy/SQLite storage, chunk comparison, article aggregation, links and topic pages.

---

## Turn 4: First Markdown export

**User:** export this chat history as md file

**Assistant:** Created a Markdown export of the conversation to that point, titled `medium_markdown_chat_history.md`, and presented a download. That earlier export was a structured content-preserving account rather than an exact transcript.

---

## Turn 5: spaCy topic and entity extraction

**User:** How can spaCy extract topics and entities from Markdown articles?

**Assistant:** Explained that spaCy can recognize general named entities, noun phrases and custom technical entities, but does **not** provide complete automatic topic discovery out of the box. Recommended combining spaCy, EntityRuler, TF-IDF and Sentence Transformers.

Example distinctions:

| Item | Method |
|---|---|
| Netflix | General NER (`ORG`) |
| Spring Boot | Custom EntityRuler |
| Apache Kafka | Custom EntityRuler |
| Microservices | Concept vocabulary |
| Event-driven architecture | Topic vocabulary |
| Kafka producers | Noun phrase extraction |

Install:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install spacy markdown-it-py
python -m spacy download en_core_web_sm
```

Basic Markdown text extraction and NER:

```python
from pathlib import Path
from markdown_it import MarkdownIt
import spacy

nlp = spacy.load("en_core_web_sm")

def markdown_to_text(markdown):
    parser = MarkdownIt()
    tokens = parser.parse(markdown)
    parts = []
    for token in tokens:
        if token.type == "inline":
            parts.append(token.content)
    return "\n".join(parts)

def extract_entities(path):
    markdown = Path(path).read_text(encoding="utf-8")
    text = markdown_to_text(markdown)
    doc = nlp(text)
    return [
        {"text": entity.text, "label": entity.label_}
        for entity in doc.ents
    ]
```

The simple parser does not fully reconstruct Markdown tables or code blocks.

Custom technical entities:

```python
import spacy

nlp = spacy.load("en_core_web_sm")
ruler = nlp.add_pipe(
    "entity_ruler", before="ner", config={"overwrite_ents": True}
)
patterns = [
    {"label": "TECHNOLOGY", "pattern": "Spring Boot"},
    {"label": "TECHNOLOGY", "pattern": "Apache Kafka"},
    {"label": "TECHNOLOGY", "pattern": "PostgreSQL"},
    {"label": "TECHNOLOGY", "pattern": "Angular"},
    {"label": "TECHNOLOGY", "pattern": "Docker"},
    {"label": "TECHNOLOGY", "pattern": "Kubernetes"},
    {"label": "CONCEPT", "pattern": "Microservices"},
    {"label": "CONCEPT", "pattern": "Event-Driven Architecture"},
    {"label": "CONCEPT", "pattern": "Domain-Driven Design"},
    {"label": "CONCEPT", "pattern": "Clean Architecture"},
]
ruler.add_patterns(patterns)

doc = nlp("Spring Boot integrates with Apache Kafka. ")
for entity in doc.ents:
    print(entity.text, entity.label_)
```

Recommended aliases: `Kafka` → `Apache Kafka`, `DDD` → `Domain-Driven Design`, `K8s` → `Kubernetes`, `Postgres` → `PostgreSQL`.

Candidate noun phrases:

```python
from collections import Counter

def extract_topics(text):
    doc = nlp(text)
    topics = []
    for chunk in doc.noun_chunks:
        topic = " ".join(
            token.lemma_.lower()
            for token in chunk
            if not token.is_stop and not token.is_punct
        ).strip()
        if len(topic) > 3:
            topics.append(topic)
    return Counter(topics).most_common(20)
```

Noun phrases can include generic or unhelpful text; filter with technical vocabulary, frequency, TF-IDF and semantic clustering.

Concept similarity using Jaccard:

```python
def topic_similarity(topics_a, topics_b):
    a, b = set(topics_a), set(topics_b)
    if not a and not b:
        return 0.0
    return len(a & b) / len(a | b)
```

Optional combined score:

```python
def combined_similarity(semantic_score, concept_score):
    return 0.7 * semantic_score + 0.3 * concept_score
```

The weights are heuristic and need validation. Proposed SQLite tables:

```sql
CREATE TABLE articles (
    id INTEGER PRIMARY KEY,
    path TEXT UNIQUE NOT NULL,
    title TEXT
);

CREATE TABLE concepts (
    id INTEGER PRIMARY KEY,
    name TEXT UNIQUE NOT NULL,
    category TEXT
);

CREATE TABLE article_concepts (
    article_id INTEGER,
    concept_id INTEGER,
    frequency INTEGER DEFAULT 1,
    PRIMARY KEY (article_id, concept_id),
    FOREIGN KEY (article_id) REFERENCES articles(id),
    FOREIGN KEY (concept_id) REFERENCES concepts(id)
);
```

Final recommendation: generate structured JSON concepts for each article, then feed them into SQLite, similarity detection and Obsidian links. Keep concept overlap distinct from embedding similarity so connections remain explainable.

---

## Turn 6: Incorporating the Medium article into a final system design

**User:** read through https://medium.com/@saurabhraj042/build-an-agentic-knowledge-graph-from-scratch-no-graph-db-no-extraction-model-074d944a68b3 and from this and current chat history create a final idea how to build the system

**Assistant:** Reviewed [Build an Agentic Knowledge Graph From Scratch: No Graph DB, No Extraction Model](https://medium.com/@saurabhraj042/build-an-agentic-knowledge-graph-from-scratch-no-graph-db-no-extraction-model-074d944a68b3), by Saurabh (published October 31, 2026).

### Central lesson from the article

**Parse, don't extract** when the source already has links, citations, categories or other explicit relationships. The article uses a Wikipedia example, Parquet/DuckDB storage, CSR adjacency arrays, breadth-first path search, BM25 entry-point search, an optional tool-using LLM agent, citations and an evaluation harness. It stresses that an agent should refuse unsupported claims and that graph links alone do not prove a typed factual relationship.

**Key adaptation:** Medium Markdown files may lack explicit links, so parsing alone is insufficient. Use a hybrid of deterministic links, spaCy concepts and CPU embeddings.

### Final recommended stack

| Component | Technology |
|---|---|
| Markdown parsing | Python + markdown-it-py |
| Chunking | Heading-aware, token-limited splitter |
| Entity recognition | spaCy + EntityRuler |
| Topic discovery | TF-IDF + noun phrases |
| Semantic similarity | Sentence Transformers on CPU |
| Metadata and relationships | SQLite + FTS5 |
| Embeddings | NumPy |
| Graph traversal | NetworkX |
| Navigation | Obsidian |
| Optional analytics | DuckDB |
| Optional advanced interpretation | Approved cloud LLM |

No Ollama, Neo4j, ChromaDB or dedicated GPU is required for the core.

### Graph model

Nodes:
- **Article:** ID, title, author, URL, publication date, Markdown path, content hash.
- **Chunk:** ID, article ID, heading path, text, embedding, position.
- **Concept:** normalized technology, method or subject, with aliases.

Edges:
- `HAS_CHUNK`
- `MENTIONS`
- `LINKS_TO`
- `SEMANTICALLY_SIMILAR`
- `SHARES_CONCEPT`
- `RELATED_TO`

Every derived edge must retain source, target, type, score, evidence, extraction method and processing version.

Example:

```json
{
  "source": "article-123",
  "target": "article-456",
  "relationship": "RELATED_TO",
  "evidence": [
    {"type": "SHARED_CONCEPT", "concept": "Apache Kafka"},
    {
      "type": "SEMANTIC_SIMILARITY",
      "source_section": "Kafka Integration",
      "target_section": "Spring Boot Consumers",
      "score": 0.89
    }
  ]
}
```

The score is illustrative.

### Seven-stage pipeline

1. **Ingest:** Read frontmatter, headings, links, code, tags and source URL. Use SHA-256 hashes for incremental updates. Preserve originals.
2. **Parse explicit edges:** Extract Markdown hyperlinks, wiki-links, references and tags first.
3. **Chunk:** Heading-aware chunks around 180–200 tokens with approximately 30-token overlap; preserve title/section context and code blocks.
4. **Extract concepts:** spaCy NER, EntityRuler, noun phrases, normalization and a controlled vocabulary. Treat unknown phrases as candidates pending validation.
5. **Embed:** Use `sentence-transformers/all-MiniLM-L6-v2` on CPU; store chunk embeddings and normalized article-level aggregations.
6. **Discover connections:** Keep explicit links, shared concepts and semantic similarity as separate evidence types; avoid one universal score or threshold.
7. **Export:** Generate Obsidian article links and concept pages without overwriting original article content.

Example concept configuration:

```yaml
concepts:
  - name: Apache Kafka
    category: technology
    aliases: [Kafka]
  - name: Domain-Driven Design
    category: architecture
    aliases: [DDD]
  - name: Kubernetes
    category: technology
    aliases: [K8s]
```

Illustrative relationship rules:

```yaml
relationships:
  related_to:
    minimum_semantic_similarity: 0.75
    minimum_shared_concepts: 1
  similar_to:
    minimum_article_similarity: 0.85
```

These values must be calibrated on labeled article pairs.

### Search and navigation

Use SQLite FTS5 to find articles and concepts, optionally add embedding retrieval, then use NetworkX for path search. Limit paths to about 3–4 hops and avoid generic high-degree concepts as misleading shortcuts. Graph paths are evidence of connections in the corpus, not automatically proof of factual claims.

### Optional agent layer

Do not start with an agent. Later, expose:

```text
search_articles(query)
search_concepts(query)
find_related_articles(article_id)
find_path(source_id, target_id)
get_article_sections(article_id)
get_relationship_evidence(source_id, target_id)
```

An approved LLM can use these tools, with machine-checkable evidence and refusal for unsupported claims. The graph remains usable without AI.

### Proposed tables

```text
articles
chunks
concepts
concept_aliases
chunk_concepts
article_links
chunk_similarities
article_relationships
processing_state
```

### Project layout

```text
medium-knowledge/
├── articles/
├── concepts/
├── src/knowledge/
│   ├── ingestion/
│   │   ├── markdown_parser.py
│   │   └── chunker.py
│   ├── extraction/
│   │   ├── entities.py
│   │   ├── concepts.py
│   │   └── normalization.py
│   ├── embeddings/
│   │   ├── encoder.py
│   │   └── similarity.py
│   ├── graph/
│   │   ├── builder.py
│   │   ├── relationships.py
│   │   └── traversal.py
│   ├── storage/
│   │   └── database.py
│   └── export/
│       └── obsidian.py
├── data/
│   ├── knowledge.db
│   └── embeddings.npy
├── config/
│   ├── concepts.yaml
│   └── settings.yaml
├── tests/
└── pyproject.toml
```

### Roadmap

1. Markdown ingestion, parsing, chunking and SQLite.
2. spaCy concept extraction and normalization.
3. Sentence Transformers similarity and Obsidian export.
4. FTS5 search, graph traversal, evaluation and optional agent.

Evaluate with approximately 50–100 manually labeled article pairs (strongly related / partially related / unrelated), checking precision, recall and evidence. For agentic answering, the referenced article recommends path accuracy, citation precision, refusal correctness and false refusal rate.

### Final recommendation

**Markdown Knowledge Graph**: an offline-first, explainable, incremental, Markdown-native system. Parse explicit connections first, extract normalized concepts with spaCy, discover missing semantic links with CPU embeddings, store evidence-backed edges in SQLite, and browse them in Obsidian. Build the optional agent only after the graph is useful and evaluated.

First milestone: a CLI that reads a Markdown directory and produces (1) a SQLite graph, (2) a ranked evidence-backed related-article list, and (3) Obsidian-compatible concept pages and links.

---

## Turn 7: Full-history export

**User:** export the whole history of this chat to a markdown file

**Assistant:** This document is the requested updated export, covering the conversation through the final system design and this request.

---

## Source

- [Saurabh, *Build an Agentic Knowledge Graph From Scratch: No Graph DB, No Extraction Model*](https://medium.com/@saurabhraj042/build-an-agentic-knowledge-graph-from-scratch-no-graph-db-no-extraction-model-074d944a68b3)

