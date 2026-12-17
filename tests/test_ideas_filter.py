"""The ideas command: the Concept filter.

A Concept name is an exact hit and an alias a close variant, case-insensitively,
and the Idea report records which. Articles outside the filter are listed,
ground no Idea, and never appear inside a Combination. A word that is neither
a name nor an alias — or a concept no Article mentions — selects nothing:
the command says so, lists the Articles, and skips the Agent. Changing the
filter makes the run stale and calls the model, sending unchanged Articles
as briefs and changed Articles in full.
"""

import json

import pytest

from knowledge import cli
from knowledge.ideas import artifacts
from knowledge.ideas.run import run_ideas
from knowledge.settings import IdeasSettings

from corpus_constants import ARTICLE_A, ARTICLE_B, ARTICLE_C, ARTICLE_D

ALL_PATHS = sorted([ARTICLE_A, ARTICLE_B, ARTICLE_C, ARTICLE_D])


class FakeClient:
    def __init__(self, response: str | None = None):
        self.response = response
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        assert self.response is not None
        return self.response


def _model_response(ideas: list[dict], briefs: list[dict] | None = None) -> str:
    return "```json\n" + json.dumps(
        {"ideas": ideas, "briefs": briefs or []}, ensure_ascii=False
    ) + "\n```"


def _raw_idea(name: str, articles: list[str]) -> dict:
    return {
        "name": name,
        "pitch": f"One line for {name}",
        "problem": "Manual work is slow",
        "solution": f"{name} automates it",
        "building_blocks": [],
        "target_group": "Platform teams",
        "monetization": "Subscription",
        "mvp_scope": "CLI",
        "effort": "2 weeks",
        "rating": 4,
        "rating_rationale": "Grounded",
        "articles": articles,
        "platform_fit": "",
    }


def _brief(path: str) -> dict:
    return {
        "path": path,
        "paraphrase": f"Reading of {path}",
        "problem": "The problem",
        "approach": "The approach",
        "mentioned_projects": [],
    }


@pytest.fixture
def ideas_settings(make_custom_settings):
    return lambda **kw: make_custom_settings(
        ideas=IdeasSettings(
            output_dir=make_custom_settings().paths.articles_dir.parent / "out",
            **kw,
        )
    )


def _run(settings, client, *, concepts=(), force=False):
    return run_ideas(
        settings,
        agent="zai",
        force=force,
        concept_filter=concepts,
        client_factory=lambda agent: client,
    )


