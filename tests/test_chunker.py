"""Stage 3: heading-aware chunking."""

from dataclasses import replace

from knowledge.ingestion.chunker import Chunker, WhitespaceTokenizer
from knowledge.ingestion.markdown_parser import Section, parse_article

ARTICLE_A = "building-event-driven-microservices.md"
ARTICLE_D = "long-article-for-chunking.md"


def _chunks(settings, fixture_articles, rel_path):
    parsed = parse_article(rel_path, fixture_articles[rel_path])
    return Chunker(settings.chunking, WhitespaceTokenizer()).chunk_article(parsed.sections)


def test_chunks_carry_heading_paths_with_title_root(settings, fixture_articles):
    chunks = _chunks(settings, fixture_articles, ARTICLE_A)
    paths = [chunk.heading_path for chunk in chunks]
    assert "Building Event-Driven Microservices" in paths  # the title-root intro section
    assert "Building Event-Driven Microservices > Designing service boundaries" in paths
    assert "Building Event-Driven Microservices > Kafka integration" in paths


def test_positions_are_contiguous_and_token_counts_recorded(settings, fixture_articles):
    chunks = _chunks(settings, fixture_articles, ARTICLE_A)
    assert [chunk.position for chunk in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert chunk.token_count == len(chunk.text.split())
        is_fence = chunk.text.lstrip().startswith("```") and chunk.text.rstrip().endswith("```")
        if not is_fence:
            assert chunk.token_count >= settings.chunking.min_tokens


def test_token_budget_includes_heading_context(settings, fixture_articles):
    chunks = _chunks(settings, fixture_articles, ARTICLE_A)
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
    assert all(chunk.heading_path != "Notes on Scaling Web Platforms > Review checklist" for chunk in chunks)


def test_fenced_code_block_stays_intact(settings, fixture_articles):
    chunks = _chunks(settings, fixture_articles, ARTICLE_A)
    fenced = [chunk for chunk in chunks if "docker compose up -d" in chunk.text]
    assert len(fenced) == 1
    assert "```bash" in fenced[0].text


def test_oversized_section_keeps_fence_intact_when_within_budget(settings):
    chunker = Chunker(settings.chunking, WhitespaceTokenizer())
    prose = " ".join(["word"] * 50)
    fence = "```python\nprint('hello')\n```"
    section = Section(heading_path="Demo > Code", text=f"{prose}\n\n{fence}")
    chunks = chunker.chunk_article([section])
    fence_chunks = [c for c in chunks if "```python" in c.text]
    assert len(fence_chunks) == 1
    assert "print('hello')" in fence_chunks[0].text


def test_fence_larger_than_budget_splits_on_newlines(settings):
    tight = replace(settings.chunking, max_tokens=80, target_tokens=40)
    chunker = Chunker(tight, WhitespaceTokenizer())
    lines = "\n".join(f"line {index}" for index in range(120))
    fence = f"```text\n{lines}\n```"
    section = Section(heading_path="Demo > Huge", text=fence)
    chunks = chunker.chunk_article([section])
    assert len(chunks) >= 2
    joined = "\n".join(chunk.text for chunk in chunks)
    assert joined.startswith("```") and joined.endswith("```")


def test_tokenizer_is_injectable(settings, fixture_articles):
    parsed = parse_article(ARTICLE_A, fixture_articles[ARTICLE_A])
    tokenizer = WhitespaceTokenizer()
    other = WhitespaceTokenizer()
    chunks_a = Chunker(settings.chunking, tokenizer).chunk_article(parsed.sections)
    chunks_b = Chunker(settings.chunking, other).chunk_article(parsed.sections)
    assert [(c.heading_path, c.text) for c in chunks_a] == [
        (c.heading_path, c.text) for c in chunks_b
    ]
    assert tokenizer.count_tokens("one two three") == 3
