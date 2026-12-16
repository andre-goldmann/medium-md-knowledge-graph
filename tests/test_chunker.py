"""Stage 3: heading-aware, prose-only chunking."""

from dataclasses import replace

from knowledge.ingestion.chunker import Chunker, WhitespaceTokenizer
from knowledge.ingestion.markdown_parser import parse_article

from corpus_constants import ARTICLE_A, ARTICLE_D


def _chunks(settings, fixture_articles, rel_path):
    parsed = parse_article(rel_path, fixture_articles[rel_path])
    return Chunker(settings.chunking, WhitespaceTokenizer()).chunk_prose_blocks(
        parsed.prose_blocks
    )


def test_chunks_carry_heading_paths_without_title_root(settings, fixture_articles):
    chunks = _chunks(settings, fixture_articles, ARTICLE_A)
    paths = [chunk.heading_path for chunk in chunks]
    assert "" in paths  # intro prose under the title
    assert "Designing service boundaries" in paths
    assert "Kafka integration" in paths


def test_positions_are_contiguous_and_token_counts_recorded(settings, fixture_articles):
    for rel_path in (ARTICLE_A, ARTICLE_D):
        chunks = _chunks(settings, fixture_articles, rel_path)
        assert [chunk.position for chunk in chunks] == list(range(len(chunks)))
        for chunk in chunks:
            assert chunk.token_count == len(chunk.text.split())
            assert chunk.token_count >= settings.chunking.min_tokens


def test_token_budget_includes_heading_context(settings, fixture_articles):
    for rel_path in (ARTICLE_A, ARTICLE_D):
        chunks = _chunks(settings, fixture_articles, rel_path)
        for chunk in chunks:
            heading_tokens = len(chunk.heading_path.split())
            assert chunk.token_count + heading_tokens <= settings.chunking.max_tokens


def test_long_article_splits_into_overlapping_chunks(settings, fixture_articles):
    chunks = _chunks(settings, fixture_articles, ARTICLE_D)
    capacity = [c for c in chunks if c.heading_path.endswith("Capacity planning")]
    assert len(capacity) >= 3
    for chunk in capacity:
        assert chunk.token_count <= settings.chunking.max_tokens - len(
            chunk.heading_path.split()
        )
    tail = capacity[0].text.split()[-settings.chunking.overlap_tokens :]
    head = capacity[1].text.split()[: settings.chunking.overlap_tokens + 15]
    shared = set(tail) & set(head)
    assert len(shared) >= 5


def test_trivial_sections_are_filtered(settings, fixture_articles):
    chunks = _chunks(settings, fixture_articles, ARTICLE_D)
    assert all("Check saturation graphs" not in chunk.text for chunk in chunks)
    assert all(chunk.heading_path != "Review checklist" for chunk in chunks)


def test_fenced_code_blocks_are_excluded(settings, fixture_articles):
    """v3: code fences never reach chunks (prose-only extraction)."""
    chunks = _chunks(settings, fixture_articles, ARTICLE_A)
    assert all("docker compose up -d" not in chunk.text for chunk in chunks)
    assert all("```" not in chunk.text for chunk in chunks)


def test_code_is_still_present_in_raw_source(settings, fixture_articles):
    """The parser keeps the raw source intact (quotes stay verbatim)."""
    assert "docker compose up -d" in fixture_articles[ARTICLE_A]


def test_tokenizer_is_injectable(settings, fixture_articles):
    parsed = parse_article(ARTICLE_A, fixture_articles[ARTICLE_A])
    tokenizer = WhitespaceTokenizer()
    other = WhitespaceTokenizer()
    chunks_a = Chunker(settings.chunking, tokenizer).chunk_prose_blocks(parsed.prose_blocks)
    chunks_b = Chunker(settings.chunking, other).chunk_prose_blocks(parsed.prose_blocks)
    assert [(c.heading_path, c.text) for c in chunks_a] == [
        (c.heading_path, c.text) for c in chunks_b
    ]
    assert tokenizer.count_tokens("one two three") == 3


def test_sentence_overlap_keeps_tail_and_head_shared(settings):
    """Oversized single paragraphs split on sentences with a small overlap."""
    tight = replace(settings.chunking, target_tokens=40, max_tokens=60, overlap_tokens=10)
    chunker = Chunker(tight, WhitespaceTokenizer())
    sentences = " ".join(f"Sentence number {index} ends here." for index in range(30))
    parsed = parse_article("x.md", f"# Title\n\n## Big\n\n{sentences}\n")
    chunks = chunker.chunk_prose_blocks(parsed.prose_blocks)
    assert len(chunks) >= 2
    tail = chunks[0].text.split()[-tight.overlap_tokens :]
    head = chunks[1].text.split()[: tight.overlap_tokens + 8]
    assert len(set(tail) & set(head)) >= 3
    for chunk in chunks:
        assert chunk.token_count <= tight.max_tokens


def test_oversized_sentence_stays_within_token_budget(settings):
    """A sentence longer than max_tokens is split instead of passed through."""
    chunker = Chunker(settings.chunking, WhitespaceTokenizer())
    sentence = " ".join(f"token{index}" for index in range(600)) + "."
    parsed = parse_article("x.md", f"# Title\n\n## Big\n\n{sentence}\n")
    chunks = chunker.chunk_prose_blocks(parsed.prose_blocks)
    assert chunks
    heading_tokens = len("Big".split())
    for chunk in chunks:
        assert chunk.token_count + heading_tokens <= settings.chunking.max_tokens


def test_overlap_does_not_push_chunk_past_token_budget(settings):
    """Retained overlap plus the next piece must still fit the effective budget."""
    tight = replace(settings.chunking, target_tokens=50, max_tokens=55, overlap_tokens=20, min_tokens=5)
    chunker = Chunker(tight, WhitespaceTokenizer())
    first = " ".join(f"one{index}" for index in range(15)) + "."
    second = " ".join(f"two{index}" for index in range(15)) + "."
    third = " ".join(f"three{index}" for index in range(40)) + "."
    parsed = parse_article("x.md", f"# Title\n\n## Big\n\n{first} {second} {third}\n")
    chunks = chunker.chunk_prose_blocks(parsed.prose_blocks)
    heading_tokens = len("Big".split())
    assert chunks
    for chunk in chunks:
        assert chunk.token_count + heading_tokens <= tight.max_tokens
