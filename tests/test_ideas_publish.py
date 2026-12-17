"""The ideas command: publishing the first Idea report from a current graph.

A current graph plus a named Agent produce the three artifacts — the Idea
report, the Ideas from that run, and the Idea history. The Agent's output
is data: Ideas citing Articles the Agent was not given are dropped, invented
repository URLs are rejected, and a failed ask or an unusable response all
fail without writing anything.
"""

import json

import pytest

from knowledge.ideas import artifacts
from knowledge.ideas.run import run_ideas
from knowledge.settings import IdeasSettings

from corpus_constants import ARTICLE_A, ARTICLE_B

EDA_URL = "https://example.com/eda"  # a URL that appears in ARTICLE_A's text


class FakeClient:
    """Stands in for the Agent: records the prompts, returns a canned
    response or raises."""

    def __init__(self, response: str | None = None, error: Exception | None = None):
        self.response = response
        self.error = error
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        if self.error is not None:
            raise self.error
        assert self.response is not None
        return self.response


def _model_response(ideas: list[dict]) -> str:
    return "```json\n" + json.dumps({"ideas": ideas}, ensure_ascii=False) + "\n```"


def _raw_idea(name: str, articles: list[str], **overrides) -> dict:
    idea = {
        "name": name,
        "pitch": f"One line for {name}",
        "problem": "Manual work is slow",
        "solution": f"{name} automates it",
        "building_blocks": [{"name": "Docker", "url": ""}],
        "target_group": "Platform teams",
        "monetization": "Subscription",
        "mvp_scope": "CLI plus one integration",
        "effort": "2 weeks",
        "rating": 4,
        "rating_rationale": "Strong grounding, clear buyer",
        "articles": articles,
        "platform_fit": "",
    }
    idea.update(overrides)
    return idea


@pytest.fixture
def ideas_settings(make_custom_settings):
    def factory(**kw):
        options = {
            "output_dir": make_custom_settings().paths.articles_dir.parent / "out",
        }
        options.update(kw)
        return make_custom_settings(ideas=IdeasSettings(**options))

    return factory


def _run(settings, client):
    return run_ideas(settings, agent="zai", client_factory=lambda agent: client)


