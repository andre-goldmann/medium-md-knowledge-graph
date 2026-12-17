"""Settings loading from the repository config."""

from pathlib import Path

import pytest

from knowledge.agent import tools as agent_tools
from knowledge.settings import load_settings
from knowledge.storage import database

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_repository_config_loads_with_spec_defaults():
    settings = load_settings(REPO_ROOT / "config" / "settings.yaml")
    assert settings.paths.articles_dir == Path("articles")
    assert settings.paths.concepts_dir == Path("concepts")
    assert settings.paths.database_path == Path("data/knowledge.db")
    assert settings.paths.embeddings_path == Path("data/embeddings.npy")
    assert settings.paths.concepts_config == Path("config/concepts.yaml")
    assert settings.chunking.target_tokens == 190
    assert settings.chunking.overlap_tokens == 30
    assert settings.chunking.max_tokens == 256
    assert settings.chunking.min_tokens == 20
    assert settings.extraction.spacy_model == "en_core_web_sm"
    assert settings.extraction.max_candidate_noun_phrases == 20
    assert settings.embeddings.model_name == "sentence-transformers/all-MiniLM-L6-v2"
    assert settings.embeddings.device == "cpu"
    assert settings.relationships.related_to.minimum_semantic_similarity == 0.58
    assert settings.relationships.related_to.overlap_rule.minimum_semantic_similarity == 0.55
    assert settings.relationships.related_to.overlap_rule.minimum_idf_sum == 2.5
    assert settings.relationships.related_to.multi_concept_rule.minimum_semantic_similarity == 0.45
    assert settings.relationships.related_to.multi_concept_rule.minimum_shared_concepts == 3
    assert settings.relationships.related_to.multi_concept_rule.minimum_idf_sum == 2.5
    assert settings.relationships.shares_concept.minimum_idf_sum == 1.2
    assert settings.relationships.shares_concept.minimum_specific_concepts == 2
    assert settings.relationships.concepts.salient_min_count == 2
    assert settings.relationships.concepts.generic_df_ratio == 0.5
    assert settings.relationships.similar_to.minimum_chunk_similarity == 0.5
    assert settings.relationships.similar_to.minimum_article_similarity == 0.55
    assert settings.relationships.top_k_chunk_matches == 3
    assert settings.export.related_top_n == 10
    assert settings.pipeline.processing_version == "v4"
    assert tuple(settings.paths.exclude_dirs) == ("evals",)
    assert settings.traversal.max_hops == 4
    assert settings.traversal.max_concept_degree == 50
    assert settings.features.phase4_agent_tools is False


def test_committed_settings_refuse_agent_tools():
    settings = load_settings(REPO_ROOT / "config" / "settings.yaml")
    conn = database.connect(":memory:")
    try:
        with pytest.raises(RuntimeError, match="phase4_agent_tools"):
            agent_tools.search_articles(conn, settings, "Kafka")
    finally:
        conn.close()


def test_chunking_accepts_spec_key_aliases(tmp_path):
    config = tmp_path / "settings.yaml"
    config.write_text(
        "chunking:\n  chunk_size: 120\n  chunk_overlap: 15\n  max_tokens: 200\n",
        encoding="utf-8",
    )
    settings = load_settings(config)
    assert settings.chunking.target_tokens == 120
    assert settings.chunking.overlap_tokens == 15
    assert settings.chunking.max_tokens == 200


def test_unknown_yaml_keys_are_ignored(tmp_path):
    config = tmp_path / "settings.yaml"
    config.write_text(
        "chunking:\n  target_tokens: 100\n  not_a_real_key: 42\npaths:\n  articles_dir: docs\n",
        encoding="utf-8",
    )
    settings = load_settings(config)
    assert settings.chunking.target_tokens == 100
    assert settings.chunking.overlap_tokens == 30  # default preserved
    assert settings.paths.articles_dir == Path("docs")
