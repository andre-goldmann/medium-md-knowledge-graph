"""The ideas command: ranking, cap, and platform fit.

After the Idea history is applied the report keeps at most the configured
number of Ideas (15 by default), highest rating first — a Combination
outranks a single-Article Idea only when the ratings are equal, and equal
ratings of the same kind order by name. Platform fit is a mark plus one
sentence naming which part of the configured platform the Idea would help;
it never changes the rating, and unmarked Ideas stay on the list.
"""

import json

import pytest

from knowledge.ideas import artifacts, ranking
from knowledge.ideas.model import BuildingBlock, Idea
from knowledge.ideas.run import run_ideas
from knowledge.settings import IdeasSettings
from knowledge.storage import database

from corpus_constants import ARTICLE_A, ARTICLE_B, ARTICLE_C

class FakeClient:
    def __init__(self, response: str):
        self.response = response
        self.calls: list[tuple[str, str]] = []

    def complete(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self.response


def _model_response(ideas: list[dict]) -> str:
    return "```json\n" + json.dumps({"ideas": ideas, "briefs": []}, ensure_ascii=False) + "\n```"


def _raw_idea(name: str, articles: list[str], rating: int = 4, **overrides) -> dict:
    idea = {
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
    idea.update(overrides)
    return idea


@pytest.fixture
def ideas_settings(make_custom_settings):
    return lambda **kw: make_custom_settings(
        ideas=IdeasSettings(
            output_dir=make_custom_settings().paths.articles_dir.parent / "out",
            **kw,
        )
    )


def _idea(name: str, rating: int, articles: tuple[str, ...]) -> Idea:
    return Idea(
        name=name,
        pitch=name,
        problem="",
        solution="",
        rating=rating,
        articles=articles,
    )


def test_sort_rating_first_then_combination_then_name():
    ideas = (
        _idea("Zeta", 4, (ARTICLE_A,)),            # single, rating 4
        _idea("Beta", 4, (ARTICLE_A, ARTICLE_B)),  # combination, rating 4
        _idea("Alpha", 4, (ARTICLE_C,)),           # single, rating 4
        _idea("Omega", 5, (ARTICLE_C,)),           # single, rating 5
        _idea("Gamma", 3, (ARTICLE_A, ARTICLE_B)), # combination, rating 3
    )
    assert [idea.name for idea in ranking.sort_ideas(ideas)] == [
        "Omega",   # 5 first
        "Beta",    # 4: Combination before single-Article
        "Alpha",   # 4, singles by name
        "Zeta",
        "Gamma",   # 3 last
    ]


def test_cap_keeps_at_most_max_ideas():
    ideas = tuple(_idea(f"Idea {i:02d}", 3, (ARTICLE_A,)) for i in range(20))
    kept, over_cap = ranking.rank_and_cap(ideas, max_ideas=15)
    assert len(kept) == 15
    assert over_cap == 5
    assert kept == ranking.sort_ideas(ideas)[:15]


def test_max_ideas_defaults_to_fifteen():
    assert IdeasSettings().max_ideas == 15


def test_engine_orders_and_caps_published_ideas(populated, ideas_settings):
    settings = ideas_settings(max_ideas=2)
    raw = [
        _raw_idea("Low", [ARTICLE_A], rating=2),
        _raw_idea("High Single", [ARTICLE_C], rating=5),
        _raw_idea("High Combo", [ARTICLE_A, ARTICLE_B], rating=5),
        _raw_idea("Mid", [ARTICLE_B], rating=3),
    ]
    client = FakeClient(_model_response(raw))

    assert run_ideas(settings, agent="zai", client_factory=lambda agent: client) == 0

    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )["ideas"]
    assert [idea["name"] for idea in ideas_payload] == ["High Combo", "High Single"]

    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert "2 Ideas of at most 2 proposed" in report
    assert "2 Idea(s) with lower ratings were cut by the cap of 2" in report
    # Only the published (capped) Ideas enter the Idea history.
    history = json.loads(
        (settings.ideas.output_dir / artifacts.HISTORY_NAME).read_text(encoding="utf-8")
    )["ideas"]
    assert [entry["name"] for entry in history] == ["High Combo", "High Single"]


def test_platform_fit_is_marked_and_leaves_the_rating_unchanged(populated, ideas_settings):
    settings = ideas_settings()
    raw = [
        _raw_idea(
            "Fitted",
            [ARTICLE_A],
            rating=3,
            platform_fit="Would help the Spring Boot service that ingests events.",
        ),
        _raw_idea("Unfitted", [ARTICLE_C], rating=5),
    ]
    client = FakeClient(_model_response(raw))

    assert run_ideas(settings, agent="zai", client_factory=lambda agent: client) == 0

    ideas_payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )["ideas"]
    fitted = next(idea for idea in ideas_payload if idea["name"] == "Fitted")
    assert fitted["platform_fit"] == "Would help the Spring Boot service that ingests events."
    assert fitted["rating"] == 3  # the mark did not touch the rating

    report = (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")
    assert (
        "- Platform fit: Would help the Spring Boot service that ingests events." in report
    )
    assert "- Platform fit: none" in report  # the unmarked Idea stays on the list
    assert report.index("### 1. Unfitted") < report.index("### 2. Fitted")


def test_default_platform_description_is_configurable():
    default = IdeasSettings().platform_description
    assert "25 Spring Boot services" in default
    assert "2 Angular frontends" in default
    changed = IdeasSettings(platform_description="a different platform")
    assert changed.platform_description == "a different platform"


def test_platform_description_reaches_the_model(populated, ideas_settings):
    settings = ideas_settings(
        platform_description="a platform of one Go service and one Svelte frontend"
    )
    client = FakeClient(_model_response([_raw_idea("Any", [ARTICLE_A])]))

    assert run_ideas(settings, agent="zai", client_factory=lambda agent: client) == 0
    system, _ = client.calls[0]
    assert "a platform of one Go service and one Svelte frontend" in system
    assert "two Single-article Ideas" in system
    assert "twist the Article does not already list as a build" in system
    assert "only add another service on that stack" in system


def _published_names(settings) -> list[str]:
    payload = json.loads(
        (settings.ideas.output_dir / artifacts.IDEAS_NAME).read_text(encoding="utf-8")
    )
    return [idea["name"] for idea in payload["ideas"]]


def _report(settings) -> str:
    return (settings.ideas.output_dir / artifacts.REPORT_NAME).read_text(encoding="utf-8")


def test_one_published_idea_is_singular_in_the_summary(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(_model_response([_raw_idea("Only", [ARTICLE_A])]))

    assert run_ideas(settings, agent="zai", client_factory=lambda agent: client) == 0
    report = _report(settings)
    assert "1 Idea of at most 15 proposed" in report
    system, _ = client.calls[0]
    assert "25 Spring Boot services and 2 Angular frontends" in system


def test_summary_says_ideas_when_fourteen_are_published(
    settings, ideas_settings, run_pipeline_fn, nlp, fake_encode, tokenizer
):
    settings.paths.articles_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for index in range(7):
        path = f"note-{index}.md"
        paths.append(path)
        (settings.paths.articles_dir / path).write_text(
            "---\n"
            f'title: "Note {index}"\n'
            'published_at: "2026-06-01"\n'
            "---\n\n"
            f"# Note {index}\n\n"
            f"Body of note {index}.\n",
            encoding="utf-8",
        )
    run_pipeline_fn(settings, nlp=nlp, encode_fn=fake_encode, tokenizer=tokenizer)

    raw = []
    for path in paths:
        raw.append(_raw_idea(f"First {path}", [path], rating=4))
        raw.append(_raw_idea(f"Second {path}", [path], rating=3))
    configured = ideas_settings(max_ideas=15)
    client = FakeClient(_model_response(raw))

    assert run_ideas(configured, agent="zai", client_factory=lambda agent: client) == 0
    assert len(_published_names(configured)) == 14
    assert "14 Ideas of at most 15 proposed" in _report(configured)


def test_third_single_article_idea_is_named_and_frees_its_slot(populated, ideas_settings):
    settings = ideas_settings()
    client = FakeClient(
        _model_response(
            [
                _raw_idea("A High", [ARTICLE_A], rating=5),
                _raw_idea("A Mid", [ARTICLE_A], rating=4),
                _raw_idea("A Low", [ARTICLE_A], rating=3),
                _raw_idea("B High", [ARTICLE_B], rating=4),
                _raw_idea("B Mid", [ARTICLE_B], rating=3),
                _raw_idea(
                    "Combo",
                    [ARTICLE_A, ARTICLE_B],
                    rating=4,
                ),
            ]
        )
    )

    assert run_ideas(settings, agent="zai", client_factory=lambda agent: client) == 0
    assert _published_names(settings) == ["A High", "Combo", "A Mid", "B High", "B Mid"]
    report = _report(settings)
    assert (
        "A Low: the Article "
        f"'{ARTICLE_A}' already has two Single-article Ideas"
    ) in report
    assert "5 Ideas of at most 15 proposed; 1 dropped." in report


def test_duplicate_combination_is_named_and_a_subset_can_publish(populated, ideas_settings):
    """A pair and a larger set that contains it are different Ideas. A second
    Combination of that same pair, listed the other way round, is named and
    dropped."""
    settings = ideas_settings()
    conn = database.connect(settings.paths.database_path)
    try:
        articles = database.list_articles(conn)
        ids = {article.path: article.id for article in articles}
        conn.execute(
            """
            INSERT INTO article_relationships
                (source_id, target_id, relationship_type, score, evidence,
                 extraction_method, processing_version)
            VALUES (?, ?, 'SEMANTICALLY_SIMILAR', ?, ?, 'test', 'v1')
            """,
            (
                ids[ARTICLE_B],
                ids[ARTICLE_C],
                0.61,
                '[{"type": "SEMANTIC_SIMILARITY", "source_section": "## Persistence", '
                '"target_section": "## Signals", "score": 0.61}]',
            ),
        )
        conn.commit()
    finally:
        conn.close()

    client = FakeClient(
        _model_response(
            [
                _raw_idea("Pair High", [ARTICLE_A, ARTICLE_B], rating=5),
                _raw_idea("Larger", [ARTICLE_A, ARTICLE_B, ARTICLE_C], rating=4),
                _raw_idea("Pair Low", [ARTICLE_B, ARTICLE_A], rating=3),
            ]
        )
    )

    assert run_ideas(settings, agent="zai", client_factory=lambda agent: client) == 0
    assert _published_names(settings) == ["Pair High", "Larger"]
    report = _report(settings)
    assert (
        "Pair Low: the set of Articles "
        f"'{ARTICLE_A}' + '{ARTICLE_B}' already has a Combination"
    ) in report


def test_ideas_past_the_global_cap_are_not_named_skips(populated, ideas_settings):
    settings = ideas_settings(max_ideas=2)
    client = FakeClient(
        _model_response(
            [
                _raw_idea("High", [ARTICLE_A], rating=5),
                _raw_idea("Mid", [ARTICLE_A], rating=4),
                _raw_idea("Low", [ARTICLE_A], rating=3),
                _raw_idea("Later", [ARTICLE_B], rating=1),
            ]
        )
    )

    assert run_ideas(settings, agent="zai", client_factory=lambda agent: client) == 0
    assert _published_names(settings) == ["High", "Mid"]
    report = _report(settings)
    assert "2 Ideas of at most 2 proposed; 0 dropped." in report
    assert "2 Idea(s) with lower ratings were cut by the cap of 2" in report
    assert "already has two Single-article Ideas" not in report
    assert "Low:" not in report
    assert "Later:" not in report


def test_repeated_name_does_not_consume_a_single_article_slot(populated, ideas_settings):
    settings = ideas_settings()
    first = FakeClient(_model_response([_raw_idea("Taken", [ARTICLE_A], rating=4)]))
    assert run_ideas(settings, agent="zai", client_factory=lambda agent: first) == 0

    second = FakeClient(
        _model_response(
            [
                _raw_idea("Taken", [ARTICLE_A], rating=4),
                _raw_idea("First", [ARTICLE_A], rating=5),
                _raw_idea("Second", [ARTICLE_A], rating=3),
                _raw_idea("Third", [ARTICLE_A], rating=2),
                _raw_idea("Other", [ARTICLE_B], rating=1),
            ]
        )
    )
    assert run_ideas(
        settings, agent="zai", force=True, client_factory=lambda agent: second
    ) == 0
    assert _published_names(settings) == ["First", "Second", "Other"]
    report = _report(settings)
    assert "Taken: name already in the Idea history" in report
    assert (
        "Third: the Article "
        f"'{ARTICLE_A}' already has two Single-article Ideas"
    ) in report
