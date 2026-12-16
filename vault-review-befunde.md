# Review: Obsidian-Vault `concepts`

- Geprüft am: 16.12.2026
- Vault: `C:\Users\andre\workspace\medium-md-knowledge-graph\concepts`
- Maßgebliche Spezifikation: `SPECIFICATION.md` im Projektordner (erweiterte Fassung der Spezifikation unter `C:\Users\andre\workspace\medium\spec`)
- Hinweis: `local-medium-analyzer-spec.md` im Projektordner beschreibt ein anderes Projekt (lokaler Ideen-Analysator) und wurde nicht als Maßstab verwendet.
- Die Prüfung war rein lesend. Am Vault und an den übrigen Projektdateien wurde nichts geändert.

## Urteil

**Nicht korrekt.** Der Ordner `concepts` lässt sich technisch als Obsidian-Vault öffnen, taugt aber als Wissensgraph nicht. Im Vault selbst gibt es keine Artikelnotizen, deshalb laufen dort alle Links ins Leere. Der zugrunde liegende Graph verbindet fast jedes Artikelpaar miteinander.

## 1. Struktur

- `concepts\.obsidian` ist vorhanden, die Graph-Ansicht ist aktiviert. Der Ordner lässt sich also als Vault öffnen.
- Keine der Notizen hat YAML-Frontmatter, Tags oder Einbettungen.
- Eine Konzeptseite besteht aus einer H1-Überschrift, Stichpunkten „Category / Status / Aliases“ und dem Abschnitt „## Articles“ mit Links `[[artikel-stem|…]]`.
- Alle 749 Konzeptseiten stimmen mit der Datenbank überein (Artikelliste, Aliase, Kategorie, Status).

## 2. Vollständigkeit

- Der Vault enthält 753 `.md`-Dateien: 749 Konzeptseiten (alle Konzepte aus der Datenbank) plus 4 leere Dateien mit Artikelnamen.
- Die Datenbank enthält 15 „Artikel“: 14 echte Artikel und `articles\evals\README.md`, die als Artikel eingelesen wurde, weil der Scan auch Unterordner erfasst. Die 14 echten Artikel sind byte-gleich mit der Bibliothek. Gegenüber den 5.635 Artikeln der Bibliothek ist das nur ein kleiner Ausschnitt.
- Die 4 leeren Dateien:
  - `10-claude-code-plugins-that-make-ai-powered-coding-better-ddf43bd25f3f.md`
  - `10-mcp-servers-that-make-me-wonder-what-else-ai-can-do-b7d4b1d3dfcb.md`
  - `claude-prompting-2-0-8-new-rules-for-better-results-b74ca67e8170.md`
  - `i-replaced-my-paid-ai-coding-tools-with-free-ones-heres-what-actually-held-up-128f044a93a5.md`
- Diese 4 Dateien wurden am 16.12. zwischen 07:54 und 07:57 angelegt, die Konzeptseiten dagegen zwischen 07:52 und 07:53. Vermutlich hat Obsidian sie erzeugt, als jemand auf nicht auflösbare Links geklickt hat (Vermutung).
- 79 Konzeptseiten sagen „No articles mention this concept yet.“ Das sind 73 Kandidaten und 6 freigegebene Konzepte (Angular, Kubernetes, Spring Boot, Clean Architecture, DDD, EDA).

## 3. Inhaltliche Treue und Konzeptqualität

### Metadaten nicht gelesen

Die Artikel haben einen Stichpunkt-Metadatenblock statt YAML-Frontmatter, der Parser liest aber nur YAML-Frontmatter. Deshalb steht in der Datenbank der Dateiname als Titel, Autor und Datum sind leer, und die Metadaten landen im ersten Chunk und werden nach Konzepten durchsucht.

### Müllkonzepte

