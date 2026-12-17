"""The ideas command: graph-currency refusal and the empty-library report.

`knowledge ideas` never re-ingests: it proposes Ideas only from a graph that
matches the Articles on disk. A missing database, a path or hash mismatch,
a processing-version mismatch, or a build that never finished (per-Article
state missing, stale, or short of the seven pipeline stages) refuses the run
without writing anything — the currency error even when --agent is also
missing or unknown; a current empty library writes an Idea report that says
no Articles were found (and names the Agent) and skips the ask.
"""

import json
import sqlite3

import pytest

from knowledge import cli
from knowledge.ideas import artifacts
from knowledge.ideas.gate import check_graph_currency
from knowledge.settings import IdeasSettings, PipelineSettings

from corpus_constants import ARTICLE_A, ARTICLE_B


@pytest.fixture
def populated_with_ideas(populated, config_file):
    """A current graph over the synthetic corpus plus a matching CLI config."""
    return populated, config_file


def _reconnect_state(settings, sql: str, parameters: tuple = ()) -> None:
    """Apply one UPDATE/DELETE to processing_state, as a crashed build would."""
    conn = sqlite3.connect(settings.paths.database_path)
    try:
        conn.execute(sql, parameters)
        conn.commit()
    finally:
        conn.close()


def _write_previous_artifacts(settings):
    """A previous run's artifacts that a refused run must leave in place."""
    out = settings.ideas.output_dir
    out.mkdir(parents=True, exist_ok=True)
    (out / artifacts.REPORT_NAME).write_text("# Idea Report\n\nprevious\n", encoding="utf-8")
    (out / artifacts.IDEAS_NAME).write_text("[]\n", encoding="utf-8")
    (out / artifacts.HISTORY_NAME).write_text('{"ideas": []}\n', encoding="utf-8")
    return out


def test_missing_database_refuses_and_says_run_pipeline(settings, config_file, capsys):
    assert cli.main(["--config", str(config_file), "ideas"]) == 1
    err = capsys.readouterr().err
    assert "not current" in err
    assert "knowledge run" in err
    assert not settings.ideas.output_dir.exists()


def test_article_changed_since_last_graph_run_refuses(
    populated_with_ideas, article_snapshot, capsys
):
    settings, config_file = populated_with_ideas
    out = _write_previous_artifacts(settings)
    before = article_snapshot(settings)

    (settings.paths.articles_dir / ARTICLE_A).write_text(
        (settings.paths.articles_dir / ARTICLE_A).read_text(encoding="utf-8")
        + "\nEdited after the graph run.\n",
        encoding="utf-8",
    )

    assert cli.main(["--config", str(config_file), "ideas"]) == 1
    err = capsys.readouterr().err
    assert "article changed since the last graph run" in err
    assert "knowledge run" in err
    # Writes nothing: the previous artifacts stay exactly as they were.
    assert (out / artifacts.REPORT_NAME).read_text(encoding="utf-8") == "# Idea Report\n\nprevious\n"
    assert (out / artifacts.IDEAS_NAME).exists()
    assert (out / artifacts.HISTORY_NAME).exists()
    assert not (out / artifacts.RUN_STATE_NAME).exists()
    # Source Articles stay unchanged apart from the one edit the test made.
    after = article_snapshot(settings)
    del after[ARTICLE_A]
    assert after == {k: v for k, v in before.items() if k != ARTICLE_A}


def test_article_added_since_last_graph_run_refuses(populated_with_ideas, capsys):
    settings, config_file = populated_with_ideas
    _write_previous_artifacts(settings)

    (settings.paths.articles_dir / "new-article.md").write_text(
        "---\ntitle: New\n---\n\n# New\n\nFresh text.\n", encoding="utf-8"
    )

    assert cli.main(["--config", str(config_file), "ideas"]) == 1
    err = capsys.readouterr().err
    assert "article on disk is not in the graph" in err
    assert (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8") == (
        "# Idea Report\n\nprevious\n"
    )


def test_article_removed_since_last_graph_run_refuses(populated_with_ideas, capsys):
    settings, config_file = populated_with_ideas
    _write_previous_artifacts(settings)

    (settings.paths.articles_dir / ARTICLE_B).unlink()

    assert cli.main(["--config", str(config_file), "ideas"]) == 1
    err = capsys.readouterr().err
    assert "article in the graph is missing from disk" in err


def test_completed_graph_build_is_current(populated):
    """A build that recorded every pipeline stage for every Article is current."""
    currency = check_graph_currency(populated)
    assert currency.current, currency.reasons


def test_build_crashed_before_embeddings_is_not_current(populated):
    """Article ingestion commits hashes and versions before the graph-wide
    stages; a build that crashed after stage 4 carries per-Article state
    short of the seven stages, and the gate must refuse."""
    _reconnect_state(
        populated,
        "UPDATE processing_state SET stages_completed = ?",
        (json.dumps(["1", "2", "3", "4"]),),
    )

    currency = check_graph_currency(populated)
    assert not currency.current
    assert any("did not complete every pipeline stage" in reason for reason in currency.reasons)


def test_state_hash_drifted_from_article_is_not_current(populated):
    """A state row whose hash no longer matches its Article row means the
    Article was re-ingested and the build never finished; refuse."""
    _reconnect_state(
        populated,
        "UPDATE processing_state SET content_hash = 'deadbeef' WHERE path = ?",
        (ARTICLE_A,),
    )

    currency = check_graph_currency(populated)
    assert not currency.current
    assert any(
        "processing state does not match the stored article" in reason
        for reason in currency.reasons
    )


