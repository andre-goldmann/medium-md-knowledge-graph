"""The ideas command: staleness, briefs, and the Idea history.

A second run with nothing stale skips the Agent and rewrites nothing. Any
change — an added, removed, or changed Article, the report language, the
processing version, the platform description, the Concept filter, or the
Agent that was asked — makes the run stale and asks the Agent, sending
changed Articles in full and unchanged Articles as their stored briefs. A
previous run that remembers no Agent counts as stale too. Names already in
the one shared Idea history are omitted no matter which Agent was asked, an
overlap that adds an Article or a Mentioned project is renamed and pointed
at the earlier Idea, and deleting a name from the history reopens it.
"""

import json

import pytest

from knowledge.ideas import artifacts
from knowledge.ideas.run import run_ideas
from knowledge.settings import IdeasSettings, PipelineSettings

from corpus_constants import ARTICLE_A, ARTICLE_B, ARTICLE_C, ARTICLE_D

ALL_ARTICLES = sorted([ARTICLE_A, ARTICLE_B, ARTICLE_C, ARTICLE_D])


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


def _raw_idea(name: str, articles: list[str], **overrides) -> dict:
    idea = {
        "name": name,
        "pitch": f"One line for {name}",
        "problem": "Manual work is slow",
        "solution": f"{name} automates it",
        "building_blocks": [],
        "target_group": "Platform teams",
        "monetization": "Subscription",
        "mvp_scope": "CLI plus one integration",
        "effort": "2 weeks",
        "rating": 4,
        "rating_rationale": "Strong grounding",
        "articles": articles,
        "platform_fit": "",
    }
    idea.update(overrides)
    return idea


def _brief(path: str, paraphrase: str, **overrides) -> dict:
    brief = {
        "path": path,
        "paraphrase": paraphrase,
        "problem": "The article's problem",
        "approach": "The article's approach",
        "mentioned_projects": [],
    }
    brief.update(overrides)
    return brief


def _briefs_for(paths, paraphrase_prefix="Reading of"):
    return [_brief(path, f"{paraphrase_prefix} {path}") for path in paths]


@pytest.fixture
def ideas_settings(make_custom_settings):
    def factory(*, pipeline: PipelineSettings | None = None, **kw):
        options = {
            "output_dir": make_custom_settings().paths.articles_dir.parent / "out",
        }
        options.update(kw)
        overrides = {"ideas": IdeasSettings(**options)}
        if pipeline is not None:
            overrides["pipeline"] = pipeline
        return make_custom_settings(**overrides)

    return factory


def _run(settings, client, *, agent: str = "zai", force: bool = False):
    return run_ideas(settings, agent=agent, force=force, client_factory=lambda asked: client)


def _first_run(settings, ideas=None):
    """A first run that stores briefs for every Article."""
    client = FakeClient(
        _model_response(ideas or [_raw_idea("First Idea", [ARTICLE_A])], _briefs_for(ALL_ARTICLES))
    )
    assert _run(settings, client) == 0
    return client


def _artifact_snapshot(settings):
    out = settings.ideas.output_dir
    return {
        name: (out / name).read_text(encoding="utf-8")
        for name in artifacts.ARTIFACT_NAMES
        if (out / name).exists()
    }


def test_second_run_with_nothing_stale_skips_the_model(populated, ideas_settings, capsys):
    settings = ideas_settings()
    _first_run(settings)
    before = _artifact_snapshot(settings)

    fresh_client = FakeClient(_model_response([], []))
    assert _run(settings, fresh_client) == 0

    out = capsys.readouterr().out
    assert "No new Ideas were generated" in out
    assert "nothing changed since the last idea run" in out
    # The skip message lists everything that is compared, including the Agent.
    assert "(Articles, report language, processing version, Concept filter, " in out
    assert "platform description, Agent)" in out
    assert fresh_client.calls == []  # the Agent was not asked
    assert _artifact_snapshot(settings) == before  # nothing was rewritten


def test_run_state_remembers_the_agent(populated, ideas_settings):
    settings = ideas_settings()
    _first_run(settings)

    state = json.loads(
        (settings.ideas.output_dir / artifacts.RUN_STATE_NAME).read_text(encoding="utf-8")
    )
    assert state["agent"] == "zai"


def test_switching_the_agent_asks_again_without_force(populated, ideas_settings, capsys):
    """Asking a different Agent makes the run stale on its own: the run asks
    again without --force, says 'Agent changed', and the report and the run
    state name the new Agent."""
    settings = ideas_settings()
    _first_run(settings)

    grok_client = FakeClient(_model_response([_raw_idea("Grok Idea", [ARTICLE_A])], []))
    assert _run(settings, grok_client, agent="grok") == 0
    assert len(grok_client.calls) == 1  # asked again, no --force

    out = capsys.readouterr().out
    assert "stale: Agent changed" in out
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert report.splitlines()[1] == "Agent: Grok"
    state = json.loads(
        (settings.ideas.output_dir / artifacts.RUN_STATE_NAME).read_text(encoding="utf-8")
    )
    assert state["agent"] == "grok"


