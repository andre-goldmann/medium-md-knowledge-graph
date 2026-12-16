"""Heading-aware, token-limited Markdown chunking (pipeline stage 3).

Sections are split on heading hierarchy with full heading path metadata.
Oversized sections are split recursively with langchain-text-splitters using
the embedding model's tokenizer (injectable so tests can pass a deterministic
whitespace tokenizer), targeting ~190 tokens with ~30-token overlap inside the
256-token budget that includes heading context.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Protocol, Sequence

from langchain_text_splitters import RecursiveCharacterTextSplitter

SEPARATORS = ["\n\n", "\n", ". ", " ", ""]
_FENCE_RE = re.compile(r"(```[^\n]*\n[\s\S]*?```)")


class TokenCounter(Protocol):
    def count_tokens(self, text: str) -> int: ...


class WhitespaceTokenizer:
    """Deterministic fallback tokenizer: tokens are whitespace-separated words."""

    def count_tokens(self, text: str) -> int:
        return len(text.split())


class PretrainedTokenizer:
    """Counts tokens with the tokenizer of the embedding model."""

    def __init__(self, hf_tokenizer) -> None:
        self._tokenizer = hf_tokenizer

    def count_tokens(self, text: str) -> int:
        return len(self._tokenizer.encode(text, add_special_tokens=False))


@dataclass(frozen=True)
class Chunk:
    position: int
    heading_path: str
    text: str
    token_count: int


class _TextPiece:
    """Lightweight stand-in for a prose block, produced by sentence splitting."""

    def __init__(self, text: str) -> None:
        self.text = text


class Chunker:
    """Splits parsed article sections into token-budgeted chunks."""

    def __init__(self, chunking_settings, tokenizer: TokenCounter) -> None:
        self._settings = chunking_settings
        self._tokenizer = tokenizer

    def chunk_article(self, sections: Sequence) -> list[Chunk]:
        chunks: list[Chunk] = []
        for section in sections:
            for text in self._split_section(section.heading_path, section.text):
                chunks.append(
                    Chunk(
                        position=len(chunks),
                        heading_path=section.heading_path,
                        text=text,
                        token_count=self._tokenizer.count_tokens(text),
                    )
                )
        return chunks

    def chunk_prose_blocks(self, prose_blocks: Sequence) -> list[Chunk]:
        """Pack cleaned prose blocks into chunks, per heading path.

        Blocks accumulate up to the target-token budget; when a block would
        overflow, the accumulated chunk is flushed and the previous block is
        kept as overlap when short enough. Single blocks larger than the
        budget (rare giant paragraphs) are split on sentence boundaries first.
        Chunks below the minimum token count are dropped; positions are
        renumbered afterwards so they stay contiguous. Heading paths omit the
        article title root so the embedding input stays comparable across
        articles.
        """
        budget = self._settings.target_tokens
        max_tokens = self._settings.max_tokens
        groups: dict[str, list] = {}
        order: list[str] = []
        for block in prose_blocks:
            if block.kind == "heading":
                if block.heading_path not in groups:
                    groups[block.heading_path] = []
                    order.append(block.heading_path)
                continue
            if block.heading_path not in groups:
                groups[block.heading_path] = []
                order.append(block.heading_path)
            groups[block.heading_path].append(block)
        chunks: list[Chunk] = []
        for heading_path in order:
            heading_tokens = self._tokenizer.count_tokens(heading_path) if heading_path else 0
            effective_budget = max(10, min(budget, max_tokens - heading_tokens))
            current: list = []
            current_tokens = 0
            for piece in self._split_oversized_blocks(groups[heading_path], effective_budget):
                tokens = self._tokenizer.count_tokens(piece.text)
                if current and current_tokens + tokens > effective_budget:
                    chunks.append(self._make_chunk(heading_path, current, len(chunks)))
                    current, current_tokens = self._kept_overlap(
                        current, tokens, effective_budget, lambda item: item.text
                    )
                current.append(piece)
                current_tokens += tokens
            if current:
                chunks.append(self._make_chunk(heading_path, current, len(chunks)))
        kept = [chunk for chunk in chunks if chunk.token_count >= self._settings.min_tokens]
        return [replace(chunk, position=index) for index, chunk in enumerate(kept)]

    def _split_oversized_blocks(self, blocks: list, budget: int) -> list:
        """Split single blocks that exceed the budget on sentence boundaries."""
        pieces: list = []
        for block in blocks:
            if self._tokenizer.count_tokens(block.text) <= budget:
                pieces.append(block)
                continue
            for sentence_group in self._sentence_groups(block.text, budget):
                pieces.append(_TextPiece(sentence_group))
        return pieces

    def _sentence_groups(self, text: str, budget: int) -> list[str]:
        """Pack sentences into token-budgeted groups with a small overlap."""
        sentences = re.split(r"(?<=[.!?])\s+", text.strip())
        sentences = [s.strip() for s in sentences if s.strip()]
        groups: list[str] = []
        current: list[str] = []
        current_tokens = 0
        for sentence in sentences:
            for piece in self._split_to_budget(sentence, budget):
                tokens = self._tokenizer.count_tokens(piece)
                if current and current_tokens + tokens > budget:
                    groups.append(" ".join(current))
                    current, current_tokens = self._kept_overlap(
                        current, tokens, budget, lambda item: item
                    )
                current.append(piece)
                current_tokens += tokens
        if current:
            groups.append(" ".join(current))
        return groups

    def _kept_overlap(self, current: list, next_tokens: int, budget: int, text_of) -> tuple[list, int]:
        """Keep the last piece as overlap only when it and the next piece still fit."""
        if not current:
            return [], 0
        last = current[-1]
        last_tokens = self._tokenizer.count_tokens(text_of(last))
        if last_tokens > self._settings.overlap_tokens or last_tokens + next_tokens > budget:
            return [], 0
        return [last], last_tokens

    def _split_to_budget(self, text: str, budget: int) -> list[str]:
        """Tokenizer-aware recursive split of a piece that exceeds the budget."""
        text = text.strip()
        if not text:
            return []
        if self._tokenizer.count_tokens(text) <= budget:
            return [text]
        chunk_size = max(1, min(self._settings.target_tokens, budget))
        splitter = RecursiveCharacterTextSplitter(
            separators=SEPARATORS,
            chunk_size=chunk_size,
            chunk_overlap=0,
            length_function=self._tokenizer.count_tokens,
            keep_separator=True,
        )
        pieces = [piece.strip() for piece in splitter.split_text(text) if piece.strip()]
        fitted: list[str] = []
        for piece in pieces:
            if self._tokenizer.count_tokens(piece) <= budget:
                fitted.append(piece)
            else:
                fitted.extend(self._split_words(piece, budget))
        return fitted or [text]

    def _split_words(self, text: str, budget: int) -> list[str]:
        """Last-resort word packing when a recursive split is still over budget."""
        words = text.split()
        if not words:
            return []
        groups: list[str] = []
        current: list[str] = []
        for word in words:
            candidate = " ".join(current + [word])
            if current and self._tokenizer.count_tokens(candidate) > budget:
                groups.append(" ".join(current))
                current = [word]
            else:
                current.append(word)
        if current:
            groups.append(" ".join(current))
        return groups

    def _make_chunk(self, heading_path: str, blocks: list, position: int) -> Chunk:
        text = " ".join(block.text for block in blocks)
        return Chunk(
            position=position,
            heading_path=heading_path,
            text=text,
            token_count=self._tokenizer.count_tokens(text),
        )

    def _section_budget(self, heading_path: str) -> int:
        """Content token budget so heading path + content stays within max_tokens."""
        heading_tokens = self._tokenizer.count_tokens(heading_path) + 1  # joining newline
        return max(1, self._settings.max_tokens - heading_tokens)

    def _split_section(self, heading_path: str, text: str) -> list[str]:
        text = text.strip()
        if not text:
            return []
        budget = self._section_budget(heading_path)
        pieces: list[str] = []
        for segment, is_fence in self._segments(text):
            if is_fence:
                pieces.extend(self._split_fence(segment, budget))
            else:
                pieces.extend(self._split_prose(segment, budget))
        return pieces

    def _segments(self, text: str) -> list[tuple[str, bool]]:
        parts: list[tuple[str, bool]] = []
        cursor = 0
        for match in _FENCE_RE.finditer(text):
            if match.start() > cursor:
                parts.append((text[cursor : match.start()], False))
            parts.append((match.group(1), True))
            cursor = match.end()
        if cursor < len(text):
            parts.append((text[cursor:], False))
        return [(segment.strip(), is_fence) for segment, is_fence in parts if segment.strip()]

    def _split_prose(self, text: str, budget: int) -> list[str]:
        text = text.strip()
        if not text:
            return []
        chunk_size = min(self._settings.target_tokens, budget)
        if self._tokenizer.count_tokens(text) <= budget:
            if self._tokenizer.count_tokens(text) >= self._settings.min_tokens:
                return [text]
            return []
        splitter = RecursiveCharacterTextSplitter(
            separators=SEPARATORS,
            chunk_size=chunk_size,
            chunk_overlap=max(0, min(self._settings.overlap_tokens, chunk_size - 1)),
            length_function=self._tokenizer.count_tokens,
            keep_separator=True,
        )
        pieces = [piece.strip() for piece in splitter.split_text(text) if piece.strip()]
        return [piece for piece in pieces if self._tokenizer.count_tokens(piece) >= self._settings.min_tokens]

    def _split_fence(self, fence: str, budget: int) -> list[str]:
        """Keep a fenced block intact when it fits; otherwise split only on newlines."""
        if self._tokenizer.count_tokens(fence) <= budget:
            return [fence]
        chunk_size = min(self._settings.target_tokens, budget)
        splitter = RecursiveCharacterTextSplitter(
            separators=["\n", ""],
            chunk_size=chunk_size,
            chunk_overlap=0,
            length_function=self._tokenizer.count_tokens,
            keep_separator=True,
        )
        pieces = [piece.strip() for piece in splitter.split_text(fence) if piece.strip()]
        if pieces and not pieces[-1].rstrip().endswith("```"):
            pieces[-1] = f"{pieces[-1]}\n```"
        return pieces
