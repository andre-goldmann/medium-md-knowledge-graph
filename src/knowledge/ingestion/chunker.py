"""Heading-aware, token-limited Markdown chunking (pipeline stage 3).

Sections are split on heading hierarchy with full heading path metadata.
Oversized sections are split recursively with langchain-text-splitters using
the embedding model's tokenizer (injectable so tests can pass a deterministic
whitespace tokenizer), targeting ~190 tokens with ~30-token overlap inside the
256-token budget that includes heading context.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence

from langchain_text_splitters import RecursiveCharacterTextSplitter

SEPARATORS = ["\n\n", "\n", ". ", " ", ""]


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

    def _section_budget(self, heading_path: str) -> int:
        """Content token budget so heading path + content stays within max_tokens."""
        heading_tokens = self._tokenizer.count_tokens(heading_path) + 1  # joining newline
        return max(1, self._settings.max_tokens - heading_tokens)

    def _split_section(self, heading_path: str, text: str) -> list[str]:
        text = text.strip()
        if not text:
            return []
        budget = self._section_budget(heading_path)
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
