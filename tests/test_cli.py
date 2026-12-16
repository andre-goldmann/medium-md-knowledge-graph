"""CLI: knowledge run / report / export."""

import shutil
import sqlite3

import pytest

from knowledge import cli

ARTICLE_A_STEM = "building-event-driven-microservices"


class _FakeTokenizer:
    def encode(self, text, add_special_tokens=False):
        return list(range(len(text.split())))


class _FakeModel:
    """Duck-typed SentenceTransformer: .encode plus a .tokenizer attribute."""

    def __init__(self, encode_fn):
        self._encode_fn = encode_fn
        self.tokenizer = _FakeTokenizer()

    def encode(self, texts, batch_size=None, normalize_embeddings=None, convert_to_numpy=None):
        return self._encode_fn(texts)


@pytest.fixture
def fake_cli_model(monkeypatch, fake_encode):
    model = _FakeModel(fake_encode)
    monkeypatch.setattr(cli, "build_model", lambda settings: model)
    return model


@pytest.fixture(autouse=True)
def cli_injects_blank_nlp(monkeypatch, nlp, fake_encode, tokenizer):
    """CLI tests must not require the optional en_core_web_sm download."""
    from knowledge.graph import builder as builder_module

    original = builder_module.run_pipeline

    def run_pipeline(settings, **kwargs):
        kwargs.setdefault("nlp", nlp)
        kwargs.setdefault("encode_fn", fake_encode)
        kwargs.setdefault("tokenizer", tokenizer)
        return original(settings, **kwargs)

    monkeypatch.setattr(cli, "run_pipeline", run_pipeline)


def test_run_command_executes_all_stages(settings, corpus, config_file, fake_cli_model, capsys):
    assert cli.main(["--config", str(config_file), "run"]) == 0
    out = capsys.readouterr().out
    assert "Processed 4 article(s) (0 unchanged, 0 removed)" in out
    assert settings.paths.database_path.exists()
    assert settings.paths.embeddings_path.exists()
    assert (settings.paths.concepts_dir / "apache-kafka.md").exists()
    assert (export_related(settings) / f"{ARTICLE_A_STEM}.md").exists()


def export_related(settings):
    from knowledge.graph.builder import export_related_dir

    return export_related_dir(settings)


def test_second_run_processes_zero_and_force_reprocesses(
    settings, corpus, config_file, fake_cli_model, capsys
):
    assert cli.main(["--config", str(config_file), "run"]) == 0
    assert cli.main(["--config", str(config_file), "run"]) == 0
    out = capsys.readouterr().out
    assert "Processed 0 article(s) (4 unchanged, 0 removed)" in out
    assert cli.main(["--config", str(config_file), "run", "--force"]) == 0
    out = capsys.readouterr().out
    assert "Processed 4 article(s) (0 unchanged, 0 removed)" in out


def test_report_command_prints_ranked_report(
    settings, corpus, config_file, fake_cli_model, capsys
):
    assert cli.main(["--config", str(config_file), "run"]) == 0
    capsys.readouterr()
    assert cli.main(["--config", str(config_file), "report", ARTICLE_A_STEM]) == 0
    out = capsys.readouterr().out
    assert "# Related articles: Building Event-Driven Microservices" in out
    assert "[[articles/streaming-data-with-apache-kafka|Streaming Data with Apache Kafka]]" in out
    assert "## Related articles (RELATED_TO)" in out


def test_report_without_database_exits_nonzero(settings, config_file, capsys):
    assert cli.main(["--config", str(config_file), "report", "anything"]) == 1
    assert "knowledge run" in capsys.readouterr().err


def test_report_unknown_article_exits_nonzero(
    settings, corpus, config_file, fake_cli_model, capsys
):
    assert cli.main(["--config", str(config_file), "run"]) == 0
    capsys.readouterr()
    assert cli.main(["--config", str(config_file), "report", "does-not-exist"]) == 1
    assert "no article matches" in capsys.readouterr().err


def test_export_without_database_exits_nonzero(settings, config_file, capsys):
    assert cli.main(["--config", str(config_file), "export"]) == 1
    assert "knowledge run" in capsys.readouterr().err


