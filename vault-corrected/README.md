# Medium-Wissensgraph – korrigierter Obsidian-Vault

Dieser Vault wurde am 2026-12-16 aus den Markdown-Artikeln in `articles\` des Projekts `medium-md-knowledge-graph` neu erzeugt (Version `vault-corrected-v1`). Er ersetzt den fehlerhaften Vault `concepts\` nicht, sondern liegt daneben. Die Originaldateien wurden nicht verändert.

**Öffnen:** In Obsidian „Ordner als Vault öffnen“ und `vault-corrected` wählen. Die Graph-Ansicht färbt Artikel und Konzepte unterschiedlich.

## Inhalt

| Ordner/Datei | Inhalt |
|---|---|
| `articles/` | 14 Artikelnotizen, Dateiname wie im Original. YAML-Frontmatter (Titel, Autor, Datum, URL, Lesezeit, Post-ID, Quelle), danach der Originaltext ohne den Stichpunkt-Metadatenblock, danach die erzeugten Abschnitte „Konzepte“ und „Verwandte Artikel“ mit Typ, Score und Belegen. |
| `concepts/` | 130 Konzeptnotizen, je eine pro Konzept, das mindestens ein Artikel erwähnt. Aliase stehen im Frontmatter, Obsidian findet die Notiz auch über sie. |
| `data/graph.json` | Der komplette Graph: Knoten und Kanten mit score, evidence, extraction_method, processing_version. |
| `data/pair-scores.json` | Alle 91 Artikelpaare mit semantischem Score, IDF-gewichteter Konzeptüberlappung und gefeuerten Regeln. |
| `data/generator/` | Die Skripte und das Korpus-Vokabular, mit denen der Vault erzeugt wurde. |

Korpus: 14 Artikel direkt in `articles\`. Der Unterordner `articles\evals\` (Eval-Dateien, README, Paarlisten, Prüfskript) wurde bewusst **nicht** eingelesen.

## Kennzahlen

- Artikel: 14
- Konzepte: 130 (davon 23 aus dem freigegebenen Vokabular `config/concepts.yaml`, 107 aus dem kuratierten Korpus-Vokabular)
- MENTIONS: 282 Kanten
- RELATED_TO: 16 Kanten (16 von 91 Artikelpaaren)
- SHARES_CONCEPT: 39 Kanten (39 von 91 Artikelpaaren)
- SEMANTICALLY_SIMILAR: 21 Kanten (21 von 91 Artikelpaaren)
- LINKS_TO: 0 Kanten (0 von 91 Artikelpaaren)

## Kantentypen

| Typ | Bedeutung | Methode |
|---|---|---|
| MENTIONS | Artikel erwähnt Konzept (nur Fließtext). Score = Anzahl Erwähnungen, Belege = wörtliche Sätze. | `vocabulary_match_longest_first` |
| LINKS_TO | Expliziter Link von einem Artikel auf einen anderen Artikel des Korpus (über die Medium-Post-ID). Selbstlinks zählen nicht. | `explicit_link_post_id` |
| SEMANTICALLY_SIMILAR | Inhaltlich ähnliche Passagen. Score = Mittel der 3 besten Chunk-Paare (Cosinus, all-MiniLM-L6-v2, CPU). Belege = Abschnitt und ähnlichster Satz auf beiden Seiten. | `minilm_chunk_cosine_top3_mean` |
| SHARES_CONCEPT | Gemeinsame spezifische, zentrale Konzepte. Score = IDF-gewichteter Jaccard. Belege = Konzepte mit IDF und je einem Zitat pro Artikel. | `idf_weighted_jaccard_salient_concepts` |
| RELATED_TO | Zusammengefasste thematische Verwandtschaft nach den Regeln unten. Belege = gefeuerte Regel, Konzepte, ähnliche Passagen. | `rule_v1(semantic+idf_concepts+links)` |

## Regeln und Schwellen

- **Fließtext:** Für Konzepte und Ähnlichkeit zählen nur Titel, Überschriften und Fließtext. Ausgeschlossen sind der Metadatenblock, Code (eingezäunt und eingerückt, vor dem Chunking entfernt, daher keine halben Codeblöcke), Bilder, URLs, Medium-Link-Karten, ASCII-Diagramme, Tabellentrennzeilen sowie Werbe- und Autorenblöcke (Abschnitte wie „Want to master Claude Code?“, „Want more like this?“, „Keep Building Your AI Setup“, „Before we start!“, „Sources“/„Reference“ und Zeilen mit Clap-, Follow- oder Subscribe-Aufrufen).
- **Konzepte:** Nur Begriffe aus dem Vokabular (`config/concepts.yaml` plus `data/generator/corpus-vocabulary.yaml`). Abgleich mit Wortgrenzen, längster Treffer zuerst (z. B. zählt „Claude Code“ nicht zusätzlich als „Claude“). Groß-/Kleinschreibung, Bindestrich/Leerzeichen, Plural und Genitiv werden zusammengeführt, Aliase (z. B. „Model Context Protocol“ → MCP) auf den kanonischen Namen abgebildet. Mehrdeutige Alltagswörter (Cursor, Cargo, Metal, Continue, Notion …) zählen nur mit exakter Schreibung.
- **Zentral:** Ein Konzept ist für einen Artikel zentral, wenn es mindestens 2-mal vorkommt oder in Titel/Überschrift steht. Nur zentrale Konzepte zählen für Artikel-Verbindungen.
- **IDF und generische Konzepte:** IDF = ln(N/df) mit N = 14. Konzepte in mehr als 50 % der Artikel gelten als generisch und zählen nicht für SHARES_CONCEPT/RELATED_TO (aktuell: AI, API).
- **SHARES_CONCEPT:** mindestens ein gemeinsames zentrales, nicht generisches Konzept und (IDF-Summe ≥ 1.2 oder mindestens 2 solche Konzepte).
- **SEMANTICALLY_SIMILAR:** Artikel-Score ≥ 0.55 (Chunks ca. 180 Tokens, überschriftenbasiert; Belege nur aus Chunk-Paaren ≥ 0.50).
- **RELATED_TO** entsteht, wenn mindestens eine Regel greift: (1) expliziter Link zwischen den Artikeln, (2) semantischer Score ≥ 0.60, (3) semantischer Score ≥ 0.50 **und** IDF-Summe der gemeinsamen spezifischen Konzepte ≥ 2.5 (etwa zwei spezifische oder ein seltenes und ein weiteres gemeinsames Konzept). Score = 0,6 × semantisch + 0,4 × min(1, IDF-Summe/6), +0,1 bei explizitem Link. Ein einzelnes gemeinsames Konzept wie „AI“ reicht damit nie.
- Die Schwellen wurden aus der Score-Verteilung der 91 Paare gesetzt (semantisch etwa das oberste Fünftel) und nicht auf die Testpaare optimiert. Auf 14 Artikeln sind sie nicht statistisch kalibriert.

## Validierung

- Wikilinks: 1188, alle mit Pfad ab Vault-Wurzel, 0 defekt, 0 mehrdeutig.
- Leere Notizen: 0. Artikel- und Konzeptnotizen ohne eingehenden Link: 0.
- Frontmatter: alle 144 Artikel- und Konzeptnotizen als YAML lesbar (0 Fehler). Titel, Autor, URL, Lesezeit, Post-ID und Quelle stimmen mit dem Metadatenblock überein (0 Abweichungen).
- Artikeltexte: 14 von 14 identisch mit dem Original (ohne Metadatenblock).
- Belegzitate: 992 geprüft, 0 nicht wörtlich im Quelltext, 0 nur im Metadatenblock.
- Konzeptqualität: 0 verdächtige Namen, 0 Dubletten (Schreibung/Bindestrich/Plural), 0 Konzepte ohne Artikel.

## Evaluation und Vergleich mit dem alten Vault

| Kennzahl | alter Vault (`concepts` / knowledge.db) | neu |
|---|---|---|
| Artikelnotizen im Vault | 0 (Links ins Leere) | 14 |
| eingelesene „Artikel“ | 15 (inkl. evals/README.md) | 14 |
| Konzepte | 749 (720 Kandidaten, 79 ohne Erwähnung) | 130 (alle mit Erwähnung) |
| Paare mit RELATED_TO (von 91) | 87 | 16 |
| RELATED_TO = SHARES_CONCEPT | ja (identische Paare) | nein |
| defekte oder mehrdeutige Links | 914 von 914 | 0 |
| Belege mit wörtlichem Zitat | 0 | 992 |
| Connection Validity (auswertbare Paare) | cv-055 FAIL, cv-056 FAIL | cv-055 PASS, cv-056 PASS |
| labeled-pairs.yaml: strongly mit RELATED_TO | 10/10 | 6/10 |
| labeled-pairs.yaml: partially mit RELATED_TO | 4/5 | 2/5 |
| labeled-pairs.yaml: unrelated mit RELATED_TO | 8/9 | 1/9 |
| Precision (nur strongly positiv) | 0.455 | 0.667 |
| Recall | 1.000 | 0.600 |

Von den 81 Paaren in `connection-validity.pairs.jsonl` liegen nur 2 vollständig im Korpus (cv-055 und cv-056, beide unrelated und Hard Negatives: MCP-Artikel gegen Rust-Artikel). Beide sind jetzt **nicht** verbunden. Für Precision und Recall auf diesem Benchmark müssen dessen 112 Artikel eingelesen werden. Die Labels in `labeled-pairs.yaml` sind laut Datei aus den Titeln geraten; die Werte dort sind nur ein grober Hinweis.

## Artikel

- [[articles/10-claude-code-plugins-that-make-ai-powered-coding-better-ddf43bd25f3f|10 Claude Code Plugins That Make AI-Powered Coding Better]] – 18 Konzepte, 3 RELATED_TO
- [[articles/10-free-developer-tools-that-feel-like-paid-software-77f84d3b52ca|10 Free Developer Tools That Feel Like Paid Software]] – 31 Konzepte, 2 RELATED_TO
- [[articles/10-mcp-servers-that-make-me-wonder-what-else-ai-can-do-b7d4b1d3dfcb|10 MCP Servers That Make Me Wonder What Else AI Can Do]] – 18 Konzepte, 1 RELATED_TO
- [[articles/12-wild-mcp-projects-that-show-where-ai-agents-are-heading-next-3d9418be7c2f|12 Wild MCP Projects That Show Where AI Agents Are Heading Next]] – 30 Konzepte, 5 RELATED_TO
- [[articles/15-ai-agents-every-software-engineer-should-build-in-2027-ef8a9aa33c5d|15 AI Agents Every Software Engineer Should Build in 2027]] – 34 Konzepte, 5 RELATED_TO
- [[articles/claude-2-0-5-new-features-you-should-try-a11263ad7453|Claude 2.0: 5 New Features You Should Try]] – 14 Konzepte, 3 RELATED_TO
- [[articles/claude-duet-explained-how-technical-people-should-use-anthropics-new-personal-ai-agent-3bb369ee0271|Claude Duet Explained: How Technical People Should Use Anthropic’s New Personal AI Agent]] – 13 Konzepte, 2 RELATED_TO
- [[articles/claude-prompting-2-0-8-new-rules-for-better-results-b74ca67e8170|Claude Prompting 2.0: 8 New Rules for Better Results]] – 13 Konzepte, 3 RELATED_TO
- [[articles/forget-mcp-freehand-harness-microsoft-10x-better-1e0baf06b929|Forget MCP. Freehand Harness Microsoft 10x Better]] – 15 Konzepte, 1 RELATED_TO
- [[articles/i-replaced-my-paid-ai-coding-tools-with-free-ones-heres-what-actually-held-up-128f044a93a5|I Replaced My Paid AI Coding Tools With Free Ones. Here’s What Actually Held Up]] – 34 Konzepte, 4 RELATED_TO
- [[articles/i-stopped-treating-rust-as-just-another-programming-language-everything-changed-7c8b23191f00|I Stopped Treating Rust as Just Another Programming Language — Everything Changed]] – 10 Konzepte, 0 RELATED_TO
- [[articles/local-llm-batching-as-a-way-past-the-gpu-limits-de4481a1674d|Local LLM Batching as a Way Past the GPU Limits]] – 20 Konzepte, 1 RELATED_TO
- [[articles/top-20-open-source-ai-projects-to-look-in-2027-ff9f1ef3fc09|Top 20 Open-Source AI Projects to look in 2027]] – 24 Konzepte, 2 RELATED_TO
- [[articles/who-owns-the-sky-wins-the-ground-ab7a2eb2b469|Who Owns the Sky Wins the Ground]] – 8 Konzepte, 0 RELATED_TO

## Konzepte nach Kategorie

### architecture

[[concepts/microservices|Microservices]] (1)

### concept

[[concepts/acceptance-criteria|Acceptance Criteria]] (1) · [[concepts/agent-evaluation|Agent Evaluation]] (1) · [[concepts/agent-harness|Agent Harness]] (2) · [[concepts/agent-memory|Agent Memory]] (2) · [[concepts/ai-agents|AI Agents]] (5) · [[concepts/air-power|Air Power]] (1) · [[concepts/air-superiority|Air Superiority]] (1) · [[concepts/autocomplete|Autocomplete]] (2) · [[concepts/batching|Batching]] (1) · [[concepts/battle-of-britain|Battle of Britain]] (1) · [[concepts/browser-automation|Browser Automation]] (2) · [[concepts/code-review|Code Review]] (3) · [[concepts/coding-agent|Coding Agent]] (7) · [[concepts/concurrency|Concurrency]] (2) · [[concepts/context-window|Context Window]] (1) · [[concepts/effort-levels|Effort Levels]] (1) · [[concepts/embeddings|Embeddings]] (3) · [[concepts/error-handling|Error Handling]] (2) · [[concepts/fighter-command|Fighter Command]] (1) · [[concepts/hallucination|Hallucination]] (2) · [[concepts/human-approval|Human Approval]] (4) · [[concepts/kv-cache|KV Cache]] (1) · [[concepts/lanchester-square-law|Lanchester Square Law]] (1) · [[concepts/local-llm|Local LLM]] (4) · [[concepts/luftwaffe|Luftwaffe]] (1) · [[concepts/mcp-server|MCP Server]] (6) · [[concepts/memory-bandwidth|Memory Bandwidth]] (1) · [[concepts/mixture-of-experts|Mixture of Experts]] (1) · [[concepts/multi-agent-system|Multi-Agent System]] (2) · [[concepts/open-source|Open Source]] (6) · [[concepts/ownership-rust|Ownership (Rust)]] (1) · [[concepts/prompt-engineering|Prompt Engineering]] (3) · [[concepts/quantization|Quantization]] (1) · [[concepts/rag|RAG]] (2) · [[concepts/sandbox|Sandbox]] (3) · [[concepts/self-hosting|Self-Hosting]] (2) · [[concepts/simulation|Simulation]] (2) · [[concepts/subagents|Subagents]] (4) · [[concepts/token-budget|Token Budget]] (1) · [[concepts/tool-calling|Tool Calling]] (1) · [[concepts/traits-rust|Traits (Rust)]] (1) · [[concepts/vector-database|Vector Database]] (2) · [[concepts/wargame|Wargame]] (1) · [[concepts/workflow-automation|Workflow Automation]] (2)

### technology

[[concepts/affine|AFFiNE]] (1) · [[concepts/ai|AI]] (11) · [[concepts/aider|Aider]] (1) · [[concepts/anthropic|Anthropic]] (6) · [[concepts/apache-kafka|Apache Kafka]] (1) · [[concepts/api|API]] (8) · [[concepts/apple-silicon|Apple Silicon]] (1) · [[concepts/autogpt|AutoGPT]] (1) · [[concepts/bash|Bash]] (1) · [[concepts/browserbase|Browserbase]] (1) · [[concepts/cadquery|CadQuery]] (1) · [[concepts/cargo|Cargo]] (1) · [[concepts/chrome-devtools|Chrome DevTools]] (1) · [[concepts/claude|Claude]] (5) · [[concepts/claude-apps|Claude Apps]] (1) · [[concepts/claude-code|Claude Code]] (6) · [[concepts/claude-code-plugins|Claude Code Plugins]] (1) · [[concepts/claude-duet|Claude Duet]] (1) · [[concepts/claude-meetings|Claude Meetings]] (1) · [[concepts/claude-opus|Claude Opus]] (4) · [[concepts/claude-projects|Claude Projects]] (2) · [[concepts/claude-md|CLAUDE.md]] (2) · [[concepts/cline|Cline]] (2) · [[concepts/codex|Codex]] (2) · [[concepts/comfyui|ComfyUI]] (1) · [[concepts/context7|Context7]] (1) · [[concepts/continue-tool|Continue (Tool)]] (2) · [[concepts/coolify|Coolify]] (1) · [[concepts/cowork|Cowork]] (1) · [[concepts/cursor|Cursor]] (2) · [[concepts/dify|Dify]] (1) · [[concepts/docker|Docker]] (3) · [[concepts/esp32|ESP32]] (1) · [[concepts/ffmpeg|FFmpeg]] (1) · [[concepts/figma|Figma]] (2) · [[concepts/firecrawl|Firecrawl]] (1) · [[concepts/gemini|Gemini]] (3) · [[concepts/gemini-cli|Gemini CLI]] (2) · [[concepts/github|GitHub]] (7) · [[concepts/github-copilot|GitHub Copilot]] (1) · [[concepts/gpu|GPU]] (3) · [[concepts/hoppscotch|Hoppscotch]] (1) · [[concepts/inkling|Inkling]] (1) · [[concepts/javascript|JavaScript]] (4) · [[concepts/jetbrains|JetBrains]] (2) · [[concepts/kilo-code|Kilo Code]] (1) · [[concepts/langchain|LangChain]] (2) · [[concepts/langgraph|LangGraph]] (2) · [[concepts/linux|Linux]] (4) · [[concepts/llm|LLM]] (4) · [[concepts/mcp|MCP]] (7) · [[concepts/metal|Metal]] (1) · [[concepts/microsoft|Microsoft]] (3) · [[concepts/mongodb|MongoDB]] (1) · [[concepts/n8n|n8n]] (1) · [[concepts/notion|Notion]] (3) · [[concepts/ollama|Ollama]] (3) · [[concepts/openai|OpenAI]] (4) · [[concepts/openclaw|OpenClaw]] (1) · [[concepts/opencode|OpenCode]] (2) · [[concepts/openfoam|OpenFOAM]] (1) · [[concepts/openrouter|OpenRouter]] (2) · [[concepts/playwright|Playwright]] (3) · [[concepts/postgresql|PostgreSQL]] (4) · [[concepts/pydantic|Pydantic]] (1) · [[concepts/python|Python]] (7) · [[concepts/qiskit|Qiskit]] (1) · [[concepts/qwen|Qwen]] (1) · [[concepts/ragflow|RAGFlow]] (1) · [[concepts/reaper|REAPER]] (1) · [[concepts/redis|Redis]] (1) · [[concepts/ros-2|ROS 2]] (1) · [[concepts/rust|Rust]] (5) · [[concepts/scrapling|Scrapling]] (1) · [[concepts/screenpipe|Screenpipe]] (1) · [[concepts/sqlite|SQLite]] (1) · [[concepts/stable-diffusion|Stable Diffusion]] (1) · [[concepts/supabase|Supabase]] (2) · [[concepts/swift|Swift]] (2) · [[concepts/tokio|Tokio]] (1) · [[concepts/typescript|TypeScript]] (2) · [[concepts/umami|Umami]] (1) · [[concepts/unitree-go2|Unitree Go2]] (1) · [[concepts/vs-code|VS Code]] (2) · [[concepts/windsurf|Windsurf]] (1)

## Wie erzeugt

Deterministisch, ohne LLM: Python 3.13, PyYAML, sentence-transformers `all-MiniLM-L6-v2` auf CPU, NumPy. Ablauf: `prep.py` und `core.py` (Parsing, Bereinigung, Vokabularabgleich) → `stage.py` (Erwähnungen, Chunks, Embeddings) → `graph.py` (Kanten und Belege) → `export.py` (Notizen, JSON) → `validate.py` (Prüfungen, Evaluation) → `readme.py` (diese Datei). Der Projektcode in `src\` wurde weder verwendet noch geändert. spaCy wurde nicht eingesetzt; die Kandidatenliste für das Korpus-Vokabular entstand per Eigennamen-Erkennung und wurde von Hand gesichtet.

## Grenzen

- Nur 14 Artikel: IDF-Werte und Schwellen sind grob und sollten bei mehr Artikeln neu bestimmt werden.
- Das Korpus-Vokabular ist kuratiert. Begriffe außerhalb des Vokabulars werden nicht als Konzepte erkannt; eine automatische Kandidatenstufe (spaCy) wie in der Spezifikation fehlt.
- Werbe- und Autorenblöcke werden über Überschriften- und Zeilenmuster erkannt; ungewöhnlich formulierte Blöcke können durchrutschen.
- Kein LINKS_TO im Korpus: Die einzigen Medium-Links auf Korpusartikel sind Selbstlinks.
- Die Datenbank der Spezifikation (`data/knowledge.db`) wurde nicht neu erzeugt; der Graph liegt nur als JSON und als Notizen vor.
