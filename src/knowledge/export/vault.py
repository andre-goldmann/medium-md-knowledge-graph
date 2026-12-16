"""Standalone Obsidian vault writer (export stage).

Writes a self-contained vault under ``paths.vault_dir``:

- ``articles/<stem>.md`` (or ``articles/<folder>/<stem>.md`` when stems collide)
  — one note per article: frontmatter (title, author,
  original URL, reading time, Medium post ID, email digest subject — the
  digest subject is NOT the article source), the original body minus the
  metadata block, the concept mentions with salience and verbatim quotes,
  and every relationship with evidence.
- ``concepts/<slug>.md`` — one page per concept: IDF, generic flag, article
  list with mention counts and quotes.
- ``data/graph.json`` and ``data/pair-scores.json`` — machine-readable graph
  and calibration diagnostics.
- ``README.md`` and ``.obsidian/`` — generated explainer and vault settings.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, replace
from pathlib import Path

from ..ingestion.markdown_parser import parse_article
from ..settings import Settings
from ..storage.database import ArticleRow, list_articles, load_pair_diagnostics
from .loaders import (
    ExportBundle,
    load_concept_article_details,
    load_export_bundle,
    load_related_edges,
)
from .render import _evidence_line, _wiki_link
from .slugs import article_stem
from .validation import ensure_export_paths_safe
from .obsidian import prune_stale_markdown

_RELATIONSHIP_ORDER = ("RELATED_TO", "SHARES_CONCEPT", "SEMANTICALLY_SIMILAR", "LINKS_TO")


def _vault_article_targets(bundle: ExportBundle) -> dict[int, str]:
    """Vault-relative wiki targets; colliding stems keep the source folder."""
    targets: dict[int, str] = {}
    for article_id, target in bundle.article_targets.items():
        if target.startswith("articles/"):
            targets[article_id] = target
        else:
            targets[article_id] = f"articles/{target}"
    return targets


def _prune_vault_article_notes(notes_root: Path, keep_targets: set[str]) -> int:
    """Remove article notes whose vault-relative target is no longer produced."""
    if not notes_root.exists():
        return 0
    vault_dir = notes_root.parent
    removed = 0
    for page in notes_root.rglob("*.md"):
        rel = page.relative_to(vault_dir).with_suffix("").as_posix()
        if rel not in keep_targets:
            page.unlink()
            removed += 1
    return removed


@dataclass
class VaultStats:
    files_written: int = 0
    article_notes: int = 0
    concept_pages: int = 0
    data_files: int = 0


def _yaml_str(value: str) -> str:
    """Quote a string for YAML frontmatter when needed."""
    if value == "" or any(ch in value for ch in ":#[]{}\"'*&!|>%@`"):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return value


def _article_note_frontmatter(article: ArticleRow, processing_version: str) -> list[str]:
    lines = ["---", f"title: {_yaml_str(article.title)}"]
    if article.author:
        lines.append(f"author: {_yaml_str(article.author)}")
    if article.published_at:
        lines.append(f"published: {_yaml_str(article.published_at)}")
    if article.source_url:
        lines.append(f"original_url: {_yaml_str(article.source_url)}")
    if article.reading_time:
        lines.append(f"reading_time: {_yaml_str(article.reading_time)}")
    if article.post_id:
        lines.append(f"medium_post_id: {_yaml_str(article.post_id)}")
    if article.email_digest_subject:
        lines.append(f"email_digest_subject: {_yaml_str(article.email_digest_subject)}")
    lines.append(f"source_file: articles/{article.path}")
    lines.append(f"content_sha256: {article.content_hash}")
    lines.append("type: article")
    lines.append("tags:")
    lines.append("  - medium-article")
    lines.append(f"processing_version: {processing_version}")
    lines.append("---")
    return lines


def _concept_section(mentions: list[dict], concept_slug_by_name: dict[str, str]) -> list[str]:
    lines = ["", "## Concepts", ""]
    if not mentions:
        lines.append("_No vocabulary concepts detected._")
        return lines
    for mention in mentions:
        name = mention["name"]
        slug = concept_slug_by_name.get(name, name)
        flags = []
        if mention["salient"]:
            flags.append("salient")
        elif mention["frequency"] > 0:
            flags.append("passing")
        lines.append(
            f"- [[concepts/{slug}|{name}]] — {mention['frequency']}× "
            f"({'/'.join(flags) if flags else 'mention'})"
        )
        for quote in mention["quotes"][:1]:
            lines.append(f"  - > {quote}")
    return lines


def _related_section(
    article: ArticleRow,
    edges,
    bundle: ExportBundle,
) -> list[str]:
    lines = ["", "## Related articles", ""]
    if not edges:
        lines.append("_No related articles._")
        return lines
    for edge in edges[:50]:
        other_id = edge.target_id if edge.source_id == article.id else edge.source_id
        other = bundle.articles_by_id.get(other_id)
        if other is None:
            continue
        other_link = _wiki_link(other, bundle.article_targets)
        evidence_items = [item for item in edge.evidence if item.get("type") != "GENERIC_CONCEPTS_IGNORED"]
        if not evidence_items:
            lines.append(
                f"- {other_link} — {edge.relationship_type} (score {edge.score:.2f}, "
                f"method `{edge.extraction_method}`)"
            )
            continue
        lines.append(
            f"- {other_link} — {edge.relationship_type} (score {edge.score:.2f}, "
            f"method `{edge.extraction_method}`)"
        )
        for item in evidence_items[:6]:
            lines.append("  " + _evidence_line(edge, item, other_link, bundle.concept_slug_by_name))
    return lines


def load_article_mentions(conn: sqlite3.Connection, article_id: int) -> list[dict]:
    rows = conn.execute(
        """
        SELECT c.name AS name, ac.frequency, ac.in_heading, ac.salient, ac.quotes
        FROM article_concepts ac
        JOIN concepts c ON c.id = ac.concept_id
        WHERE ac.article_id = :aid AND c.status = 'approved'
        ORDER BY ac.salient DESC, ac.frequency DESC, c.name
        """,
        {"aid": article_id},
    ).fetchall()
    return [
        {
            "name": row["name"],
            "frequency": int(row["frequency"] or 1),
            "in_heading": bool(row["in_heading"]),
            "salient": bool(row["salient"]),
            "quotes": tuple(json.loads(row["quotes"] or "[]")),
        }
        for row in rows
    ]


def write_article_notes(
    conn: sqlite3.Connection,
    vault_dir: Path,
    settings: Settings,
    bundle: ExportBundle,
    processing_version: str,
) -> int:
    articles_dir = Path(settings.paths.articles_dir)
    notes_dir = vault_dir / "articles"
    notes_dir.mkdir(parents=True, exist_ok=True)
    keep_targets = set(bundle.article_targets.values())
    _prune_vault_article_notes(notes_dir, keep_targets)
    count = 0
    for article in bundle.articles_by_id.values():
        source = articles_dir / article.path
        target = bundle.article_targets.get(article.id, f"articles/{article_stem(article.path)}")
        note_path = vault_dir / f"{target}.md"
        note_path.parent.mkdir(parents=True, exist_ok=True)
        if source.exists():
            parsed = parse_article(article.path, source.read_text(encoding="utf-8"))
            body = parsed.body.rstrip()
        else:
            body = f"(source file articles/{article.path} is no longer present)"
        lines = _article_note_frontmatter(article, processing_version)
        lines.append("")
        lines.append(body)
        lines.extend(_concept_section(load_article_mentions(conn, article.id), bundle.concept_slug_by_name))
        edges = load_related_edges(conn, article.id)
        related = [edge for edge in edges if edge.relationship_type in _RELATIONSHIP_ORDER]
        lines.extend(_related_section(article, related, bundle))
        lines.append("")
        note_path.write_text("\n".join(lines), encoding="utf-8")
        count += 1
    return count


def write_vault_concept_pages(
    conn: sqlite3.Connection,
    vault_dir: Path,
    bundle: ExportBundle,
    processing_version: str,
    total_articles: int,
) -> int:
    concepts_dir = vault_dir / "concepts"
    concepts_dir.mkdir(parents=True, exist_ok=True)
    prune_stale_markdown(concepts_dir, set(bundle.concept_files.values()))
    details_by_id: dict[int, tuple] = {}
    rows = conn.execute(
        """
        SELECT concept_id, COUNT(*) AS df, SUM(frequency) AS total
        FROM article_concepts
        WHERE method != 'frontmatter_tag'
        GROUP BY concept_id
        """
    ).fetchall()
    df_by_concept = {int(row["concept_id"]): int(row["df"]) for row in rows}
    count = 0
    import math

    for concept_id, filename in bundle.concept_files.items():
        page_data = conn.execute(
            """
            SELECT c.name, c.category,
                   (SELECT group_concat(a.alias, '; ') FROM concept_aliases a
                     WHERE a.concept_id = c.id) AS aliases
            FROM concepts c WHERE c.id = ?
            """,
            (concept_id,),
        ).fetchone()
        if page_data is None:
            continue
        name = page_data["name"]
        df = df_by_concept.get(concept_id, 0)
        idf = math.log(total_articles / df) if df else 0.0
        generic = total_articles > 0 and df / total_articles > 0.5
        details = details_by_id.get(concept_id) or load_concept_article_details(conn, concept_id)
        lines = [
            "---",
            f"title: {_yaml_str(name)}",
            "type: concept",
            f"category: {_yaml_str(page_data['category'])}",
            f"article_count: {len(details)}",
            f"idf: {idf:.4f}",
            f"generic: {'true' if generic else 'false'}",
            f"processing_version: {processing_version}",
            "---",
            "",
            f"# {name}",
            "",
            f"- Document frequency: {df} of {total_articles} articles"
            + (" — generic concept, does not drive edges" if generic else ""),
            f"- IDF weight: {idf:.4f}",
        ]
        if details:
            lines.append("")
            lines.append("## Articles (MENTIONS)")
            for detail in details:
                target = bundle.article_targets.get(detail.id, f"articles/{article_stem(detail.path)}")
                salient_flag = "salient" if detail.salient else "passing"
                heading_flag = ", in heading" if detail.in_heading else ""
                lines.append(
                    f"- [[{target}|{detail.title}]] — {detail.frequency}× ({salient_flag}{heading_flag})"
                )
                for quote in detail.quotes:
                    lines.append(f"  - > {quote}")
        lines.append("")
        (concepts_dir / f"{filename}.md").write_text("\n".join(lines), encoding="utf-8")
        count += 1
    return count


def write_vault_data(
    conn: sqlite3.Connection,
    vault_dir: Path,
    bundle: ExportBundle,
    settings: Settings,
    processing_version: str,
) -> int:
    data_dir = vault_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)

    def concept_slug(name: str) -> str:
        return bundle.concept_slug_by_name.get(name, name)

    nodes = []
    for article in bundle.articles_by_id.values():
        node_id = article.post_id or f"path:{article.path}"
        nodes.append(
            {
                "id": node_id,
                "type": "article",
                "path": f"articles/{article.path}",
                "title": article.title,
                "post_id": article.post_id,
            }
        )
    slug_to_name: dict[str, str] = {}
    for name, slug in bundle.concept_slug_by_name.items():
        slug_to_name[slug] = name
    for slug, name in slug_to_name.items():
        nodes.append({"id": f"concept:{slug}", "type": "concept", "path": f"concepts/{slug}", "title": name})

    edges = []
    slug_by_article_id = {
        article_id: bundle.article_targets.get(
            article_id, f"articles/{article_stem(article.path)}"
        )
        for article_id, article in bundle.articles_by_id.items()
    }
    article_node_ids = {
        article_id: (article.post_id or f"path:{article.path}")
        for article_id, article in bundle.articles_by_id.items()
    }
    rows = conn.execute("SELECT * FROM article_relationships").fetchall()
    for row in rows:
        edges.append(
            {
                "source": article_node_ids.get(int(row["source_id"]), int(row["source_id"])),
                "target": article_node_ids.get(int(row["target_id"]), int(row["target_id"])),
                "source_path": slug_by_article_id.get(int(row["source_id"]), ""),
                "target_path": slug_by_article_id.get(int(row["target_id"]), ""),
                "type": row["relationship_type"],
                "score": row["score"],
                "method": row["extraction_method"],
                "evidence": json.loads(row["evidence"]),
            }
        )

    graph = {
        "version": processing_version,
        "settings": {
            "related_to": {
                "minimum_semantic_similarity": settings.relationships.related_to.minimum_semantic_similarity,
                "overlap_rule": {
                    "minimum_semantic_similarity": settings.relationships.related_to.overlap_rule.minimum_semantic_similarity,
                    "minimum_idf_sum": settings.relationships.related_to.overlap_rule.minimum_idf_sum,
                },
                "multi_concept_rule": {
                    "minimum_semantic_similarity": settings.relationships.related_to.multi_concept_rule.minimum_semantic_similarity,
                    "minimum_shared_concepts": settings.relationships.related_to.multi_concept_rule.minimum_shared_concepts,
                    "minimum_idf_sum": settings.relationships.related_to.multi_concept_rule.minimum_idf_sum,
                },
            },
            "shares_concept": {
                "minimum_idf_sum": settings.relationships.shares_concept.minimum_idf_sum,
                "minimum_specific_concepts": settings.relationships.shares_concept.minimum_specific_concepts,
            },
            "similar_to": {
                "minimum_article_similarity": settings.relationships.similar_to.minimum_article_similarity,
            },
        },
        "nodes": nodes,
        "edges": edges,
    }
    (data_dir / "graph.json").write_text(json.dumps(graph, indent=2), encoding="utf-8")

    diagnostics = []
    for diag in load_pair_diagnostics(conn):
        diagnostics.append(
            {
                "a": diag["source_path"],
                "b": diag["target_path"],
                "semantic": diag["semantic_score"],
                "idf_weighted_jaccard": diag["idf_weighted_jaccard"],
                "specific_shared": diag["specific_shared"],
                "generic_shared": diag["generic_shared"],
                "specific_idf_sum": diag["specific_idf_sum"],
                "fired_rules": diag["fired_rules"],
            }
        )
    (data_dir / "pair-scores.json").write_text(json.dumps(diagnostics, indent=2), encoding="utf-8")
    return 2


def write_vault_readme(
    vault_dir: Path,
    bundle: ExportBundle,
    settings: Settings,
    processing_version: str,
) -> Path:
    related_settings = settings.relationships.related_to
    lines = [
        "# Medium Knowledge Vault",
        "",
        f"Processing version: `{processing_version}`.",
        "",
        "Standalone, offline-generated Obsidian vault. All wiki-links are",
        "path-qualified and resolvable; all quotes are verbatim article text.",
        "",
        "## Content",
        "",
        f"- `articles/` — {len(bundle.articles_by_id)} article notes with concepts and evidence",
        f"- `concepts/` — {len(bundle.concept_files)} concept pages with IDF and quotes",
        "- `data/graph.json` — the full graph with evidence",
        "- `data/pair-scores.json` — per-pair calibration diagnostics",
        "",
        "## Relationship rules (RELATED_TO)",
        "",
        f"- explicit link between articles",
        f"- semantic similarity ≥ {related_settings.minimum_semantic_similarity}",
        f"- semantic ≥ {related_settings.overlap_rule.minimum_semantic_similarity} and specific IDF sum ≥ "
        f"{related_settings.overlap_rule.minimum_idf_sum}",
        f"- semantic ≥ {related_settings.multi_concept_rule.minimum_semantic_similarity}, "
        f"≥ {related_settings.multi_concept_rule.minimum_shared_concepts} specific shared concepts, "
        f"IDF sum ≥ {related_settings.multi_concept_rule.minimum_idf_sum}",
        "",
        "Generic concepts (document frequency > 50%) never drive edges.",
        "",
        "Regenerate with `knowledge run` (full pipeline) or `knowledge export`.",
        "",
    ]
    readme_path = vault_dir / "README.md"
    readme_path.write_text("\n".join(lines), encoding="utf-8")
    return readme_path


def write_vault_obsidian_config(vault_dir: Path) -> int:
    obsidian_dir = vault_dir / ".obsidian"
    obsidian_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "app.json": {"alwaysUpdateLinks": True, "newLinkFormat": "shortest", "showLineNumber": True},
        "core-plugins.json": [
            "file-explorer",
            "global-search",
            "switcher",
            "graph",
            "backlink",
            "outgoing-link",
            "tag-pane",
            "page-preview",
            "note-composer",
            "command-palette",
            "outline",
            "word-count",
            "file-recovery",
        ],
        "graph.json": {
            "colorGroups": [
                {"query": "path:articles", "color": {"a": 1, "rgb": 6176120}},
                {"query": "path:concepts", "color": {"a": 1, "rgb": 16182432}},
            ],
            "showAttachments": False,
        },
        "appearance.json": {"accentColor": ""},
    }
    for filename, payload in files.items():
        (obsidian_dir / filename).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return len(files)


def write_vault(conn: sqlite3.Connection, settings: Settings) -> VaultStats:
    """Write the standalone Obsidian vault from the stored graph."""
    vault_dir = Path(settings.paths.vault_dir)
    ensure_export_paths_safe(Path(settings.paths.articles_dir), vault_dir)
    processing_version = settings.pipeline.processing_version
    bundle = load_export_bundle(conn)
    bundle = replace(bundle, article_targets=_vault_article_targets(bundle))
    stats = VaultStats()
    stats.article_notes = write_article_notes(conn, vault_dir, settings, bundle, processing_version)
    total_articles = len(bundle.articles_by_id)
    stats.concept_pages = write_vault_concept_pages(
        conn, vault_dir, bundle, processing_version, total_articles
    )
    stats.data_files = write_vault_data(conn, vault_dir, bundle, settings, processing_version)
    write_vault_readme(vault_dir, bundle, settings, processing_version)
    stats.files_written = stats.article_notes + stats.concept_pages + stats.data_files + 1
    stats.files_written += write_vault_obsidian_config(vault_dir)
    return stats
