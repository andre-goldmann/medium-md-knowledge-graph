"""Shared fixtures: injectable blank spaCy pipeline, deterministic fake
embeddings, a whitespace tokenizer, and the synthetic fixture corpus.

The default test suite never downloads a model: extraction runs on
spacy.blank("en") + EntityRuler and embeddings come from a deterministic
bag-of-words encoder.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import numpy as np
import pytest
import yaml
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS

from knowledge.embeddings.encoder import EMBEDDING_DIM
from knowledge.extraction.normalization import build_alias_index, load_vocabulary
from knowledge.settings import (
    ChunkingSettings,
    ConceptAnalysisSettings,
    EmbeddingsSettings,
    ExportSettings,
    ExtractionSettings,
    IdeasSettings,
    MultiConceptRuleSettings,
    OverlapRuleSettings,
    PathsSettings,
    PipelineSettings,
    RelatedToSettings,
    RelationshipsSettings,
    Settings,
    SharesConceptSettings,
    SimilarToSettings,
)

ROOT = Path(__file__).resolve().parents[1]
VOCAB_PATH = ROOT / "config" / "concepts.yaml"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures" / "articles"
BENCHMARK_ARTICLES_DIR = Path(__file__).resolve().parent / "fixtures" / "benchmark_articles"

# Synthetic corpus (committed under tests/fixtures/articles/):
# - A and B share approved concepts (Apache Kafka, Docker), an explicit
#   A -> B Markdown link, and a verbatim similar passage (alpha).
# - A links to C via [[wiki-link]]; C shares no concept with A.
# - D needs multi-chunk splitting and carries a matched frontmatter tag
#   (kubernetes) that no other article mentions, so it has no relation to
#   A, B, or C and its report renders the placeholder.
# - A carries one unmatched tag that must stay inert.
# - A's intro is long enough to survive the min_tokens filter so the ruler
#   also matches Event-Driven Architecture inside a chunk.
from corpus_constants import ARTICLE_A, ARTICLE_B, ARTICLE_C, ARTICLE_D, FIXTURE_ARTICLES

SHARED_PASSAGE_ALPHA = (
    "Shared passage marker alpha: consumers commit their offsets after processing every batch, "
    "and the release pipeline publishes nightly snapshots while consumers keep consuming steadily."
)
SHARED_PASSAGE_BETA = (
    "Shared passage marker beta: the release pipeline publishes nightly snapshots and rolls "
    "forward automatically whenever consumers acknowledge the batch."
)
UNMATCHED_TAG = "totally-unmatched-tag"


@pytest.fixture(scope="session")
def vocabulary():
    return load_vocabulary(VOCAB_PATH)


@pytest.fixture(scope="session")
def alias_index(vocabulary):
    return build_alias_index(vocabulary)


@pytest.fixture(scope="session")
def matchers(vocabulary):
    """The compiled vocabulary matchers the pipeline itself would build."""
    from knowledge.extraction.vocab_match import build_matchers

    return build_matchers(vocabulary)


@pytest.fixture(scope="session")
def fixture_articles():
    """rel_path -> text of the committed synthetic fixture articles."""
    return {
        rel_path: (FIXTURES_DIR / rel_path).read_text(encoding="utf-8")
        for rel_path in FIXTURE_ARTICLES
    }


@pytest.fixture(scope="session")
def nlp(vocabulary):
    """Blank spaCy pipeline + EntityRuler built from the real vocabulary."""
    import spacy

    from knowledge.extraction.entities import build_nlp

    return build_nlp(
        ExtractionSettings(spacy_model="en_core_web_sm"),
        vocabulary,
        base_nlp=spacy.blank("en"),
    )


@pytest.fixture
def tokenizer():
    from knowledge.ingestion.chunker import WhitespaceTokenizer

    return WhitespaceTokenizer()


@pytest.fixture
def fake_encode():
    """Deterministic bag-of-words embeddings: same prose -> same vector."""

    def encode(texts):
        out = np.zeros((len(list(texts)), EMBEDDING_DIM), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in re.findall(r"[A-Za-z][A-Za-z\-']*", text.lower()):
                if token in ENGLISH_STOP_WORDS:
                    continue
                index = int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16) % EMBEDDING_DIM
                out[row, index] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        norms[norms == 0.0] = 1.0
        return out / norms

    return encode


def make_test_relationship_settings():
    """Thresholds calibrated for the tiny 4-article synthetic corpus.

    IDF thresholds are corpus-scale dependent (idf = log(N/df)); the values
    shipped in settings.yaml target the 14-article real corpus, where a
    concept shared by 2 articles carries ln(14/2) ~ 1.95. In a 4-article
    corpus the same overlap only carries ln(4/2) ~ 0.69, so the tests pin
    scale-appropriate values instead.
    """
    return RelationshipsSettings(
        top_k_chunk_matches=3,
        concepts=ConceptAnalysisSettings(salient_min_count=2, generic_df_ratio=0.5),
        shares_concept=SharesConceptSettings(minimum_idf_sum=0.5, minimum_specific_concepts=2),
        related_to=RelatedToSettings(
            minimum_semantic_similarity=0.6,
            overlap_rule=OverlapRuleSettings(minimum_semantic_similarity=0.5, minimum_idf_sum=0.5),
            multi_concept_rule=MultiConceptRuleSettings(
                minimum_semantic_similarity=0.45, minimum_shared_concepts=2, minimum_idf_sum=0.5
            ),
        ),
        similar_to=SimilarToSettings(minimum_chunk_similarity=0.5, minimum_article_similarity=0.55),
    )


def make_settings(tmp_path: Path, **overrides) -> Settings:
    paths = PathsSettings(
        articles_dir=tmp_path / "articles",
        concepts_dir=tmp_path / "concepts",
        database_path=tmp_path / "data" / "knowledge.db",
        embeddings_path=tmp_path / "data" / "embeddings.npy",
        concepts_config=VOCAB_PATH,
        vault_dir=tmp_path / "vault",
    )
    defaults = dict(
        chunking=ChunkingSettings(),
        extraction=ExtractionSettings(),
        embeddings=EmbeddingsSettings(),
        relationships=make_test_relationship_settings(),
        export=ExportSettings(),
        pipeline=PipelineSettings(processing_version="v1"),
        ideas=IdeasSettings(output_dir=tmp_path / "local-medium-out"),
    )
    defaults.update(overrides)
    return Settings(paths=paths, **defaults)


@pytest.fixture
def settings(tmp_path):
    return make_settings(tmp_path)


@pytest.fixture
def make_custom_settings(tmp_path):
    """Factory for settings variants (e.g. adjusted relationship thresholds)."""
    return lambda **overrides: make_settings(tmp_path, **overrides)


@pytest.fixture
def corpus(settings, fixture_articles):
    """Copy the synthetic fixture articles into the temp articles dir."""
    settings.paths.articles_dir.mkdir(parents=True, exist_ok=True)
    for rel_path, text in fixture_articles.items():
        (settings.paths.articles_dir / rel_path).write_text(text, encoding="utf-8")
    return dict(fixture_articles)


@pytest.fixture(scope="session")
def benchmark_fixture_articles(fixture_articles):
    """Synthetic corpus plus committed benchmark articles for evaluation."""
    articles = dict(fixture_articles)
    for path in sorted(BENCHMARK_ARTICLES_DIR.rglob("*.md")):
        rel = str(path.relative_to(BENCHMARK_ARTICLES_DIR))
        articles[rel] = path.read_text(encoding="utf-8")
    return articles


@pytest.fixture
def benchmark_corpus(settings, benchmark_fixture_articles):
    settings.paths.articles_dir.mkdir(parents=True, exist_ok=True)
    for rel_path, text in benchmark_fixture_articles.items():
        dest = settings.paths.articles_dir / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(text, encoding="utf-8")
    return dict(benchmark_fixture_articles)


@pytest.fixture
def benchmark_populated(settings, benchmark_corpus, nlp, fake_encode, tokenizer):
    from knowledge.graph.builder import run_pipeline

    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    return settings


def write_config_file(settings: Settings) -> str:
    """Serialize settings to a config file the CLI can load."""
    root = settings.paths.articles_dir.parent
    config_path = root / "config" / "settings.yaml"
    config_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "paths": {
            "articles_dir": str(settings.paths.articles_dir),
            "concepts_dir": str(settings.paths.concepts_dir),
            "database_path": str(settings.paths.database_path),
            "embeddings_path": str(settings.paths.embeddings_path),
            "concepts_config": str(settings.paths.concepts_config),
            "vault_dir": str(settings.paths.vault_dir),
        },
        "chunking": {
            "target_tokens": settings.chunking.target_tokens,
            "overlap_tokens": settings.chunking.overlap_tokens,
            "max_tokens": settings.chunking.max_tokens,
            "min_tokens": settings.chunking.min_tokens,
        },
        "extraction": {
            "spacy_model": settings.extraction.spacy_model,
            "max_candidate_noun_phrases": settings.extraction.max_candidate_noun_phrases,
        },
        "embeddings": {
            "model_name": settings.embeddings.model_name,
            "device": settings.embeddings.device,
            "batch_size": settings.embeddings.batch_size,
            "normalize": settings.embeddings.normalize,
        },
        "relationships": {
            "top_k_chunk_matches": settings.relationships.top_k_chunk_matches,
            "concepts": {
                "salient_min_count": settings.relationships.concepts.salient_min_count,
                "generic_df_ratio": settings.relationships.concepts.generic_df_ratio,
            },
            "shares_concept": {
                "minimum_idf_sum": settings.relationships.shares_concept.minimum_idf_sum,
                "minimum_specific_concepts": settings.relationships.shares_concept.minimum_specific_concepts,
            },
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
            "similar_to": {
                "minimum_chunk_similarity": settings.relationships.similar_to.minimum_chunk_similarity,
                "minimum_article_similarity": settings.relationships.similar_to.minimum_article_similarity,
            },
        },
        "export": {"related_top_n": settings.export.related_top_n},
        "pipeline": {"processing_version": settings.pipeline.processing_version},
        "ideas": {
            "zai_model": settings.ideas.zai_model,
            "output_dir": str(settings.ideas.output_dir),
            "language": settings.ideas.language,
            "max_ideas": settings.ideas.max_ideas,
            "platform_description": settings.ideas.platform_description,
            "request_timeout_seconds": settings.ideas.request_timeout_seconds,
        },
    }
    config_path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    return str(config_path)


@pytest.fixture
def config_file(settings):
    return write_config_file(settings)


@pytest.fixture
def article_snapshot():
    """SHA-256 per article file, used to assert articles/ stays untouched."""

    def snapshot(settings: Settings) -> dict[str, str]:
        result = {}
        for path in sorted(settings.paths.articles_dir.rglob("*")):
            if path.is_file():
                result[str(path.relative_to(settings.paths.articles_dir))] = hashlib.sha256(
                    path.read_bytes()
                ).hexdigest()
        return result

    return snapshot


@pytest.fixture
def run_pipeline_fn():
    """The pipeline entry point, imported lazily so collection stays light."""
    from knowledge.graph.builder import run_pipeline

    return run_pipeline


@pytest.fixture
def populated(settings, corpus, nlp, fake_encode, tokenizer):
    """Settings after a full pipeline run over the synthetic corpus."""
    from knowledge.graph.builder import run_pipeline

    run_pipeline(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    return settings
