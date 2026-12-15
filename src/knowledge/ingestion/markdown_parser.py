"""Markdown frontmatter, AST, and explicit link parsing (pipeline stages 1-2).

Stage 1 parses YAML frontmatter and the Markdown AST (headings, paragraphs,
links, fenced code blocks). Stage 2 extracts explicit edges: internal Markdown
links, Obsidian wiki-links, external URLs, and frontmatter tags, resolving
internal references to other articles where possible.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from typing import Iterable, Sequence
from urllib.parse import unquote

import yaml
from markdown_it import MarkdownIt

FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)
WIKI_LINK_RE = re.compile(r"\[\[([^\[\]|#]+)(?:#[^\[\]|]*)?(?:\|([^\[\]]*))?\]\]")
EXTERNAL_PREFIXES = ("http://", "https://", "mailto://", "mailto:")

MARKDOWN_LINK_TYPE = "markdown_link"
WIKI_LINK_TYPE = "wiki_link"
EXTERNAL_URL_TYPE = "external_url"
FRONTMATTER_TAG_TYPE = "frontmatter_tag"

_MD_PARSER = MarkdownIt("commonmark")


@dataclass(frozen=True)
class Frontmatter:
    title: str = ""
    author: str = ""
    source_url: str = ""
    published_at: str = ""
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class Block:
    """A linear block of the parsed document."""

    kind: str  # "heading" | "paragraph" | "fence"
    level: int  # heading level (1-6), 0 for non-headings
    text: str


@dataclass(frozen=True)
class Section:
    """A heading-bounded section of the document."""

    heading_path: str
    text: str


@dataclass(frozen=True)
class LinkRef:
    """An explicit reference parsed from a source article."""

    link_type: str
    target: str
    label: str
    source_heading_path: str
    resolved: bool = False
    target_article_path: str | None = None


@dataclass(frozen=True)
class ParsedArticle:
    rel_path: str
    frontmatter: Frontmatter
    title: str
    body: str
    blocks: list[Block]
    sections: list[Section]
    links: list[LinkRef] = field(default_factory=list)


def _coerce_tags(raw: object) -> tuple[str, ...]:
    if raw is None:
        return ()
    if isinstance(raw, str):
        parts = raw.split(",")
    elif isinstance(raw, (list, tuple)):
        parts = []
        for item in raw:
            if isinstance(item, (list, tuple)):
                parts.extend(str(part) for part in item)
            else:
                parts.append(str(item))
    else:
        return ()
    return tuple(tag.strip() for tag in parts if tag.strip())


def parse_frontmatter(text: str) -> tuple[Frontmatter, str]:
    """Split leading YAML frontmatter from the document body."""
    match = FRONTMATTER_RE.match(text)
    if not match:
        return Frontmatter(), text
    body = text[match.end():]
    try:
        data = yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    frontmatter = Frontmatter(
        title=str(data.get("title") or "").strip(),
        author=str(data.get("author") or "").strip(),
        source_url=str(data.get("source_url") or data.get("source") or "").strip(),
        published_at=str(data.get("published_at") or data.get("date") or "").strip(),
        tags=_coerce_tags(data.get("tags")),
    )
    return frontmatter, body


def parse_blocks(body: str) -> list[Block]:
    """Parse the Markdown body into a linear list of blocks."""
    tokens = _MD_PARSER.parse(body)
    blocks: list[Block] = []
    pending_heading_level = 0
    for token in tokens:
        if token.type == "heading_open":
            pending_heading_level = int(token.tag[1:])
        elif token.type == "inline":
            if pending_heading_level:
                blocks.append(Block("heading", pending_heading_level, token.content.strip()))
                pending_heading_level = 0
            else:
                blocks.append(Block("paragraph", 0, token.content))
        elif token.type == "fence":
            info = token.info.strip()
            opening = f"```{info}\n" if info else "```\n"
            blocks.append(Block("fence", 0, f"{opening}{token.content}```"))
    return blocks


def _children_text(children: Iterable) -> str:
    parts = []
    for child in children:
        if child.type in ("text", "code_inline", "html_inline"):
            parts.append(child.content)
        elif child.type == "softbreak":
            parts.append(" ")
    return "".join(parts)


def _iter_paragraph_blocks(
    blocks: Sequence[Block],
) -> Iterable[tuple[str, Block]]:
    heading_path = ""
    for block in blocks:
        if block.kind == "heading":
            heading_path = block.text
            continue
        if block.kind != "paragraph":
            continue
        yield heading_path, block


def _prose_without_inline_code(children: Iterable) -> str:
    parts: list[str] = []
    for child in children:
        if child.type == "text":
            parts.append(child.content)
        elif child.type == "softbreak":
            parts.append(" ")
    return "".join(parts)


def _links_from_inline_children(
    children: Iterable, heading_path: str, links: list[tuple[str, str, str]]
) -> None:
    pending_target: str | None = None
    pending_label: list[str] = []
    for child in children:
        if child.type == "link_open":
            pending_target = child.attrGet("href")
            pending_label = []
        elif child.type == "link_close":
            if pending_target is not None:
                links.append((pending_target, "".join(pending_label).strip(), heading_path))
            pending_target = None
        elif pending_target is not None:
            pending_label.append(_children_text([child]))


def extract_markdown_links(blocks: Sequence[Block], *, document_body: str) -> list[tuple[str, str, str]]:
    """Extract Markdown hyperlinks from the document AST (reference definitions preserved)."""
    links: list[tuple[str, str, str]] = []
    heading_path = ""
    pending_level = 0
    for token in _MD_PARSER.parse(document_body):
        if token.type == "heading_open":
            pending_level = int(token.tag[1:])
        elif token.type == "inline":
            if pending_level:
                heading_path = token.content.strip()
                pending_level = 0
                continue
            if token.children:
                _links_from_inline_children(token.children, heading_path, links)
    return links


def extract_wiki_links(blocks: Sequence[Block]) -> list[tuple[str, str, str]]:
    """Return wiki-links from prose inline tokens (not inline code)."""
    links: list[tuple[str, str, str]] = []
    for heading_path, block in _iter_paragraph_blocks(blocks):
        for token in _MD_PARSER.parse(block.text):
            if token.type != "inline" or not token.children:
                continue
            prose = _prose_without_inline_code(token.children)
            for match in WIKI_LINK_RE.finditer(prose):
                target = match.group(1).strip()
                label = match.group(2).strip() if match.group(2) else target
                links.append((target, label, heading_path))
    return links


def build_sections(blocks: Sequence[Block], title: str) -> list[Section]:
    """Group blocks into heading-bounded sections with full heading paths.

    The article title forms the root of every heading path. A leading H1 that
    repeats the title does not duplicate itself in the path.
    """
    root = (title or "Untitled").strip()
    sections: list[Section] = []
    heading_stack: list[tuple[int, str]] = []  # (level, text) ancestors, title excluded
    current_lines: list[str] = []
    seen_first_heading = False

    def flush() -> None:
        text = "\n\n".join(line for line in current_lines if line.strip())
        if text.strip():
            path = " > ".join([root, *(text for _, text in heading_stack)])
            sections.append(Section(heading_path=path, text=text))

    for block in blocks:
        if block.kind == "heading":
            flush()
            current_lines = []
            text = block.text.strip()
            if not seen_first_heading and text.lower() == root.lower():
                seen_first_heading = True
                continue
            seen_first_heading = True
            level = min(block.level, 4)
            heading_stack = [entry for entry in heading_stack if entry[0] < level]
            heading_stack.append((level, text))
            continue
        if block.text.strip():
            current_lines.append(block.text)
    flush()
    return sections


def _unique_stem_matches(stem: str, article_paths: Sequence[str]) -> list[str]:
    stem = stem.lower()
    matches = []
    for path in article_paths:
        base = posixpath.basename(path)
        if base.lower().endswith(".md"):
            base = base[:-3]
        if base.lower() == stem:
            matches.append(path)
    return matches


def resolve_internal_target(
    raw_target: str,
    article_paths: Sequence[str],
    *,
    source_path: str | None = None,
) -> str | None:
    """Resolve an internal reference to a known article relative path."""
    if not raw_target:
        return None
    if raw_target.lower().startswith(EXTERNAL_PREFIXES) or raw_target.startswith("#"):
        return None
    target = unquote(raw_target.split("#", 1)[0].strip())
    if not target:
        return None
    if source_path and not target.startswith("/") and "://" not in target.lower():
        base_dir = posixpath.dirname(source_path)
        if base_dir and base_dir != ".":
            target = posixpath.normpath(posixpath.join(base_dir, target))
    normalized = posixpath.normpath(target)
    candidates = [normalized]
    if not normalized.lower().endswith(".md"):
        candidates.append(f"{normalized}.md")
    lowered = {path.lower(): path for path in article_paths}
    for candidate in candidates:
        found = lowered.get(candidate.lower())
        if found:
            return found
    stem = posixpath.basename(normalized)
    if stem.lower().endswith(".md"):
        stem = stem[:-3]
    stem_matches = _unique_stem_matches(stem, article_paths)
    if len(stem_matches) == 1:
        return stem_matches[0]
    return None


def resolve_links(parsed: ParsedArticle, article_paths: Sequence[str]) -> ParsedArticle:
    """Resolve internal references against the corpus and classify all links."""
    resolved: list[LinkRef] = []
    seen: set[tuple[str, str, str]] = set()

    def add(link: LinkRef) -> None:
        key = (link.link_type, link.target, link.label)
        if key in seen:
            return
        seen.add(key)
        resolved.append(link)

    for target, label, heading_path in extract_markdown_links(parsed.blocks, document_body=parsed.body):
        if target.lower().startswith(EXTERNAL_PREFIXES):
            add(LinkRef(EXTERNAL_URL_TYPE, target, label, heading_path))
            continue
        target_path = resolve_internal_target(target, article_paths, source_path=parsed.rel_path)
        add(
            LinkRef(
                MARKDOWN_LINK_TYPE,
                target,
                label,
                heading_path,
                resolved=target_path is not None,
                target_article_path=target_path,
            )
        )
    for target, label, heading_path in extract_wiki_links(parsed.blocks):
        target_path = resolve_internal_target(target, article_paths, source_path=parsed.rel_path)
        add(
            LinkRef(
                WIKI_LINK_TYPE,
                target,
                label or target,
                heading_path,
                resolved=target_path is not None,
                target_article_path=target_path,
            )
        )
    for tag in parsed.frontmatter.tags:
        add(LinkRef(FRONTMATTER_TAG_TYPE, tag, tag, ""))
    return ParsedArticle(
        rel_path=parsed.rel_path,
        frontmatter=parsed.frontmatter,
        title=parsed.title,
        body=parsed.body,
        blocks=parsed.blocks,
        sections=parsed.sections,
        links=resolved,
    )


def _default_title(rel_path: str) -> str:
    stem = posixpath.basename(rel_path)
    return stem[:-3] if stem.lower().endswith(".md") else stem


def parse_article(rel_path: str, text: str) -> ParsedArticle:
    """Stage 1: parse frontmatter and AST into sections (no link resolution)."""
    frontmatter, body = parse_frontmatter(text)
    blocks = parse_blocks(body)
    title = frontmatter.title or _default_title(rel_path)
    return ParsedArticle(
        rel_path=rel_path,
        frontmatter=frontmatter,
        title=title,
        body=body,
        blocks=blocks,
        sections=build_sections(blocks, title),
    )