- **Aus den Metadaten:** z. B. `05:10:00` (Uhrzeit aus der Zeile „Quelle (E-Mail)“), `UTC`, `E-Mail`, `Medium-Post-ID`, `Quelle`, `Lesezeit`. 21 Konzepte kommen ausschließlich in Metadaten-Chunks vor.
- **Aus `evals\README.md`:** 76 Konzepte kommen nur aus dieser README, darunter deutsche Formulierungen, Tabellenreste und Dateinamen auf `.evals.jsonl`. Die README liefert die meisten Konzepte aller „Artikel“.
- **Code-Fragmente:** z. B. `} fn main`, `; } struct book { title`. 119 Chunks enthalten Code-Zäune. Wird ein Codeblock über zwei Chunks geteilt, bleibt der Rest ohne Zaun.
- **Artikel oder Pronomen am Anfang:** 118 Namen, z. B. `a-model`, `a-cost`, `a-manager`, `the-model`, `it`, `you`. Ursache im Code: Der Extraktor für Kandidaten entfernt Stoppwörter bei spaCy-Noun-Chunks nicht, nur der Regex-Fallback tut das.

### Dubletten

- 39 Gruppen unterscheiden sich nur in Groß-/Kleinschreibung oder Bindestrich, z. B. `Claude Code` / `claude code`, `VS Code` / `vs code`, `ai-agents` / `ai-agents-2`.
- Dazu kommen 4 Pluralpaare und 14 Formen mit Genitiv-’s.
- `Model Context Protocol` und `Claude AI` sind Aliase, liegen aber als eigene Konzeptzeilen ohne Erwähnungen vor.

Von 749 Konzepten sind 720 Kandidaten und nur 29 freigegeben.

## 4. Links

- Im Vault `concepts` gibt es 914 Wikilinks auf 15 Ziele (14 Artikel und README). Keiner davon führt zu einer echten Notiz: 664 zeigen auf fehlende Artikelnotizen, 250 auf die 4 leeren Dateien.
- Es gibt keine Selbstlinks. 79 Notizen sind isoliert, und 728 Konzeptnotizen werden von keiner Notiz verlinkt.
- Die README des Projekts sagt: „Open the repo folder as a vault“. Öffnet man den Projektordner als Vault, sind alle 914 Links dem Namen nach auflösbar, aber alle 914 sind mehrdeutig: Der Artikel-Stem ist gleich dem Stem des Related-Reports in `export\related`, 4 kollidieren zusätzlich mit den leeren Dateien, und `README` hat 4 Kandidaten. Von den 1.668 Links in `export\related` sind 922 mehrdeutig.

## 5. Graph gegen die Spezifikation

- **Kantentypen in der Datenbank:** 101 `RELATED_TO`, 101 `SHARES_CONCEPT`, 14 `SEMANTICALLY_SIMILAR`, 0 `LINKS_TO`. `MENTIONS` steckt in der Tabelle `chunk_concepts`.
- **Evidenzfelder:** Alle 216 Kanten haben score, evidence, extraction_method und processing_version.
- **Dichte:** Von den 91 möglichen Paaren aus echten Artikeln haben 87 eine Kante.
- **`RELATED_TO` ≈ `SHARES_CONCEPT`:** Beide Kantentypen verbinden genau dieselben 101 Paare. Laut `relationships.py` entsteht `RELATED_TO` schon bei einem gemeinsamen freigegebenen Konzept. Das Konzept „AI“ steht in 91 der 101 Kanten, und 10 Kanten beruhen nur auf „AI“.
- **Keine `LINKS_TO`:** Plausibel für diesen Ausschnitt, denn die beiden Medium-Links, deren Ziel im Korpus liegt, verweisen jeweils auf den eigenen Artikel.
- **Darstellung:** Weder der Vault noch `export\related` nennt die Kantentypen. Die Related-Reports sind nach Evidenzart gegliedert („Shared concepts“, „Similar passages“) und zeigen nur die Top 10. Sie sind durchweg Teilmengen der `RELATED_TO`-Kanten in der Datenbank. Die README-„Artikel“ erscheint dort als verwandter Artikel.
- **Belege maschinell geprüft:** 260 von 260 Abschnittsverweisen zeigen auf echte Überschriften, und 876 von 876 Konzept-Belegen sind durch Erwähnungen in beiden Artikeln gedeckt. Wörtliche Zitate enthalten die Belege nicht, nur Konzeptnamen und Überschriften.

### Stichprobe von 20 Beziehungen

Inhaltlich richtig sind z. B.:

- die beiden MCP-Artikel
- die beiden Artikel über kostenlose Entwicklertools
- die beiden Claude-Artikel

Falsch oder schwach sind:

