"""Markdown frontmatter, Medium metadata blocks, AST, and explicit link parsing
(pipeline stages 1-2).

Stage 1 parses YAML frontmatter, Medium-export metadata bullet blocks
(``- **Title:** ...``), and the Markdown AST. Medium exports carry their
metadata as bullet lines right after the leading H1; those lines are parsed
into structured fields (title, author, published, original URL, reading time,
Medium post ID, email digest subject) and removed from the body so they never
reach chunks, embeddings, or concept extraction.

Stage 2 extracts explicit edges: internal Markdown links, Obsidian wiki-links,
external URLs, and frontmatter tags, resolving internal references to other
articles where possible.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable, Sequence
from urllib.parse import unquote

import yaml
from markdown_it import MarkdownIt

FRONTMATTER_RE = re.compile(r"\A---\s*\n(.*?)\n---\s*(?:\n|$)", re.DOTALL)
def _wiki_link_pattern(target_quantifier: str) -> str:
    """One wiki-link grammar, two target strictness levels: resolving links
    requires a target, cleaning also tolerates bare anchors like [[#section]]."""
    return rf"\[\[([^\[\]|#]{target_quantifier})(?:#[^\[\]|]*)?(?:\|([^\[\]]*))?\]\]"


WIKI_LINK_RE = re.compile(_wiki_link_pattern("+"))
WIKI_LINK_CLEAN_RE = re.compile(_wiki_link_pattern("*"))
EXTERNAL_PREFIXES = ("http://", "https://", "mailto://", "mailto:")

MARKDOWN_LINK_TYPE = "markdown_link"
WIKI_LINK_TYPE = "wiki_link"
EXTERNAL_URL_TYPE = "external_url"
FRONTMATTER_TAG_TYPE = "frontmatter_tag"

_MD_PARSER = MarkdownIt("commonmark")

# Medium-export metadata bullets: "- **Autor:** Jane Doe"
META_LINE_RE = re.compile(r"^- \*\*(?P<key>[^*]+?):\*\*\s*(?P<value>.*)$")
META_KEY_MAP = {
    "autor": "author",
    "author": "author",
    "veröffentlicht": "published_at",
    "published": "published_at",
    "original-url": "source_url",
    "original url": "source_url",
    "url": "source_url",
    "lesezeit": "reading_time",
    "reading time": "reading_time",
    "medium-post-id": "post_id",
    "medium post id": "post_id",
    "quelle (e-mail)": "email_digest_subject",
    "source (email)": "email_digest_subject",
}
POST_ID_IN_FILENAME_RE = re.compile(r"-([0-9a-f]{12})\.md$", re.IGNORECASE)
_MEDIUM_DATE_FORMATS = ("%b %d, %Y", "%B %d, %Y", "%d.%m.%Y", "%Y-%m-%d")


@dataclass(frozen=True)
class Frontmatter:
    title: str = ""
    author: str = ""
    source_url: str = ""
    published_at: str = ""
    tags: tuple[str, ...] = ()
    reading_time: str = ""
    post_id: str = ""
    email_digest_subject: str = ""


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
class ProseBlock:
    """One prose line of the document, cleaned for extraction.

    ``heading_path`` is the heading stack excluding the article title root.
    ``raw_line`` keeps the untouched source line so evidence quotes can be
    verified verbatim against the original file. ``kind`` is "heading" or
    "prose"; code, boilerplate, promo, table-separator, and ASCII-diagram
    lines never become prose blocks.
    """

    heading_path: str
    line_no: int
    text: str
    raw_line: str
    kind: str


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
    prose_blocks: list[ProseBlock] = field(default_factory=list)
    medium_meta: dict[str, str] = field(default_factory=dict)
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
        reading_time=str(data.get("reading_time") or "").strip(),
        post_id=str(data.get("post_id") or data.get("medium_post_id") or "").strip(),
        email_digest_subject=str(data.get("email_digest_subject") or "").strip(),
    )
    return frontmatter, body


def normalize_medium_date(value: str) -> str:
    """Normalize a Medium publish date ("Jul 17, 2026") to ISO, else pass through."""
    value = value.strip()
    for fmt in _MEDIUM_DATE_FORMATS:
        try:
            return datetime.strptime(value, fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return value


def parse_medium_metadata(
    body: str,
    *,
    rel_path: str,
    frontmatter: Frontmatter,
) -> tuple[Frontmatter, str, dict[str, str]]:
    """Parse a Medium metadata bullet block and remove it from the body.

    The block sits after the leading H1 (blank lines allowed). Known keys are
    mapped onto frontmatter fields; unknown keys are kept in the returned
    metadata dict. The H1 itself stays in the body. Frontmatter values win
    over metadata values. The Medium post ID falls back to the 12-hex suffix
    of the file name.
    """
    lines = body.split("\n")
    index = 0
    # Optional leading H1.
    if lines and lines[0].lstrip().startswith("# "):
        index = 1
    while index < len(lines) and lines[index].strip() == "":
        index += 1
    meta: dict[str, str] = {}
    meta_indices: list[int] = []
    while index < len(lines):
        match = META_LINE_RE.match(lines[index])
        if not match:
            break
        key = match.group("key").strip()
        meta[key] = match.group("value").strip()
        meta_indices.append(index)
        index += 1
    if not meta:
        return frontmatter, body, {}

    body_lines = [line for pos, line in enumerate(lines) if pos not in set(meta_indices)]
    mapped: dict[str, str] = {}
    for key, value in meta.items():
        field_name = META_KEY_MAP.get(key.lower())
        if field_name:
            mapped[field_name] = value
    post_id = mapped.get("post_id") or frontmatter.post_id
    if not post_id:
        fallback = POST_ID_IN_FILENAME_RE.search(posixpath.basename(rel_path))
        post_id = fallback.group(1) if fallback else ""
    frontmatter = Frontmatter(
        title=frontmatter.title or "",
        author=frontmatter.author or mapped.get("author", ""),
        source_url=frontmatter.source_url or mapped.get("source_url", ""),
        published_at=(
            frontmatter.published_at
            or normalize_medium_date(mapped.get("published_at", ""))
        ),
        tags=frontmatter.tags,
        reading_time=frontmatter.reading_time or mapped.get("reading_time", ""),
        post_id=post_id,
        email_digest_subject=frontmatter.email_digest_subject
        or mapped.get("email_digest_subject", ""),
    )
    return frontmatter, "\n".join(body_lines), meta


# ---------------------------------------------------------------------------
# Prose extraction (ported from the corrected-vault generator)


FENCE_TOKEN_RE = re.compile(r"^(```|~~~)")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_LIST_ITEM_RE = re.compile(r"^\s*([-*+]|\d+\.)\s")
_INDENTED_CODE_RE = re.compile(r"^(?:    |\t)")
_LIST_CONTINUATION_RE = re.compile(r"^\s+([-*+]|\d+\.)\s")
_TABLE_SEPARATOR_RE = re.compile(r"^\|?\s*:?-{3,}")
_ASCII_ROW_RE = re.compile(r"^[\s|v^<>\-=+*/\\]+$")
_LETTER_RUNS_RE = re.compile(r"[A-Za-z]{2,}")
_MULTI_SPACE_RE = re.compile(r"\s+")

# Section headings whose entire section is Medium boilerplate (newsletter ads,
# promo segments). Matched against the cleaned heading text.
BOILER_HEAD_RE = re.compile(
    r"(want to master claude code|want more like this|keep building your ai setup"
    r"|before we start|^sources$|^reference$|^references$)",
    re.IGNORECASE,
)
# Single promo/newsletter lines ("Follow me ...", "Give it a clap ...").
# "Subscribe" is a call to action only in recognizable shapes — polite
# imperatives, "click subscribe"-style support requests, author- or
# newsletter-directed objects, urgency adverbs, or a standalone imperative
# line. Technical prose about consumers and publish-subscribe messaging
# ("consumers subscribe to topics") survives (#68).
PROMO_LINE_RE = re.compile(
    r"(\bclaps?\b|👏|\bfollow\s+(me|\*\*)|found this useful\?"
    r"|share your favorite tools in the comments|follow me on"
    r"|\bsupport\s+(?:me|this\s+(?:work|blog|newsletter|channel|project))\b"
    r"|\bplease\s+subscribe\b|\bdon['’]t\s+forget\s+to\s+subscribe\b"
    r"|\bsubscribe\s+to\s+(?:(?:get|receive|join)\b|my\b|our\b|this\b)"
    r"|\bsubscribe\s+to\s+(?:the\s+)?(?:newsletter|blog|feed|mailing\s+list"
    r"|e-?mails?|updates|posts|publication|substack)\b"
    r"|\bsubscribe\s+for\s+(?:more|updates|future|weekly|regular|new|exclusive)\b"
    r"|\bsubscribe\s+(?:now|today|below|here)\b"
    r"|^\s*(?:[-*+]\s*)?\**\s*subscribe(?:\s+me)?\s*\**\s*[.!]*\s*$)",
    re.IGNORECASE,
)
_BOILER_STRIP_CHARS = " 🚀🦸🏻‍♀️*"


def clean_inline(text: str) -> str:
    """Strip inline Markdown syntax from one source line, keeping prose.

    Images and bare URLs vanish; inline links keep their label; wiki-links
    keep only their label — an unlabeled wiki-link is pure navigation and
    vanishes with its target, so filenames never reach extraction (#69) —
    emphasis markers, inline-code ticks, list markers, blockquote markers,
    and table pipes are removed; whitespace collapses.
    """
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = WIKI_LINK_CLEAN_RE.sub(
        lambda match: (match.group(2) or "").strip() or " ", text
    )
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", " ", text)
    text = re.sub(r"[*_]{1,3}", "", text)
    text = text.replace("`", "")
    text = re.sub(r"^\s*(>|[-*+]|\d+\.)\s+", "", text)
    text = text.replace("|", " ")
    return _MULTI_SPACE_RE.sub(" ", text).strip()


def extract_prose_blocks(
    lines: Sequence[str],
    meta_line_indices: Sequence[int] = (),
) -> list[ProseBlock]:
    """Yield cleaned prose blocks for prose lines only.

    Excluded from prose: the leading H1 (kept in the body, tracked as title
    separately), metadata lines, fenced code, indented code, boilerplate
    sections, promo lines, standalone link cards and images, table separator
    rows, ASCII-diagram rows, and lines with fewer than two letter runs.
    """
    meta = set(meta_line_indices)
    first_is_h1 = bool(lines) and lines[0].lstrip().startswith("# ")
    in_fence = False
    heads: list[tuple[int, str]] = []
    boiler_level: int | None = None
    prev_blank = True
    in_list = False
    out: list[ProseBlock] = []
    for line_no, line in enumerate(lines):
        if (line_no == 0 and first_is_h1) or line_no in meta:
            prev_blank = line.strip() == ""
            continue
        if FENCE_TOKEN_RE.match(line.lstrip()):
            in_fence = not in_fence
            prev_blank = False
            continue
        if in_fence:
            continue
        if line.strip() == "":
            prev_blank = True
            continue
        # Indented code: 4+ spaces / tab after a blank line, not a list item.
        if (
            (line.startswith("    ") or line.startswith("\t"))
            and not _LIST_CONTINUATION_RE.match(line)
            and (prev_blank or (out and out[-1].kind == "code"))
            and not in_list
        ):
            out.append(ProseBlock("", line_no, "", line, "code"))
            prev_blank = False
            continue
        prev_blank = False
        heading_match = _HEADING_RE.match(line)
        if heading_match:
            level = len(heading_match.group(1))
            text = clean_inline(heading_match.group(2))
            if boiler_level is not None and level <= boiler_level:
                boiler_level = None
            heads = [entry for entry in heads if entry[0] < level] + [(level, text)]
            if BOILER_HEAD_RE.search(text.strip(_BOILER_STRIP_CHARS)):
                boiler_level = level
            in_list = False
            if boiler_level is None:
                out.append(
                    ProseBlock(
                        heading_path=" > ".join(entry[1] for entry in heads),
                        line_no=line_no,
                        text=text,
                        raw_line=line,
                        kind="heading",
                    )
                )
            continue
        in_list = bool(_LIST_ITEM_RE.match(line)) or (in_list and line.startswith("  "))
        if boiler_level is not None:
            continue
        stripped = line.strip()
        if (
            stripped.startswith("![")
            or stripped.startswith("[**")
            or (stripped.startswith("*") and "medium.com" in stripped)
        ):
            continue
        if _TABLE_SEPARATOR_RE.match(stripped):
            continue
        if PROMO_LINE_RE.search(stripped):
            continue
        if _ASCII_ROW_RE.fullmatch(stripped):
            continue
        text = clean_inline(stripped)
        if len(_LETTER_RUNS_RE.findall(text)) < 2:
            continue
        out.append(
            ProseBlock(
                heading_path=" > ".join(entry[1] for entry in heads),
                line_no=line_no,
                text=text,
                raw_line=line,
                kind="prose",
            )
        )
    return [block for block in out if block.kind != "code"]


def _default_title(rel_path: str) -> str:
    stem = posixpath.basename(rel_path)
    return stem[:-3] if stem.lower().endswith(".md") else stem


def _h1_title(body: str) -> str:
    for line in body.split("\n"):
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
        if stripped:
            break
    return ""


def build_sections_from_prose(prose_blocks: Sequence[ProseBlock], title: str) -> list[Section]:
    """Group prose blocks into heading-bounded sections.

    The article title forms the root of every heading path so section
    headings stay self-describing outside the chunker (chunk heading paths
    themselves omit the title root).
    """
    root = (title or "Untitled").strip()
    sections: list[Section] = []
    current_path: str | None = None
    current_lines: list[str] = []

    def flush() -> None:
        text = "\n\n".join(line for line in current_lines if line.strip())
        if text.strip():
            path = f"{root} > {current_path}" if current_path else root
            sections.append(Section(heading_path=path, text=text))

    for block in prose_blocks:
        if block.kind == "heading":
            flush()
            current_lines = []
            current_path = block.heading_path or root
            continue
        current_lines.append(block.text)
    flush()
    return sections


# ---------------------------------------------------------------------------
# AST blocks and link extraction (unchanged behavior)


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
        prose_blocks=parsed.prose_blocks,
        medium_meta=parsed.medium_meta,
        links=resolved,
    )


def parse_article(rel_path: str, text: str) -> ParsedArticle:
    """Stage 1: parse frontmatter, Medium metadata, and AST into sections."""
    frontmatter, body = parse_frontmatter(text)
    frontmatter, body, medium_meta = parse_medium_metadata(
        body, rel_path=rel_path, frontmatter=frontmatter
    )
    blocks = parse_blocks(body)
    title = frontmatter.title or _h1_title(body) or _default_title(rel_path)
    prose_blocks = extract_prose_blocks(body.split("\n"))
    return ParsedArticle(
        rel_path=rel_path,
        frontmatter=frontmatter,
        title=title,
        body=body,
        blocks=blocks,
        sections=build_sections_from_prose(prose_blocks, title),
        prose_blocks=prose_blocks,
        medium_meta=medium_meta,
    )