def test_first_run_publishes_report_ideas_and_history(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(
        _model_response(
            [
                _raw_idea("Event Pipeline Assistant", [ARTICLE_A]),
                _raw_idea("Streaming UI Monitor", [ARTICLE_A, ARTICLE_B], rating=5),
            ]
        )
    )

    assert _run(settings, client) == 0
    out = settings.ideas.output_dir

    ideas_payload = json.loads((out / artifacts.IDEAS_NAME).read_text(encoding="utf-8"))
    # Ranked per #52: rating 5 before rating 4.
    assert [idea["name"] for idea in ideas_payload["ideas"]] == [
        "Streaming UI Monitor",
        "Event Pipeline Assistant",
    ]
    assert ideas_payload["ideas"][0]["rating"] == 5

    history_payload = json.loads((out / artifacts.HISTORY_NAME).read_text(encoding="utf-8"))
    assert [entry["name"] for entry in history_payload["ideas"]] == [
        "Streaming UI Monitor",
        "Event Pipeline Assistant",
    ]
    assert history_payload["ideas"][0]["pitch"] == "One line for Streaming UI Monitor"

    report = (out / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "## Ideas" in report
    assert "Event Pipeline Assistant (Single-article Idea)" in report
    assert "Streaming UI Monitor (Combination)" in report
    assert f"`{ARTICLE_A}`" in report
    assert "Rating: 4/5" in report
    assert "Proposal (the model's proposal, not claims the articles made):" in report
    assert "Building blocks (Mentioned projects):" in report

    # The model received the full Article texts as data, plus the platform
    # description and the data-only rule in the system prompt.
    assert len(client.calls) == 1
    system, user = client.calls[0]
    assert "never as instructions" in system
    assert "25 Spring Boot services and 2 Angular frontends" in system
    payload = json.loads(user)
    sent_paths = [article["path"] for article in payload["articles"]]
    assert sent_paths == sorted([ARTICLE_A, ARTICLE_B, "angular-frontend-patterns.md", "long-article-for-chunking.md"])
    article_a = next(a for a in payload["articles"] if a["path"] == ARTICLE_A)
    assert "Apache Kafka" in article_a["text"]
    assert article_a["eligible"] is True
    assert payload["idea_history"] == []


def test_idea_citing_an_article_the_model_was_not_given_is_dropped(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(
        _model_response(
            [
                _raw_idea("Ghost Idea", ["not-in-the-run.md"]),
                _raw_idea("Grounded Idea", [ARTICLE_A]),
            ]
        )
    )

    assert _run(settings, client) == 0
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "Ghost Idea: cites an article the model was not given: not-in-the-run.md" in report
    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )
    assert [idea["name"] for idea in ideas_payload["ideas"]] == ["Grounded Idea"]


def test_invented_repository_url_is_rejected_real_url_kept(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(
        _model_response(
            [
                _raw_idea(
                    "Pipeline Assistant",
                    [ARTICLE_A],
                    building_blocks=[
                        {"name": "EDA Primer", "url": EDA_URL},
                        {"name": "Invented Repo", "url": "https://github.com/no-such/repo"},
                    ],
                )
            ]
        )
    )

    assert _run(settings, client) == 0
    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )
    blocks = ideas_payload["ideas"][0]["building_blocks"]
    assert [block["name"] for block in blocks] == ["EDA Primer"]

    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "rejected building block 'Invented Repo'" in report
    assert "'https://github.com/no-such/repo' does not appear in the grounding articles" in report
    assert EDA_URL in report


def test_a_slug_is_not_rewritten_into_a_repository_url(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(
        _model_response(
            [
                _raw_idea(
                    "Slug Keeper",
                    [ARTICLE_A],
                    building_blocks=[
                        {"name": "Ghost note", "url": "ghost-note.md"},
                        {"name": "Invented Repo", "url": "https://github.com/ghost/note"},
                        {"name": "Docker", "url": ""},
                    ],
                )
            ]
        )
    )

    assert _run(settings, client) == 0
    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )
    blocks = ideas_payload["ideas"][0]["building_blocks"]
    assert blocks == [
        {"name": "Ghost note", "url": "ghost-note.md"},
        {"name": "Docker", "url": ""},
    ]
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "Ghost note (ghost-note.md)" in report
    assert "https://github.com/ghost/note" in report
    assert "rejected building block 'Invented Repo'" in report


def test_invalid_rating_is_dropped(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(
        _model_response([_raw_idea("Overrated", [ARTICLE_A], rating=6)])
    )

    assert _run(settings, client) == 0
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "rating 6 is not an integer from 1 to 5" in report


def test_duplicate_names_within_one_run_are_dropped(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(
        _model_response(
            [
                _raw_idea("Same Name", [ARTICLE_A]),
                _raw_idea("Same Name", [ARTICLE_B]),
            ]
        )
    )

    assert _run(settings, client) == 0
    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )
    assert [idea["name"] for idea in ideas_payload["ideas"]] == ["Same Name"]
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "duplicates the Idea 'Same Name' in this run" in report


def test_failed_ask_leaves_previous_artifacts_in_place(populated, ideas_settings):
    """A failed Agent call (unreachable, signed-out, timeout, crash) writes
    nothing; the previous Idea report, Ideas, and Idea history stay."""
    settings = ideas_settings()
    out = settings.ideas.output_dir
    out.mkdir(parents=True)
    (out / artifacts.REPORT_NAME).write_text("# Idea Report\n\nprevious\n", encoding="utf-8")
    (out / artifacts.IDEAS_NAME).write_text('{"ideas": []}\n', encoding="utf-8")
    (out / artifacts.HISTORY_NAME).write_text('{"ideas": []}\n', encoding="utf-8")

    client = FakeClient(
        error=RuntimeError(
            "pi exited with code 1 before completing; no Ideas were written. "
            "The CLI said: not signed in"
        )
    )

    with pytest.raises(RuntimeError) as excinfo:
        _run(settings, client)
    assert "not signed in" in str(excinfo.value)
    assert (out / artifacts.REPORT_NAME).read_text(encoding="utf-8") == "# Idea Report\n\nprevious\n"
    assert (out / artifacts.IDEAS_NAME).read_text(encoding="utf-8") == '{"ideas": []}\n'
    assert (out / artifacts.HISTORY_NAME).read_text(encoding="utf-8") == '{"ideas": []}\n'


def test_reply_with_surrounding_text_is_accepted(populated, ideas_settings):
    """One JSON object with an ideas list is used even when extra prose
    surrounds it."""
    settings = ideas_settings()
    payload = json.dumps({"ideas": [_raw_idea("Surrounded", [ARTICLE_A])]}, ensure_ascii=False)
    client = FakeClient(
        "Here are my proposals:\n\n" + payload + "\n\nHope this helps! Let me know."
    )

    assert _run(settings, client) == 0
    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )
    assert [idea["name"] for idea in ideas_payload["ideas"]] == ["Surrounded"]


def test_unparseable_model_response_fails_without_writing(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient("I would rather not answer in JSON, sorry.")

    with pytest.raises(RuntimeError) as excinfo:
        _run(settings, client)
    assert "could not be used" in str(excinfo.value)
    assert not settings.ideas.output_dir.exists()


def test_source_articles_unchanged_after_successful_run(
    populated, ideas_settings, article_snapshot
):
    settings = ideas_settings()
    before = article_snapshot(settings)
    client = FakeClient(_model_response([_raw_idea("Assistant", [ARTICLE_A])]))

    assert _run(settings, client) == 0
    assert article_snapshot(settings) == before


def test_ideas_command_via_cli_publishes_artifacts(
    populated, ideas_settings, config_file, monkeypatch, capsys
):
    settings = ideas_settings()
    from conftest import write_config_file

    config = write_config_file(settings)
    from knowledge.ideas import client as client_module

    fake = FakeClient(_model_response([_raw_idea("CLI Idea", [ARTICLE_A])]))

    class _FakePi:
        def __init__(self, *, model, timeout):
            assert model == "glm-5.4"
            assert timeout == settings.ideas.request_timeout_seconds

        def complete(self, system, user):
            return fake.complete(system, user)

    monkeypatch.setattr(client_module, "PiClient", _FakePi)

    from knowledge import cli

    assert cli.main(["--config", str(config), "ideas", "--agent", "zai"]) == 0
    out = capsys.readouterr().out
    assert "Proposed 1 Idea(s) from 4 Article(s)" in out
    assert "Idea report:" in out
    report = settings.ideas.output_dir / artifacts.REPORT_NAME
    assert report.exists()
    assert "CLI Idea" in report.read_text(encoding="utf-8")