- Verbindungen zum Artikel „Who owns the sky“: Dieser Artikel nennt „AI“ und „Rust“ nur in der Autorenzeile am Ende.
- README und Rust-Artikel (Score 0,62): Die README nennt „Rust“ nur in ihrer Artikeltabelle und „Python“ nur im ```python-Zaun.
- `cv-055` und `cv-056` (je ein MCP-Artikel und der Rust-Artikel): verbunden über API, Python, JavaScript und Rust.
- Bei den beiden Claude-Artikeln ist der stärkste ähnliche Abschnitt bei beiden der Werbeblock „Want to master Claude Code?“.

## 6. Connection-Validity-Eval (81 Paare)

- Die Kanten lassen sich aus der Datenbank auslesen. Auswertbar sind aber nur 2 der 81 Paare, weil von den 112 Artikeln der Paare nur 4 im Projekt liegen. 9 weitere Paare haben einen eingelesenen Artikel, 70 gar keinen.
- Die Projektkopie `articles\evals\connection-validity.pairs.jsonl` weicht bei `cv-055` von der Fassung unter `C:\Users\andre\workspace\medium\evals\graph` ab: 9 statt 8 Hard Negatives.
- Der projekt-eigene Verifier meldet für beide Fassungen „FAIL (0/81)“. 79 Paare scheitern mit „article not ingested“. Die zwei auswertbaren Paare, `cv-055` und `cv-056`, sind beide `unrelated`, und beide tragen `RELATED_TO` und `SHARES_CONCEPT`.
- **Precision und Recall:** Für die 81 Paare lässt sich kein sinnvoller Wert berechnen, weil kein einziges `strongly_related`-Paar vollständig eingelesen ist. Auf den 2 auswertbaren Paaren liegt die Precision bei 0 von 2.

### Ergänzend, nur mit Vorbehalt

Das Projekt hat eine eigene Datei `articles\evals\labeled-pairs.yaml` mit 24 Paaren, deren Labels laut Datei aus den Titeln abgeleitet sind. Nimmt man das Vorhandensein von `RELATED_TO` als Vorhersage:

| Label | Paare mit `RELATED_TO` |
|---|---|
| `strongly_related` | 10 von 10 |
| `partially_related` | 4 von 5 |
| `unrelated` | 8 von 9 |

Das ergibt Precision 10/22 = 0,455 und Recall 10/10 = 1,0. Zählt man nur `RELATED_TO` mit Score ≥ 0,5, steigt die Precision auf 0,714 bei Recall 1,0.

## 7. Obsidian-Eigenheiten

- Die Dateien sind UTF-8 ohne BOM und mit LF-Zeilenenden. 34 Dateien enthalten Nicht-ASCII-Zeichen.
- Keine Dateinamen mit ungültigen Zeichen, keine reservierten Namen, keine Dubletten, die sich nur in der Groß-/Kleinschreibung unterscheiden.
- Der längste Dateiname hat 108 Zeichen, der längste volle Pfad etwa 168. Pfadlängen sind also kein Problem.
- Die Graph-Ansicht wird durch die unauflösbaren Artikelknoten, die 79 leeren Konzeptseiten und die Müllkonzepte unübersichtlich.

## Empfehlungen nach Priorität

1. Den Vault-Umfang festlegen: entweder den Projektordner als Vault öffnen oder Artikelnotizen erzeugen. Links sollten mit Pfad geschrieben werden, z. B. `[[articles/<stem>]]`, damit sie eindeutig sind. Die 4 leeren Dateien entfernen.
2. `articles\evals` vom Einlesen ausschließen, oder die Evals außerhalb von `articles\` ablegen, und danach neu aufbauen.
3. Den Metadatenblock der Medium-Dateien parsen, damit Titel, Autor und Datum stimmen und die Metadaten nicht als Text ausgewertet werden.
4. Die Konzeptfilter verschärfen: Artikel und Pronomen am Anfang entfernen, Groß-/Kleinschreibung zusammenführen, Code-Fragmente und Tabellenreste ausschließen, Kandidaten ohne Erwähnungen nicht exportieren.
5. `RELATED_TO` von `SHARES_CONCEPT` entkoppeln: sehr häufige Konzepte wie „AI“ abwerten und eine Mindestschwelle für den Score einführen. Autorenzeilen und Werbeblöcke herausfiltern.
6. Die Artikel des Benchmarks einlesen, also die 112 Artikel der 81 Paare, und dann die Connection Validity messen. Vorher klären, welche Fassung der Paare gilt.