def test_export_regenerates_views_without_rerunning_stages(
    settings, corpus, config_file, fake_cli_model, capsys
):
    assert cli.main(["--config", str(config_file), "run"]) == 0
    capsys.readouterr()

    conn = sqlite3.connect(settings.paths.database_path)
    before = conn.execute("SELECT path, updated_at FROM processing_state ORDER BY path").fetchall()
    conn.close()

    shutil.rmtree(settings.paths.concepts_dir)
    shutil.rmtree(export_related(settings))

    assert cli.main(["--config", str(config_file), "export"]) == 0
    out = capsys.readouterr().out
    assert "Wrote" in out and "concept page(s)" in out
    assert (settings.paths.concepts_dir / "apache-kafka.md").exists()
    assert (export_related(settings) / f"{ARTICLE_A_STEM}.md").exists()

    conn = sqlite3.connect(settings.paths.database_path)
    after = conn.execute("SELECT path, updated_at FROM processing_state ORDER BY path").fetchall()
    conn.close()
    assert before == after  # no stage was re-run


def _write_pairs_jsonl(tmp_path, rows):
    import json

    path = tmp_path / "pairs.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")
    return path


def _pair_row(pair_id, file_a, file_b, label, shared_concepts=()):
    return {
        "id": pair_id,
        "article_a": {"file": file_a, "post_id": "aaa", "title": "A"},
        "article_b": {"file": file_b, "post_id": "bbb", "title": "B"},
        "label": label,
        "evidence_a": [],
        "evidence_b": [],
        "shared_concepts": list(shared_concepts),
        "hard_negative": False,
    }


def test_verify_command_passes_connection_validity(
    benchmark_populated, config_file, tmp_path, capsys
):
    pairs = _write_pairs_jsonl(
        tmp_path,
        [
            _pair_row(
                "t-001",
                "building-event-driven-microservices.md",
                "streaming-data-with-apache-kafka.md",
                "strongly_related",
                shared_concepts=["Apache Kafka"],
            ),
            _pair_row(
                "t-002",
                "benchmark/cooking-soup-01.md",
                "benchmark/hiking-trail-01.md",
                "unrelated",
            ),
        ],
    )

    assert cli.main(["--config", str(config_file), "verify", "--pairs", str(pairs)]) == 0
    out = capsys.readouterr().out
    assert "answer faithfulness: NOT RUN" in out
    assert "connection validity: PASS (2/2 pairs)" in out
    assert "Verifying 2 pair(s)" in out


def test_verify_command_fails_when_graph_contradicts_labels(
    benchmark_populated, config_file, tmp_path, capsys
):
    # The graph links these two articles; labeling them unrelated must fail.
    pairs = _write_pairs_jsonl(
        tmp_path,
        [
            _pair_row(
                "t-001",
                "building-event-driven-microservices.md",
                "streaming-data-with-apache-kafka.md",
                "unrelated",
            )
        ],
    )

    assert cli.main(["--config", str(config_file), "verify", "--pairs", str(pairs)]) == 1
    out = capsys.readouterr().out
    assert "connection validity: FAIL (0/1 pairs)" in out
    assert "forbidden same-theme link" in out


def test_verify_command_fails_on_missing_article(
    benchmark_populated, config_file, tmp_path, capsys
):
    pairs = _write_pairs_jsonl(
        tmp_path,
        [_pair_row("t-001", "missing-article.md", "benchmark/cooking-soup-01.md", "unrelated")],
    )

    assert cli.main(["--config", str(config_file), "verify", "--pairs", str(pairs)]) == 1
    out = capsys.readouterr().out
    assert "article not ingested: missing-article.md" in out


def test_verify_command_reports_invalid_pairs_file_cleanly(
    benchmark_populated, config_file, tmp_path, capsys
):
    pairs = _write_pairs_jsonl(
        tmp_path,
        [_pair_row("t-001", "a.md", "b.md", "best_friends")],
    )

    assert cli.main(["--config", str(config_file), "verify", "--pairs", str(pairs)]) == 1
    assert "invalid pairs file" in capsys.readouterr().err
