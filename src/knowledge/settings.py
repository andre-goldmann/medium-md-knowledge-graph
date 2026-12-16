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
    database_path: Path = Path("data/knowledge.db")
    embeddings_path: Path = Path("data/embeddings.npy")
    concepts_config: Path = Path("config/concepts.yaml")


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
class RelatedToSettings:
    # Calibrated on the 15-article corpus: pair scores max out around 0.76
    # (top-3 chunk-match mean), so 0.60 admits ~1/3 of pairs with evidence.
    minimum_semantic_similarity: float = 0.60
    minimum_shared_concepts: int = 1


@dataclass(frozen=True)
class SimilarToSettings:
    minimum_chunk_similarity: float = 0.5
    # 0.85 was unreachable (max observed pair score 0.76); 0.65 keeps the top
    # ~15% of pairs as SEMANTICALLY_SIMILAR edges.
    minimum_article_similarity: float = 0.65


@dataclass(frozen=True)
class RelationshipsSettings:
    top_k_chunk_matches: int = 3
    related_to: RelatedToSettings = RelatedToSettings()
    similar_to: SimilarToSettings = SimilarToSettings()


@dataclass(frozen=True)
class ExportSettings:
    related_top_n: int = 10


@dataclass(frozen=True)
class PipelineSettings:
    processing_version: str = "v2"


@dataclass(frozen=True)
class TraversalSettings:
    max_hops: int = 4
    max_concept_degree: int = 50


@dataclass(frozen=True)
class FeaturesSettings:
    phase4_agent_tools: bool = False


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
        database_path=Path(paths.database_path),
        embeddings_path=Path(paths.embeddings_path),
        concepts_config=Path(paths.concepts_config),
    )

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
    )