def test_state_without_a_remembered_agent_is_stale(populated, ideas_settings, capsys):
    """A run state from before Agents existed (no agent field) counts as
    stale: the Agent is asked again and the state gains the agent."""
    settings = ideas_settings()
    _first_run(settings)

    state_path = settings.ideas.output_dir / artifacts.RUN_STATE_NAME
    state = json.loads(state_path.read_text(encoding="utf-8"))
    del state["agent"]
    state_path.write_text(json.dumps(state), encoding="utf-8")

    client = FakeClient(_model_response([], []))
    assert _run(settings, client) == 0
    assert len(client.calls) == 1
    assert "stale: Agent changed" in capsys.readouterr().out
    saved = json.loads(state_path.read_text(encoding="utf-8"))
    assert saved["agent"] == "zai"


def test_history_is_shared_across_agents(populated, ideas_settings):
    """Both Agents draw on the one Idea history: a name z.ai proposed is
    omitted for Grok too, and Grok's new names join the same history."""
    settings = ideas_settings()
    _first_run(settings, ideas=[_raw_idea("Alpha", [ARTICLE_A])])
    history_path = settings.ideas.output_dir / artifacts.HISTORY_NAME
    assert [
        entry["name"]
        for entry in json.loads(history_path.read_text(encoding="utf-8"))["ideas"]
    ] == ["Alpha"]

    grok_client = FakeClient(
        _model_response(
            [_raw_idea("Alpha", [ARTICLE_A]), _raw_idea("Grok Idea", [ARTICLE_B])], []
        )
    )
    assert _run(settings, grok_client, agent="grok") == 0

    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )
    assert [idea["name"] for idea in ideas_payload["ideas"]] == ["Grok Idea"]
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "Alpha: name already in the Idea history" in report
    assert [
        entry["name"]
        for entry in json.loads(history_path.read_text(encoding="utf-8"))["ideas"]
    ] == ["Alpha", "Grok Idea"]


def test_force_calls_the_model_even_when_nothing_is_stale(populated, ideas_settings):
    settings = ideas_settings()
    _first_run(settings)

    client = FakeClient(_model_response([_raw_idea("Forced Idea", [ARTICLE_B])], []))
    assert _run(settings, client, force=True) == 0
    assert len(client.calls) == 1

    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )
    assert [idea["name"] for idea in ideas_payload["ideas"]] == ["Forced Idea"]
    history_payload = json.loads(
        (settings.ideas.output_dir / artifacts.HISTORY_NAME).read_text(encoding="utf-8")
    )
    assert [entry["name"] for entry in history_payload["ideas"]] == ["First Idea", "Forced Idea"]


def test_changed_article_in_full_and_unchanged_as_brief(
    populated, ideas_settings, run_pipeline_fn, nlp, fake_encode, tokenizer
):
    settings = ideas_settings()
    _first_run(settings)

    edited = (settings.paths.articles_dir / ARTICLE_B).read_text(encoding="utf-8") + "\nNew sentence about Kafka offsets.\n"
    (settings.paths.articles_dir / ARTICLE_B).write_text(edited, encoding="utf-8")
    run_pipeline_fn(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)

    client = FakeClient(
        _model_response(
            [_raw_idea("Second Idea", [ARTICLE_B])],
            [_brief(ARTICLE_B, "Re-read of the edited article")],
        )
    )
    assert _run(settings, client) == 0

    system, user = client.calls[0]
    payload = json.loads(user)
    entries = {article["path"]: article for article in payload["articles"]}
    assert entries[ARTICLE_B]["content"] == "full_text"
    assert "New sentence about Kafka offsets." in entries[ARTICLE_B]["text"]
    for unchanged in (ARTICLE_A, ARTICLE_C, ARTICLE_D):
        assert entries[unchanged]["content"] == "brief"
        assert entries[unchanged]["brief"]["paraphrase"] == f"Reading of {unchanged}"

    briefs_payload = json.loads(
        (settings.ideas.output_dir / artifacts.BRIEFS_NAME).read_text(encoding="utf-8")
    )["briefs"]
    assert briefs_payload[ARTICLE_B]["paraphrase"] == "Re-read of the edited article"
    assert briefs_payload[ARTICLE_A]["paraphrase"] == f"Reading of {ARTICLE_A}"


def test_added_article_makes_the_run_stale(
    populated, ideas_settings, run_pipeline_fn, nlp, fake_encode, tokenizer
):
    settings = ideas_settings()
    _first_run(settings)

    (settings.paths.articles_dir / "fresh-article.md").write_text(
        "---\ntitle: Fresh\npublished_at: \"2026-03-01\"\n---\n\n# Fresh\n\nDocker and Kubernetes run the fleet.\n",
        encoding="utf-8",
    )
    run_pipeline_fn(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)

    client = FakeClient(_model_response([_raw_idea("Fresh Idea", ["fresh-article.md"])]))
    assert _run(settings, client) == 0
    assert len(client.calls) == 1
    payload = json.loads(client.calls[0][1])
    entries = {article["path"]: article for article in payload["articles"]}
    assert entries["fresh-article.md"]["content"] == "full_text"
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "5 Article(s) read" in report


