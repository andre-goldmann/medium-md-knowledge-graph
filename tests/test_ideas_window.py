"""The ideas command: the publication-date window (#63).

`knowledge ideas` takes `--after`, a day written day.month.year (default
1 January 2026, the named day included). An Article published on or after
that day is in the run; an earlier Article stays out, and so does an Article
with no publication date — `unbekannt`, a relative day with no arrival-email
day, and every other unplaceable value. A relative day (`N days ago`) is
counted back from the calendar day written in the stored arrival email and
stays fixed. Articles outside the window reach neither the payload, nor the
Combination checks, nor the Concept filter; their stored briefs stay stored
for a later window that includes them. The remembered fingerprint gains the
cutoff, so a different --after asks the Agent again, the same one skips, and
a run that remembers no cutoff counts as stale. An empty window writes an
Idea report naming every Article and why it is out and skips the ask.
Fixture Articles carry a publication date and an arrival email through the
existing graph pipeline, so the run sees the stored values.
"""

import json

import pytest

from knowledge import cli
from knowledge.ideas import artifacts
from knowledge.ideas.run import run_ideas
from knowledge.settings import IdeasSettings

EMAIL_DIGEST_14_DEC = (
    "Forget MCP. Freehand Harness Microsoft 10x Better | Author in Data Science Collective "
    "(Mon, 14 Dec 2026 05:10:00 +0000 (UTC))"
)

EARLY = "published-before-the-cutoff.md"
EDGE = "published-on-the-cutoff-day.md"
LATE = "published-after-the-cutoff.md"
UNKNOWN = "publication-date-unbekannt.md"
REL3 = "three-days-ago.md"
REL5 = "five-days-ago.md"
NOEMAIL = "relative-without-email.md"
ABS_US = "dec-7-us-form.md"
ABS_DOT = "dec-7-dot-form.md"
ABS_ISO = "dec-7-iso-form.md"
ABS_BEFORE = "dec-6-iso-form.md"
LATE_KAFKA = "late-kafka.md"
LATE_DOCKER = "late-docker.md"


class FakeClient:
    def __init__(self):
        self.response = ""
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.response


def _model_response(ideas: list[dict], briefs: list[dict] | None = None) -> str:
    return "```json\n" + json.dumps(
        {"ideas": ideas, "briefs": briefs or []}, ensure_ascii=False
    ) + "\n```"


def _raw_idea(name: str, articles: list[str], rating: int = 4) -> dict:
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
        "rating": rating,
        "rating_rationale": "Grounded",
        "articles": articles,
        "platform_fit": "",
    }


def _brief(path: str, paraphrase: str = "") -> dict:
    return {
        "path": path,
        "paraphrase": paraphrase or f"Reading of {path}",
        "problem": "The problem",
        "approach": "The approach",
        "mentioned_projects": [],
    }


def _article(
    title: str,
    *,
    published_bullet: str | None = None,
    frontmatter_published: str | None = None,
    email: str | None = None,
    body: str = "Apache Kafka carries the events and Docker runs the builds.",
) -> str:
    """One Article as the pipeline stores it: frontmatter title, the
    `Veröffentlicht` label, and the arrival email on the `Quelle (E-Mail)`
    line — the values the graph keeps."""
    lines = ["---", f'title: "{title}"', "---", "", f"# {title}", ""]
    if frontmatter_published is not None:
        lines[1:1] = [f'published_at: "{frontmatter_published}"']
    bullets = []
    if published_bullet is not None:
        bullets.append(f"- **Veröffentlicht:** {published_bullet}")
    if email is not None:
        bullets.append(f"- **Quelle (E-Mail):** {email}")
    if bullets:
        lines.extend(bullets + [""])
    lines.append(body)
    return "\n".join(lines) + "\n"


DEFAULT_CORPUS = {
    EARLY: _article("Published Before The Cutoff", published_bullet="31.12.2025"),
    EDGE: _article("Published On The Cutoff Day", frontmatter_published="2026-01-01"),
    LATE: _article("Published After The Cutoff", frontmatter_published="2026-02-10"),
    UNKNOWN: _article("Publication Date Unbekannt", published_bullet="unbekannt"),
}


