"""Pipeline settings loaded from config/settings.yaml."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, get_type_hints

import yaml


@dataclass(frozen=True)
class PathsSettings:
    articles_dir: Path = Path("articles")
    concepts_dir: Path = Path("concepts")
    vault_dir: Path = Path("vault")
    database_path: Path = Path("data/knowledge.db")
    embeddings_path: Path = Path("data/embeddings.npy")
    concepts_config: Path = Path("config/concepts.yaml")
    corpus_vocabulary_config: Path = Path("config/corpus-vocabulary.yaml")
    exclude_dirs: tuple[str, ...] = ("evals",)


@dataclass(frozen=True)
class ChunkingSettings:
    target_tokens: int = 190
    overlap_tokens: int = 30
    max_tokens: int = 256
    min_tokens: int = 20


@dataclass(frozen=True)
class ExtractionSettings:
    spacy_model: str = "en_core_web_sm"
    max_candidate_noun_phrases: int = 20


@dataclass(frozen=True)
class EmbeddingsSettings:
    model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    device: str = "cpu"
    batch_size: int = 16
    normalize: bool = True


@dataclass(frozen=True)
class ConceptAnalysisSettings:
    # A concept is salient when mentioned at least this often in one article
    # or mentioned in a heading; single passing mentions never drive edges.
    salient_min_count: int = 2
    # A concept is generic when it appears in more than this share of all
    # articles (df/N); generic concepts never drive RELATED_TO edges.
    generic_df_ratio: float = 0.5


@dataclass(frozen=True)
class SharesConceptSettings:
    # SHARE edges need specific (non-generic) shared concepts with either
    # enough IDF weight or several concepts.
    minimum_idf_sum: float = 1.2
    minimum_specific_concepts: int = 2


@dataclass(frozen=True)
class OverlapRuleSettings:
    # specific_concepts_plus_similarity: moderate similarity plus enough IDF
    # weight of shared specific concepts.
    minimum_semantic_similarity: float = 0.55
    minimum_idf_sum: float = 2.5


@dataclass(frozen=True)
class MultiConceptRuleSettings:
    # multi_concept_overlap: lower similarity but several specific shared
    # concepts with sufficient IDF weight.
    minimum_semantic_similarity: float = 0.45
    minimum_shared_concepts: int = 3
    minimum_idf_sum: float = 2.5


@dataclass(frozen=True)
class RelatedToSettings:
    # Tiered RELATED_TO synthesis, calibrated on the labeled-pair benchmark:
    # strong semantic similarity alone, or moderate similarity plus weighted
    # specific-concept overlap (see graph/relationships.py).
    minimum_semantic_similarity: float = 0.58
    overlap_rule: OverlapRuleSettings = OverlapRuleSettings()
    multi_concept_rule: MultiConceptRuleSettings = MultiConceptRuleSettings()


@dataclass(frozen=True)
class SimilarToSettings:
    minimum_chunk_similarity: float = 0.5
    # Calibrated on the labeled-pair benchmark (MiniLM top-3 chunk-match mean;
    # observed maximum ~0.69): 0.55 keeps genuinely similar article pairs.
    minimum_article_similarity: float = 0.55


@dataclass(frozen=True)
class RelationshipsSettings:
    top_k_chunk_matches: int = 3
    concepts: ConceptAnalysisSettings = ConceptAnalysisSettings()
    shares_concept: SharesConceptSettings = SharesConceptSettings()
    related_to: RelatedToSettings = RelatedToSettings()
    similar_to: SimilarToSettings = SimilarToSettings()


@dataclass(frozen=True)
class ExportSettings:
    related_top_n: int = 10


@dataclass(frozen=True)
class PipelineSettings:
    processing_version: str = "v3"


@dataclass(frozen=True)
class TraversalSettings:
    max_hops: int = 4
    max_concept_degree: int = 50


@dataclass(frozen=True)
class FeaturesSettings:
    phase4_agent_tools: bool = False


@dataclass(frozen=True)
class IdeasSettings:
    """The ideas command: a configured local model proposes product Ideas
    grounded in the current graph.

    No model name is baked in: the developer configures endpoint and model.
    A missing endpoint or model name makes the command refuse before any
    Article text is sent.
    """

    model_endpoint: str = ""  # local OpenAI-compatible base URL, e.g. http://localhost:11434/v1
    model_name: str = ""  # chosen by the developer; empty refuses the run
    output_dir: Path = Path("local-medium-out")
    language: str = "en"  # report language: "en" or "de"
    max_ideas: int = 15
    platform_description: str = (
        "the existing sales platform of about 25 Spring Boot services and 2 Angular frontends"
    )
    request_timeout_seconds: int = 600


@dataclass(frozen=True)
class Settings:
    paths: PathsSettings = PathsSettings()
    chunking: ChunkingSettings = ChunkingSettings()
    extraction: ExtractionSettings = ExtractionSettings()
    embeddings: EmbeddingsSettings = EmbeddingsSettings()
    relationships: RelationshipsSettings = RelationshipsSettings()
    export: ExportSettings = ExportSettings()
    pipeline: PipelineSettings = PipelineSettings()
    traversal: TraversalSettings = TraversalSettings()
    features: FeaturesSettings = FeaturesSettings()
    ideas: IdeasSettings = IdeasSettings()


def _build(cls: type, raw: Any):
    """Instantiate a frozen dataclass from a YAML mapping, keeping defaults.

    Nested settings dataclasses (e.g. RelationshipsSettings.related_to) are
    built recursively so every settings attribute exposes typed fields.
    """
    if raw is None:
        return cls()
    if not isinstance(raw, dict):
        return cls()
    hints = get_type_hints(cls)
    fields = cls.__dataclass_fields__  # type: ignore[attr-defined]
    kwargs = {}
    for name, value in dict(raw).items():
        if name not in fields:
            continue
        nested = hints.get(name)
        if dataclasses.is_dataclass(nested) and isinstance(value, dict):
            kwargs[name] = _build(nested, value)
        else:
            kwargs[name] = value
    return cls(**kwargs)


def _normalize_chunking_raw(raw: Any) -> Any:
    """Accept SPEC §8 names (chunk_size, chunk_overlap) as aliases for pipeline keys."""
    if raw is None or not isinstance(raw, dict):
        return raw
    mapping = dict(raw)
    if "chunk_size" in mapping:
        mapping.setdefault("target_tokens", mapping.pop("chunk_size"))
    if "chunk_overlap" in mapping:
        mapping.setdefault("overlap_tokens", mapping.pop("chunk_overlap"))
    return mapping


def load_settings(config_path: str | Path) -> Settings:
    """Load pipeline settings from a YAML file.

    Relative paths stay relative and are resolved against the current working
    directory by the caller (the CLI), so the config file can live anywhere.
    """
    config_path = Path(config_path)
    with config_path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}

    paths = _build(PathsSettings, raw.get("paths"))
    paths = replace(
        paths,
        articles_dir=Path(paths.articles_dir),
        concepts_dir=Path(paths.concepts_dir),
        vault_dir=Path(paths.vault_dir),
        database_path=Path(paths.database_path),
        embeddings_path=Path(paths.embeddings_path),
        concepts_config=Path(paths.concepts_config),
        corpus_vocabulary_config=Path(paths.corpus_vocabulary_config),
        exclude_dirs=tuple(paths.exclude_dirs),
    )

    ideas = _build(IdeasSettings, raw.get("ideas"))
    ideas = replace(ideas, output_dir=Path(ideas.output_dir))

    return Settings(
        paths=paths,
        chunking=_build(ChunkingSettings, _normalize_chunking_raw(raw.get("chunking"))),
        extraction=_build(ExtractionSettings, raw.get("extraction")),
        embeddings=_build(EmbeddingsSettings, raw.get("embeddings")),
        relationships=_build(RelationshipsSettings, raw.get("relationships")),
        export=_build(ExportSettings, raw.get("export")),
        pipeline=_build(PipelineSettings, raw.get("pipeline")),
        traversal=_build(TraversalSettings, raw.get("traversal")),
        features=_build(FeaturesSettings, raw.get("features")),
        ideas=ideas,
    )