def test_removed_article_makes_the_run_stale_and_is_named(
    populated, ideas_settings, run_pipeline_fn, nlp, fake_encode, tokenizer
):
    settings = ideas_settings()
    _first_run(settings)

    (settings.paths.articles_dir / ARTICLE_D).unlink()
    run_pipeline_fn(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)

    client = FakeClient(_model_response([_raw_idea("Survivor", [ARTICLE_A])]))
    assert _run(settings, client) == 0
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "## Articles removed since the previous idea run" in report
    assert f"`{ARTICLE_D}`" in report
    briefs_payload = json.loads(
        (settings.ideas.output_dir / artifacts.BRIEFS_NAME).read_text(encoding="utf-8")
    )["briefs"]
    assert ARTICLE_D not in briefs_payload  # the store covers the graph, no more


def test_report_language_change_makes_the_run_stale(populated, ideas_settings):
    settings = ideas_settings()
    _first_run(settings)

    german = ideas_settings(language="de")
    client = FakeClient(
        _model_response(
            [_raw_idea("Deutsche Idee", [ARTICLE_A])], _briefs_for(ALL_ARTICLES, "Lesung von")
        )
    )
    assert _run(german, client) == 0

    payload = json.loads(client.calls[0][1])
    for article in payload["articles"]:
        assert article["content"] == "full_text"  # briefs were in the wrong language
    briefs_payload = json.loads(
        (german.ideas.output_dir / artifacts.BRIEFS_NAME).read_text(encoding="utf-8")
    )["briefs"]
    assert briefs_payload[ARTICLE_A]["language"] == "de"
    assert briefs_payload[ARTICLE_A]["paraphrase"] == f"Lesung von {ARTICLE_A}"


def test_processing_version_change_makes_the_run_stale(
    populated, ideas_settings, run_pipeline_fn, nlp, fake_encode, tokenizer
):
    settings = ideas_settings()
    _first_run(settings)

    bumped = ideas_settings(pipeline=PipelineSettings(processing_version="v2"))
    run_pipeline_fn(bumped, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)

    client = FakeClient(_model_response([_raw_idea("After Bump", [ARTICLE_A])]))
    assert _run(bumped, client) == 0
    assert len(client.calls) == 1
    state = json.loads(
        (bumped.ideas.output_dir / artifacts.RUN_STATE_NAME).read_text(encoding="utf-8")
    )
    assert state["processing_version"] == "v2"


def test_platform_description_change_makes_the_run_stale(populated, ideas_settings):
    settings = ideas_settings()
    _first_run(settings)

    changed = ideas_settings(platform_description="a greenfield platform of 3 services")
    client = FakeClient(_model_response([_raw_idea("Platform Idea", [ARTICLE_A])]))
    assert _run(changed, client) == 0
    assert len(client.calls) == 1
    system = client.calls[0][0]
    assert "a greenfield platform of 3 services" in system


def test_history_names_are_omitted(populated, ideas_settings):
    settings = ideas_settings()
    _first_run(settings, ideas=[_raw_idea("Alpha", [ARTICLE_A])])

    client = FakeClient(
        _model_response([_raw_idea("Alpha", [ARTICLE_A]), _raw_idea("Beta", [ARTICLE_B])], [])
    )
    assert _run(settings, client, force=True) == 0
    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )
    assert [idea["name"] for idea in ideas_payload["ideas"]] == ["Beta"]
    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "Alpha: name already in the Idea history" in report


def test_overlap_that_adds_an_article_is_renamed_and_points_at_the_earlier_idea(
    populated, ideas_settings
):
    settings = ideas_settings()
    _first_run(settings, ideas=[_raw_idea("Alpha", [ARTICLE_A])])

    client = FakeClient(
        _model_response([_raw_idea("Alpha", [ARTICLE_A, ARTICLE_B], rating=5)], [])
    )
    assert _run(settings, client, force=True) == 0
    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )
    assert [idea["name"] for idea in ideas_payload["ideas"]] == ["Alpha (2)"]
    assert ideas_payload["ideas"][0]["builds_on"] == "Alpha"

    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "Alpha (2)" in report
    assert "Builds on the earlier Idea 'Alpha'" in report

    history_payload = json.loads(
        (settings.ideas.output_dir / artifacts.HISTORY_NAME).read_text(encoding="utf-8")
    )
    assert [entry["name"] for entry in history_payload["ideas"]] == ["Alpha", "Alpha (2)"]
    assert history_payload["ideas"][1]["articles"] == [ARTICLE_A, ARTICLE_B]


def test_deleting_a_name_from_the_history_reopens_it(populated, ideas_settings):
    settings = ideas_settings()
    _first_run(settings, ideas=[_raw_idea("Alpha", [ARTICLE_A])])

    history_file = settings.ideas.output_dir / artifacts.HISTORY_NAME
    history_file.write_text('{"ideas": []}\n', encoding="utf-8")

    client = FakeClient(_model_response([_raw_idea("Alpha", [ARTICLE_A])], []))
    assert _run(settings, client, force=True) == 0
    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )
    assert [idea["name"] for idea in ideas_payload["ideas"]] == ["Alpha"]