@pytest.fixture
def window(request, make_custom_settings, run_pipeline_fn, nlp, fake_encode, tokenizer):
    """Settings after a graph pipeline run over a corpus, plus a fresh client.
    The corpus is given via indirect parametrize; it defaults to the four
    Articles of the default window."""
    articles = getattr(request, "param", DEFAULT_CORPUS)
    settings = make_custom_settings()
    settings.paths.articles_dir.mkdir(parents=True, exist_ok=True)
    for rel_path, text in articles.items():
        (settings.paths.articles_dir / rel_path).write_text(text, encoding="utf-8")
    run_pipeline_fn(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)
    return settings, FakeClient()


def _run(settings, client, *, after: str = "", concepts: tuple[str, ...] = (), force: bool = False):
    return run_ideas(
        settings,
        agent="zai",
        force=force,
        concept_filter=concepts,
        after=after,
        client_factory=lambda asked: client,
    )


def _payload_entries(client) -> dict:
    return {
        article["path"]: article for article in json.loads(client.calls[0][1])["articles"]
    }


def _report(settings) -> str:
    return (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")


def _previous_artifacts(settings) -> dict[str, str]:
    out = settings.ideas.output_dir
    out.mkdir(parents=True, exist_ok=True)
    previous = {
        artifacts.REPORT_NAME: "# Idea Report\n\nprevious\n",
        artifacts.IDEAS_NAME: '{"ideas": [{"name": "Earlier"}]}\n',
        artifacts.HISTORY_NAME: '{"ideas": [{"name": "Earlier"}]}\n',
    }
    for name, text in previous.items():
        (out / name).write_text(text, encoding="utf-8")
    return previous


def _briefs_payload(settings) -> dict:
    return json.loads(
        (settings.ideas.output_dir / artifacts.BRIEFS_NAME).read_text(encoding="utf-8")
    )["briefs"]


# ---------------------------------------------------------------------------
# The window itself


def test_default_day_keeps_2026_articles_and_leaves_out_earlier_and_unknown(
    window, capsys
):
    settings, client = window
    client.response = _model_response([_raw_idea("Edge Idea", [EDGE])])

    assert _run(settings, client) == 0

    entries = _payload_entries(client)
    assert set(entries) == {EDGE, LATE}  # 31.12.2025 and `unbekannt` stay out
    report = _report(settings)
    assert "## Articles outside the window (not sent to the Agent)" in report
    assert (
        f"- Published Before The Cutoff (`{EARLY}`) — published before 01.01.2026" in report
    )
    assert f"- Publication Date Unbekannt (`{UNKNOWN}`) — publication date unknown" in report
    out = capsys.readouterr().out
    assert "Proposed 1 Idea(s) from 2 Article(s) (2 outside the window, 0 dropped," in out


@pytest.mark.parametrize(
    "window",
    [
        {
            **DEFAULT_CORPUS,
            ABS_US: _article("Dec 7 US Form", published_bullet="Dec 7, 2026"),
            ABS_DOT: _article("Dec 7 Dot Form", published_bullet="07.12.2026"),
            ABS_ISO: _article("Dec 7 ISO Form", frontmatter_published="2026-12-07"),
            ABS_BEFORE: _article("Dec 6 ISO Form", frontmatter_published="2026-12-06"),
        }
    ],
    indirect=True,
)
def test_absolute_dates_compare_as_the_same_calendar_day(window):
    settings, client = window
    client.response = _model_response([])

    assert _run(settings, client, after="07.12.2026") == 0

    entries = _payload_entries(client)
    assert set(entries) == {ABS_US, ABS_DOT, ABS_ISO}
    assert f"- Dec 6 ISO Form (`{ABS_BEFORE}`) — published before 07.12.2026" in _report(settings)


@pytest.mark.parametrize(
    "window",
    [
        {
            REL3: _article(
                "Three Days Ago", published_bullet="3 days ago", email=EMAIL_DIGEST_14_DEC
            ),
            REL5: _article(
                "Five Days Ago", published_bullet="5 days ago", email=EMAIL_DIGEST_14_DEC
            ),
        }
    ],
    indirect=True,
)
def test_relative_days_are_counted_back_from_the_arrival_email_day(window):
    settings, client = window
    client.response = _model_response([])

    # 3 days back from 14 Dec 2026 is 11 Dec 2026: the named day includes it.
    assert _run(settings, client, after="11.12.2026") == 0
    assert set(_payload_entries(client)) == {REL3}
    assert f"- Five Days Ago (`{REL5}`) — published before 11.12.2026" in _report(settings)


@pytest.mark.parametrize(
    "window",
    [
        {
            REL3: _article(
                "One Day Ago", published_bullet="1 day ago", email=EMAIL_DIGEST_14_DEC
            ),
        }
    ],
    indirect=True,
)
def test_one_day_ago_is_counted_the_same_way(window):
    settings, client = window
    client.response = _model_response([])

    assert _run(settings, client, after="13.12.2026") == 0
    assert set(_payload_entries(client)) == {REL3}

    second = FakeClient()
    second.response = _model_response([])
    assert _run(settings, second, after="14.12.2026", force=True) == 0
    assert second.calls == []  # 13 Dec is before the new day: empty window
    assert "No Article was published on or after 14.12.2026" in _report(settings)
    assert "publication date unknown" not in _report(settings)


@pytest.mark.parametrize(
    "window",
    [
        {
            NOEMAIL: _article("Relative Without Email", published_bullet="2 days ago"),
            LATE: _article("Published After The Cutoff", frontmatter_published="2026-02-10"),
        }
    ],
    indirect=True,
)
def test_relative_day_without_an_arrival_email_is_no_publication_date(window):
    settings, client = window
    client.response = _model_response([])

    assert _run(settings, client) == 0

    assert set(_payload_entries(client)) == {LATE}
    assert f"- Relative Without Email (`{NOEMAIL}`) — publication date unknown" in _report(
        settings
    )


def test_unbekannt_is_no_publication_date(window):
    settings, client = window
    client.response = _model_response([])

    assert _run(settings, client, after="01.01.2026") == 0

    assert set(_payload_entries(client)) == {EDGE, LATE}
    assert f"(`{UNKNOWN}`) — publication date unknown" in _report(settings)


# ---------------------------------------------------------------------------
# Refusals: the cutoff never reaches the Agent


@pytest.mark.parametrize("value", ["32.13.2026", "2026-01-01", "tomorrow"])
def test_invalid_after_refuses_before_any_completion(window, value):
    settings, client = window
    _previous_artifacts(settings)

    with pytest.raises(RuntimeError) as excinfo:
        _run(settings, client, after=value)

    message = str(excinfo.value)
    assert "--after" in message
    assert "day.month.year" in message
    assert "No Ideas were written" in message
    assert client.calls == []
    out = settings.ideas.output_dir
    assert (out / artifacts.REPORT_NAME).read_text(encoding="utf-8") == (
        "# Idea Report\n\nprevious\n"
    )
    assert (out / artifacts.IDEAS_NAME).exists()
    assert (out / artifacts.HISTORY_NAME).exists()


def test_currency_error_wins_over_an_invalid_after(window):
    settings, client = window

    (settings.paths.articles_dir / LATE).write_text(
        (settings.paths.articles_dir / LATE).read_text(encoding="utf-8")
        + "\nEdited after the graph run.\n",
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError) as excinfo:
        _run(settings, client, after="32.13.2026")

    message = str(excinfo.value)
    assert "not current" in message
    assert "article changed since the last graph run" in message
    assert "--after" not in message
    assert client.calls == []


def test_missing_agent_still_refuses_with_an_invalid_after(window):
    settings, client = window

    with pytest.raises(RuntimeError) as excinfo:
        run_ideas(
            settings,
            agent="",
            after="32.13.2026",
            client_factory=lambda asked: client,
        )

    message = str(excinfo.value)
    assert "needs an Agent" in message
    assert "zai" in message and "grok" in message
    assert "--after" not in message
    assert client.calls == []


# ---------------------------------------------------------------------------
# The fingerprint remembers the cutoff


def test_changed_cutoff_asks_again_and_says_the_cutoff_changed(window, capsys):
    settings, client = window
    client.response = _model_response([_raw_idea("First", [EDGE])])
    assert _run(settings, client) == 0

    second = FakeClient()
    second.response = _model_response([_raw_idea("Second", [LATE])])
    assert _run(settings, second, after="01.02.2026") == 0

    assert len(second.calls) == 1
    out = capsys.readouterr().out
    assert "stale: cutoff changed from 01.01.2026 to 01.02.2026" in out
    state = json.loads(
        (settings.ideas.output_dir / artifacts.RUN_STATE_NAME).read_text(encoding="utf-8")
    )
    assert state["after"] == "01.02.2026"


def test_same_cutoff_with_nothing_else_changed_skips_the_agent(window, capsys):
    settings, client = window
    client.response = _model_response([_raw_idea("First", [EDGE])])
    assert _run(settings, client) == 0

    fresh = FakeClient()
    fresh.response = _model_response([], [])
    assert _run(settings, fresh) == 0

    assert fresh.calls == []
    out = capsys.readouterr().out
    assert "No new Ideas were generated" in out
    assert "(Articles, report language, processing version, Concept filter, " in out
    assert "cutoff, platform description, Agent)" in out


def test_previous_run_without_a_remembered_cutoff_is_stale(window, capsys):
    settings, client = window
    client.response = _model_response([_raw_idea("First", [EDGE])])
    assert _run(settings, client) == 0

    state_path = settings.ideas.output_dir / artifacts.RUN_STATE_NAME
    state = json.loads(state_path.read_text(encoding="utf-8"))
    del state["after"]
    state_path.write_text(json.dumps(state), encoding="utf-8")

    second = FakeClient()
    second.response = _model_response([], [])
    assert _run(settings, second) == 0

    assert len(second.calls) == 1
    out = capsys.readouterr().out
    assert "stale: cutoff changed from none to 01.01.2026" in out
    saved = json.loads(state_path.read_text(encoding="utf-8"))
    assert saved["after"] == "01.01.2026"


# ---------------------------------------------------------------------------
# Briefs across windows


def _first_run_with_briefs(settings, client, paths):
    client.response = _model_response(
        [_raw_idea("First", [paths[0]])], [_brief(path) for path in paths]
    )
    assert _run(settings, client) == 0


def test_widening_the_window_reuses_the_stored_brief(window):
    settings, client = window
    _first_run_with_briefs(settings, client, [EDGE, LATE])

    # Narrow the window: EDGE goes out; its brief stays stored.
    narrow = FakeClient()
    narrow.response = _model_response([_raw_idea("Narrow", [LATE])])
    assert _run(settings, narrow, after="01.02.2026") == 0
    assert set(_payload_entries(narrow)) == {LATE}
    assert _briefs_payload(settings)[EDGE]["paraphrase"] == f"Reading of {EDGE}"

    # Widen back: the stored brief stands in, no Article is re-read.
    wide = FakeClient()
    wide.response = _model_response([_raw_idea("Wide", [LATE])])
    assert _run(settings, wide, after="01.01.2026") == 0
    entries = _payload_entries(wide)
    assert set(entries) == {EDGE, LATE}
    assert entries[EDGE]["content"] == "brief"
    assert entries[EDGE]["brief"]["paraphrase"] == f"Reading of {EDGE}"
    assert entries[LATE]["content"] == "brief"


def test_article_changed_while_outside_the_window_goes_out_in_full_once_included(
    window, run_pipeline_fn, nlp, fake_encode, tokenizer
):
    settings, client = window
    _first_run_with_briefs(settings, client, [EDGE, LATE])

    narrow = FakeClient()
    narrow.response = _model_response([])
    assert _run(settings, narrow, after="01.02.2026") == 0
    assert set(_payload_entries(narrow)) == {LATE}

    edited = (settings.paths.articles_dir / EDGE).read_text(encoding="utf-8") + (
        "\nA sentence written while the Article was outside the window.\n"
    )
    (settings.paths.articles_dir / EDGE).write_text(edited, encoding="utf-8")
    run_pipeline_fn(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)

    wide = FakeClient()
    wide.response = _model_response(
        [_raw_idea("Wide", [EDGE])], [_brief(EDGE, "Re-read")]
    )
    assert _run(settings, wide, after="01.01.2026") == 0

    entries = _payload_entries(wide)
    assert entries[EDGE]["content"] == "full_text"
    assert "A sentence written while the Article was outside the window." in entries[EDGE]["text"]
    assert entries[LATE]["content"] == "brief"


def test_report_language_change_re_reads_only_in_window_articles(
    window, make_custom_settings
):
    settings, client = window
    _first_run_with_briefs(settings, client, [EDGE, LATE])

    german_settings = make_custom_settings(
        ideas=IdeasSettings(output_dir=settings.ideas.output_dir, language="de")
    )
    german_client = FakeClient()
    german_client.response = _model_response([], [_brief(LATE, "Lesung von")])
    assert _run(german_settings, german_client, after="01.02.2026") == 0

    entries = _payload_entries(german_client)
    assert set(entries) == {LATE}  # EDGE is outside the window and is not re-read
    assert entries[LATE]["content"] == "full_text"

    briefs_payload = _briefs_payload(settings)
    assert briefs_payload[LATE]["language"] == "de"
    assert briefs_payload[EDGE]["language"] == "en"  # the stored brief stays as it is


# ---------------------------------------------------------------------------
# The empty window


@pytest.mark.parametrize(
    "window",
    [
        {
            EARLY: _article("Published Before The Cutoff", published_bullet="31.12.2025"),
            UNKNOWN: _article("Publication Date Unbekannt", published_bullet="unbekannt"),
        }
    ],
    indirect=True,
)
def test_empty_window_skips_the_agent_and_keeps_previous_ideas_and_history(
    window, capsys
):
    settings, client = window
    previous = _previous_artifacts(settings)

    client.response = _model_response([_raw_idea("Never", [EARLY])])
    assert _run(settings, client) == 0

    out = capsys.readouterr().out
    assert "no Ideas were proposed and no Agent was asked" in out
    assert client.calls == []

    report = _report(settings)
    assert report.splitlines()[0] == "# Idea Report"
    assert report.splitlines()[1] == "Agent: z.ai"
    assert report.count("Agent: z.ai") == 1
    assert "No Article was published on or after 01.01.2026" in report
    assert f"- Published Before The Cutoff (`{EARLY}`) — published before 01.01.2026" in report
    assert f"- Publication Date Unbekannt (`{UNKNOWN}`) — publication date unknown" in report

    # The previous Ideas and Idea history stay in place; the report is this
    # run's empty-window report.
    for name, text in previous.items():
        if name == artifacts.REPORT_NAME:
            continue
        assert (settings.ideas.output_dir / name).read_text(encoding="utf-8") == text

    state = json.loads(
        (settings.ideas.output_dir / artifacts.RUN_STATE_NAME).read_text(encoding="utf-8")
    )
    assert state["after"] == "01.01.2026"


@pytest.mark.parametrize(
    "window", [{EARLY: _article("Published Before The Cutoff", published_bullet="31.12.2025")}],
    indirect=True,
)
def test_empty_window_repeat_with_the_same_cutoff_skips_the_report_rewrite(window):
    settings, client = window

    client.response = _model_response([])
    assert _run(settings, client) == 0
    first_report = _report(settings)
    assert "Published Before The Cutoff" in first_report

    repeat = FakeClient()
    repeat.response = _model_response([])
    assert _run(settings, repeat) == 0
    assert repeat.calls == []
    assert _report(settings) == first_report


# ---------------------------------------------------------------------------
# Concept filter inside the window


@pytest.mark.parametrize(
    "window",
    [
        {
            EARLY: _article("Early Kafka", published_bullet="31.12.2025"),
            LATE: _article(
                "Late Docker",
                frontmatter_published="2026-02-10",
                body="Docker runs the builds and nothing else.",
            ),
        }
    ],
    indirect=True,
)
def test_concept_that_only_out_of_window_articles_mention_selects_nothing(
    window, capsys
):
    settings, client = window
    _previous_artifacts(settings)

    client.response = _model_response([_raw_idea("Never", [LATE])])
    assert _run(settings, client, concepts=("kafka",)) == 0

    out = capsys.readouterr().out
    assert "matched concept(s) Apache Kafka that no Article mentions" in out
    assert "The Agent was skipped and nothing was written." in out
    assert client.calls == []
    # Nothing was written: the previous artifacts stay exactly as they were.
    out_dir = settings.ideas.output_dir
    assert (out_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8") == (
        "# Idea Report\n\nprevious\n"
    )
    assert not (out_dir / artifacts.RUN_STATE_NAME).exists()


@pytest.mark.parametrize(
    "window",
    [
        {
            EARLY: _article("Early Kafka", published_bullet="31.12.2025"),
            LATE_KAFKA: _article(
                "Late Kafka",
                frontmatter_published="2026-02-10",
                body="Apache Kafka carries the events and nothing else.",
            ),
            LATE_DOCKER: _article(
                "Late Docker",
                frontmatter_published="2026-02-11",
                body="Docker runs the builds and nothing else.",
            ),
        }
    ],
    indirect=True,
)
def test_filter_applies_only_to_in_window_articles(window):
    settings, client = window
    client.response = _model_response(
        [
            _raw_idea("Docker Idea", [LATE_DOCKER]),
            _raw_idea("Smuggler", [EARLY, LATE_DOCKER]),  # EARLY was never given
            _raw_idea("Mixed", [LATE_KAFKA, LATE_DOCKER]),  # KAFKA cannot ground
        ]
    )
    assert _run(settings, client, concepts=("docker",)) == 0

    entries = _payload_entries(client)
    assert set(entries) == {LATE_KAFKA, LATE_DOCKER}  # EARLY is not sent as context either
    assert entries[LATE_KAFKA]["eligible"] is False  # still sent, marked ineligible
    assert entries[LATE_DOCKER]["eligible"] is True

    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )["ideas"]
    assert [idea["name"] for idea in ideas_payload] == ["Docker Idea"]

    report = _report(settings)
    assert "Smuggler: cites an article the model was not given" in report
    assert EARLY in report
    assert "Mixed: cites an article outside the Concept filter" in report


# ---------------------------------------------------------------------------
# The command passes --after through


def test_ideas_command_after_flag_via_cli(window, monkeypatch):
    settings, _ = window
    from conftest import write_config_file
    from knowledge.ideas import client as client_module

    config = write_config_file(settings)
    fake = FakeClient()
    fake.response = _model_response([_raw_idea("CLI Window", [LATE])])

    class _FakePi:
        def __init__(self, *, model, timeout):
            assert model == "glm-5.4"

        def complete(self, system, user):
            return fake.complete(system, user)

    monkeypatch.setattr(client_module, "PiClient", _FakePi)

    assert cli.main(
        ["--config", str(config), "ideas", "--agent", "zai", "--after", "01.02.2026"]
    ) == 0
    entries = {a["path"]: a for a in json.loads(fake.calls[0][1])["articles"]}
    assert set(entries) == {LATE}
    report = _report(settings)
    assert f"(`{EDGE}`) — published before 01.02.2026" in report


def test_ideas_help_describes_after(capsys):
    with pytest.raises(SystemExit):
        cli.main(["ideas", "--help"])
    out = capsys.readouterr().out
    assert "--after" in out
    assert "day.month.year" in out
    assert "01.01.2026" in out