def test_article_without_processing_state_is_not_current(populated):
    _reconnect_state(populated, "DELETE FROM processing_state WHERE path = ?", (ARTICLE_B,))

    currency = check_graph_currency(populated)
    assert not currency.current
    assert any("has no processing state" in reason for reason in currency.reasons)


def test_crashed_build_refuses_the_ideas_command(
    populated_with_ideas, article_snapshot, capsys
):
    """End to end: an incomplete build refuses `knowledge ideas` and points at
    the one command that finishes the graph."""
    settings, config_file = populated_with_ideas
    _write_previous_artifacts(settings)
    before = article_snapshot(settings)
    _reconnect_state(
        settings,
        "UPDATE processing_state SET stages_completed = ?",
        (json.dumps(["1", "2", "3", "4"]),),
    )

    assert cli.main(["--config", str(config_file), "ideas", "--agent", "zai"]) == 1
    err = capsys.readouterr().err
    assert "did not complete every pipeline stage" in err
    assert "knowledge run" in err
    assert article_snapshot(settings) == before


def test_processing_version_mismatch_refuses_and_writes_nothing(
    populated_with_ideas, make_custom_settings, article_snapshot, capsys
):
    settings, _ = populated_with_ideas
    _write_previous_artifacts(settings)

    changed = make_custom_settings(pipeline=PipelineSettings(processing_version="v2"))
    from conftest import write_config_file

    other_config = write_config_file(changed)

    assert cli.main(["--config", str(other_config), "ideas"]) == 1
    err = capsys.readouterr().err
    assert "processing version 'v1' does not match the configured 'v2'" in err
    assert (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8") == (
        "# Idea Report\n\nprevious\n"
    )
    assert article_snapshot(settings)  # sanity: the corpus is still there


def test_current_empty_graph_writes_no_articles_report(
    settings, config_file, run_pipeline_fn, nlp, fake_encode, tokenizer, capsys
):
    settings.paths.articles_dir.mkdir(parents=True, exist_ok=True)
    run_pipeline_fn(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)

    assert cli.main(["--config", str(config_file), "ideas", "--agent", "zai"]) == 0
    out = capsys.readouterr().out
    assert "No Articles were found" in out
    report = settings.ideas.output_dir / artifacts.REPORT_NAME
    assert report.exists()
    text = report.read_text(encoding="utf-8")
    assert text.splitlines()[0] == "# Idea Report"
    assert text.splitlines()[1] == "Agent: z.ai"
    assert text.count("Agent: z.ai") == 1
    assert "No Articles were found." in text
    # The ask was skipped; the run wrote no other artifacts.
    assert not (settings.ideas.output_dir / artifacts.IDEAS_NAME).exists()
    assert not (settings.ideas.output_dir / artifacts.RUN_STATE_NAME).exists()


def test_empty_graph_with_missing_agent_still_refuses(
    settings, config_file, run_pipeline_fn, nlp, fake_encode, tokenizer, capsys
):
    """--agent is required even when the graph is current but empty."""
    settings.paths.articles_dir.mkdir(parents=True, exist_ok=True)
    run_pipeline_fn(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)

    assert cli.main(["--config", str(config_file), "ideas"]) == 1
    err = capsys.readouterr().err
    assert "--agent" in err
    assert "zai" in err
    assert "No Ideas were written" in err
    assert not settings.ideas.output_dir.exists()


@pytest.mark.parametrize("agent", ["", "ollama"])
def test_missing_or_unknown_agent_refuses_before_any_ask(
    populated_with_ideas, article_snapshot, capsys, agent
):
    """A missing or unknown --agent refuses before any completion: it names
    the accepted values (zai and grok), says that no Ideas were written, and
    leaves previous artifacts in place."""
    settings, config_file = populated_with_ideas
    out = _write_previous_artifacts(settings)
    before = article_snapshot(settings)

    argv = ["--config", str(config_file), "ideas"]
    if agent:
        argv += ["--agent", agent]
    assert cli.main(argv) == 1
    err = capsys.readouterr().err
    assert "zai" in err and "grok" in err
    assert "No Ideas were written" in err
    if agent:
        assert f"Unknown Agent '{agent}'" in err
    # Previous artifacts stay exactly as they were; no Agent was asked.
    assert (out / artifacts.REPORT_NAME).read_text(encoding="utf-8") == "# Idea Report\n\nprevious\n"
    assert (out / artifacts.IDEAS_NAME).exists()
    assert (out / artifacts.HISTORY_NAME).exists()
    assert not (out / artifacts.RUN_STATE_NAME).exists()
    assert article_snapshot(settings) == before


@pytest.mark.parametrize("subdir", ["", "nested"])
def test_output_dir_at_or_inside_articles_dir_is_rejected(
    populated_with_ideas, make_custom_settings, capsys, subdir
):
    settings, _ = populated_with_ideas
    bad_output = settings.paths.articles_dir / subdir if subdir else settings.paths.articles_dir
    changed = make_custom_settings(ideas=IdeasSettings(output_dir=bad_output))
    from conftest import write_config_file

    config = write_config_file(changed)

    assert cli.main(["--config", str(config), "ideas"]) == 1
    err = capsys.readouterr().err
    assert "must be outside the articles directory" in err
    # Refused before any write: no artifact landed in the articles directory.
    assert not (bad_output / artifacts.REPORT_NAME).exists()