def test_filter_records_exact_and_close_variant_hits(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(_model_response([_raw_idea("DDD Tool", [ARTICLE_A])]))

    assert _run(settings, client, concepts=("Domain-Driven Design", "kafka")) == 0

    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "## Concept filter" in report
    assert "'Domain-Driven Design' matched the concept Domain-Driven Design (exact hit)" in report
    assert "'kafka' matched the concept Apache Kafka via alias (close variant)" in report
    assert "## Articles outside the filter (ground no Idea)" in report
    assert f"`{ARTICLE_C}`" in report
    assert f"`{ARTICLE_D}`" in report


def test_filter_matching_is_case_insensitive(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(_model_response([_raw_idea("Kafka Tool", [ARTICLE_A])]))

    assert _run(settings, client, concepts=("KAFKA", "aPaChE KaFkA")) == 0
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "'KAFKA' matched the concept Apache Kafka via alias (close variant)" in report
    assert "'aPaChE KaFkA' matched the concept Apache Kafka (exact hit)" in report


def test_filtered_run_marks_eligibility_and_drops_outside_articles(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(
        _model_response(
            [
                _raw_idea("Inside", [ARTICLE_A, ARTICLE_B]),
                _raw_idea("Smuggler", [ARTICLE_A, ARTICLE_C]),  # C is outside the filter
                _raw_idea("Outside", [ARTICLE_D]),
            ]
        )
    )

    assert _run(settings, client, concepts=("kafka",)) == 0

    # The model saw every Article, with eligibility flags.
    payload = json.loads(client.calls[0][1])
    entries = {article["path"]: article for article in payload["articles"]}
    assert set(entries) == set(ALL_PATHS)
    assert entries[ARTICLE_A]["eligible"] is True
    assert entries[ARTICLE_B]["eligible"] is True
    assert entries[ARTICLE_C]["eligible"] is False
    assert entries[ARTICLE_D]["eligible"] is False

    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )["ideas"]
    assert [idea["name"] for idea in ideas_payload] == ["Inside"]

    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "Smuggler: cites an article outside the Concept filter" in report
    assert f"{ARTICLE_C}" in report
    assert "Outside: cites an article outside the Concept filter" in report


def test_combination_cannot_include_an_article_outside_the_filter(populated, ideas_settings):
    """A-C has qualifying evidence, but C is filtered out: no Combination."""
    settings = ideas_settings()
    client = FakeClient(_model_response([_raw_idea("Bridge", [ARTICLE_A, ARTICLE_C])]))

    assert _run(settings, client, concepts=("kafka",)) == 0
    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )["ideas"]
    assert ideas_payload == []
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "Bridge: cites an article outside the Concept filter" in report


def test_unknown_filter_word_selects_nothing_and_skips_the_model(populated, ideas_settings, capsys):
    settings = ideas_settings()
    client = FakeClient(_model_response([_raw_idea("Never", [ARTICLE_A])]))

    assert _run(settings, client, concepts=("typooo",)) == 0
    out = capsys.readouterr().out
    assert "'typooo' matched no concept name or alias" in out
    assert "Articles in the graph:" in out
    assert f"- Building Event-Driven Microservices (`{ARTICLE_A}`)" in out
    assert "The Agent was skipped and nothing was written." in out
    assert client.calls == []
    assert not (settings.ideas.output_dir / artifacts.IDEAS_NAME).exists()
    assert not (settings.ideas.output_dir / artifacts.REPORT_NAME).exists()


def test_filter_word_matching_a_concept_no_article_mentions_skips_the_model(
    populated, ideas_settings, capsys
):
    settings = ideas_settings()
    client = FakeClient(_model_response([_raw_idea("Never", [ARTICLE_A])]))

    # 'Claude Code' is in the vocabulary but no fixture Article mentions it.
    assert _run(settings, client, concepts=("Claude Code",)) == 0
    out = capsys.readouterr().out
    assert "matched concept(s) Claude Code that no Article mentions" in out
    assert "The Agent was skipped and nothing was written." in out
    assert client.calls == []


def test_changing_the_filter_calls_the_model_with_briefs(populated, ideas_settings):
    settings = ideas_settings()

    first = FakeClient(
        _model_response([_raw_idea("First", [ARTICLE_A])], [_brief(path) for path in ALL_PATHS])
    )
    assert _run(settings, first) == 0

    second = FakeClient(_model_response([_raw_idea("Kafka Idea", [ARTICLE_B])]))
    assert _run(settings, second, concepts=("kafka",)) == 0
    assert len(second.calls) == 1

    payload = json.loads(second.calls[0][1])
    entries = {article["path"]: article for article in payload["articles"]}
    # Nothing else changed: every Article goes as its brief, eligibility flagged.
    for path in ALL_PATHS:
        assert entries[path]["content"] == "brief"
        assert entries[path]["brief"]["paraphrase"] == f"Reading of {path}"
    assert entries[ARTICLE_A]["eligible"] is True
    assert entries[ARTICLE_D]["eligible"] is False

    state = json.loads(
        (settings.ideas.output_dir / artifacts.RUN_STATE_NAME).read_text(encoding="utf-8")
    )
    assert state["concept_filter"] == ["kafka"]


def test_filtered_run_sends_changed_articles_in_full(populated, ideas_settings, run_pipeline_fn, nlp, fake_encode, tokenizer):
    settings = ideas_settings()
    first = FakeClient(
        _model_response([_raw_idea("First", [ARTICLE_A])], [_brief(path) for path in ALL_PATHS])
    )
    assert _run(settings, first) == 0

    edited = (settings.paths.articles_dir / ARTICLE_B).read_text(encoding="utf-8") + "\nAnother Kafka sentence.\n"
    (settings.paths.articles_dir / ARTICLE_B).write_text(edited, encoding="utf-8")
    run_pipeline_fn(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)

    second = FakeClient(
        _model_response([_raw_idea("Kafka Idea", [ARTICLE_B])], [_brief(ARTICLE_B)])
    )
    assert _run(settings, second, concepts=("kafka",)) == 0
    payload = json.loads(second.calls[0][1])
    entries = {article["path"]: article for article in payload["articles"]}
    assert entries[ARTICLE_B]["content"] == "full_text"
    assert "Another Kafka sentence." in entries[ARTICLE_B]["text"]
    assert entries[ARTICLE_A]["content"] == "brief"


def _article(title: str, body: str, *, published: str = "2026-06-01") -> str:
    return (
        f'---\ntitle: "{title}"\npublished_at: "{published}"\n---\n\n'
        f"# {title}\n\n{body}\n"
    )


def _eligible_paths(client) -> dict[str, bool]:
    payload = json.loads(client.calls[0][1])
    return {article["path"]: article["eligible"] for article in payload["articles"]}


def test_singular_of_a_multi_word_concept_makes_the_article_eligible(
    settings, ideas_settings, run_pipeline_fn, nlp, fake_encode, tokenizer
):
    """AI Agent mentions AI Agents; a bare agent, a shortened single-word stem,
    and a hit inside a longer token or a path do not."""
    articles = {
        "personal-ai-agent.md": _article("Personal AI Agent", "A Personal AI Agent keeps the notes."),
        "hyphenated-agents.md": _article("Hyphenated", "Teams ship AI-Agents for support."),
        "possessive-agent.md": _article("Possessive", "The AI Agent's memory stays local."),
        "plural-agents.md": _article("Plural", "AI agents share one history."),
        "bare-agent.md": _article("Bare", "We asked an agent once and stopped."),
        "kubernetes.md": _article("Kubernetes", "Kubernetes runs the cluster."),
        "short-stem.md": _article("Short stem", "Kubernete is not a platform."),
        "longer-token.md": _article("Longer token", "The XAI Agents club meets on Fridays."),
        "url-path.md": _article(
            "URL path",
            "See https://example.com/ai-agents/docs and open notes/ai-agents.md later.",
        ),
    }
    settings.paths.articles_dir.mkdir(parents=True, exist_ok=True)
    for name, text in articles.items():
        (settings.paths.articles_dir / name).write_text(text, encoding="utf-8")
    run_pipeline_fn(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)

    configured = ideas_settings()
    client = FakeClient(_model_response([_raw_idea("Grounded", ["personal-ai-agent.md"])]))
    assert _run(configured, client, concepts=("AI agents",)) == 0

    eligible = _eligible_paths(client)
    assert eligible["personal-ai-agent.md"] is True
    assert eligible["hyphenated-agents.md"] is True
    assert eligible["possessive-agent.md"] is True
    assert eligible["plural-agents.md"] is True
    assert eligible["bare-agent.md"] is False
    assert eligible["kubernetes.md"] is False
    assert eligible["short-stem.md"] is False
    assert eligible["longer-token.md"] is False
    assert eligible["url-path.md"] is False

    report = (configured.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "Grounded" in report


def test_typed_singular_that_is_not_a_name_or_alias_selects_nothing(
    settings, ideas_settings, run_pipeline_fn, nlp, fake_encode, tokenizer, capsys
):
    settings.paths.articles_dir.mkdir(parents=True, exist_ok=True)
    (settings.paths.articles_dir / "personal-ai-agent.md").write_text(
        _article("Personal AI Agent", "A Personal AI Agent keeps the notes."),
        encoding="utf-8",
    )
    (settings.paths.articles_dir / "kubernetes.md").write_text(
        _article("Kubernetes", "Kubernetes runs the cluster."),
        encoding="utf-8",
    )
    (settings.paths.articles_dir / "short-stem.md").write_text(
        _article("Short stem", "Kubernete is not a platform."),
        encoding="utf-8",
    )
    run_pipeline_fn(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)

    configured = ideas_settings()
    client = FakeClient(_model_response([_raw_idea("Never", ["personal-ai-agent.md"])]))
    assert _run(configured, client, concepts=("AI Agent",)) == 0
    out = capsys.readouterr().out
    assert "'AI Agent' matched no concept name or alias" in out
    assert client.calls == []

    stem = FakeClient(_model_response([_raw_idea("Cluster", ["kubernetes.md"])]))
    assert _run(configured, stem, concepts=("Kubernetes",), force=True) == 0
    eligible = _eligible_paths(stem)
    assert eligible["kubernetes.md"] is True
    assert eligible["short-stem.md"] is False
    assert eligible["personal-ai-agent.md"] is False


def test_ideas_command_concept_flag_via_cli(
    populated, ideas_settings, monkeypatch, capsys
):
    settings = ideas_settings()
    from conftest import write_config_file
    from knowledge.ideas import client as client_module

    config = write_config_file(settings)
    fake = FakeClient(_model_response([_raw_idea("CLI Filtered", [ARTICLE_A])]))

    class _FakePi:
        def __init__(self, *, model, timeout):
            assert model == "glm-5.4"

        def complete(self, system, user):
            return fake.complete(system, user)

    monkeypatch.setattr(client_module, "PiClient", _FakePi)

    assert cli.main(["--config", str(config), "ideas", "--agent", "zai", "--concept", "kafka"]) == 0
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "'kafka' matched the concept Apache Kafka via alias (close variant)" in report
    assert "CLI Filtered" in report
    payload = json.loads(fake.calls[0][1])
    entries = {article["path"]: article for article in payload["articles"]}
    assert entries[ARTICLE_C]["eligible"] is False
