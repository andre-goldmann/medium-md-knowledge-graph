"""The one verifier: answer faithfulness and connection validity, scored separately.

Answer faithfulness scores each answer check from the reader's cited chunks
and a refused flag. Connection validity scores each labeled pair from the
links the graph stored for the collection. The two suites never blend: a
missing input leaves that suite unreported, and an unrun suite is not a pass.

This module is the only place a suite passes or fails. Callers — including a
later command line — feed it data and print the two results; they never
reimplement the gates.

Gate summary:

- Answer faithfulness: a positive case passes only when the reader did not
  refuse and every required passage, after collapsing extra whitespace, lies
  wholly inside one cited chunk of that check's article (joining chunks never
  creates a match). A negative passes only when the reader refused and every
  cited chunk belongs to the named article. A cited chunk from any other
  article fails the case. A check whose article was not ingested fails. The
  reference answer, question type, and difficulty are carried, never scored.
- Connection validity: the same-theme link is the graph's ``RELATED_TO`` edge
  and the shared-concept link is the graph's ``SHARES_CONCEPT`` edge. A
  strongly related pair needs both links, with every listed shared concept
  named by its canonical name or an alias (extra concepts allowed). A
  partially related pair needs the shared-concept link and must not carry the
  same-theme link. An unrelated pair — hard negatives included — must carry
  neither. A pair with either article not ingested fails before links are
  considered. Article order is ignored; a link counts by its presence, not
  its score. Similarity edges, explicit links, and the labeler's quotes are
  reported and never change a verdict.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Mapping

from ..extraction.normalization import normalize_label


class AnswerCheckKind(StrEnum):
    """Whether an answer check's answer exists in the article or not."""

    POSITIVE = "positive"
    NEGATIVE = "negative"


class PairRelation(StrEnum):
    """Benchmark label of a labeled pair."""

    STRONGLY_RELATED = "strongly_related"
    PARTIALLY_RELATED = "partially_related"
    UNRELATED = "unrelated"


class LinkKind(StrEnum):
    """The two stored link kinds a relation's gate can require or forbid."""

    SAME_THEME = "same_theme"
    SHARED_CONCEPT = "shared_concept"


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AnswerCheck:
    """One answer check: a question about a single article.

    ``reference_answer``, ``question_type``, and ``difficulty`` are carried
    for reporting only; the verifier never scores them.
    """

    question: str
    article: str
    kind: AnswerCheckKind
    passages: tuple[str, ...] = ()
    reference_answer: str = ""
    question_type: str = ""
    difficulty: str = ""


@dataclass(frozen=True)
class Citation:
    """One chunk the reader cited: its id, its article, and its text."""

    chunk_id: str
    article: str
    text: str


@dataclass(frozen=True)
class ReaderResponse:
    """The reader's response for one answer check.

    ``refused`` is the refusal; the verifier never judges prose.
    """

    refused: bool
    citations: tuple[Citation, ...] = ()


@dataclass(frozen=True)
class AnswerCase:
    """One answer check paired with the reader's response for it."""

    check: AnswerCheck
    response: ReaderResponse


@dataclass(frozen=True)
class AnswerFaithfulnessInput:
    """Answer-faithfulness input: the ingested articles plus the cases.

    Supplying ``None`` to :func:`verify` instead of this input leaves the
    suite unrun (v1 supplies no reader responses).
    """

    articles: frozenset[str]
    cases: tuple[AnswerCase, ...]


@dataclass(frozen=True)
class LabeledPair:
    """One labeled pair: two articles, their relation, the listed shared
    concepts, the labeler's quotes, and whether it is a hard negative."""

    source: str
    target: str
    relation: PairRelation
    shared_concepts: tuple[str, ...] = ()
    quotes: tuple[str, ...] = ()
    hard_negative: bool = False


@dataclass(frozen=True)
class StoredLink:
    """One link the graph stored between two articles.

    ``concepts`` are the concept names on a shared-concept link;
    ``evidence_chunks`` is any evidence-chunk text attached to the link;
    ``score`` is carried but never gates anything — presence counts.
    """

    source: str
    target: str
    concepts: tuple[str, ...] = ()
    evidence_chunks: tuple[str, ...] = ()
    score: float | None = None


@dataclass(frozen=True)
class ConnectionValidityInput:
    """Connection-validity input: the pairs plus what the graph stored.

    ``same_theme_links`` are the graph's ``RELATED_TO`` edges and
    ``shared_concept_links`` are the graph's ``SHARES_CONCEPT`` edges with
    the concept names on each. ``similarity_edges`` and ``explicit_links``
    are reported only. The suite runs as soon as the two link types exist;
    it never waits for a reader.
    """

    articles: frozenset[str]
    alias_table: Mapping[str, str]
    pairs: tuple[LabeledPair, ...]
    same_theme_links: tuple[StoredLink, ...] = ()
    shared_concept_links: tuple[StoredLink, ...] = ()
    similarity_edges: tuple[StoredLink, ...] = ()
    explicit_links: tuple[StoredLink, ...] = ()


# ---------------------------------------------------------------------------
# Results
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class AnswerCaseResult:
    """Per-case verdict for answer faithfulness."""

    check: AnswerCheck
    passed: bool
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True)
class AnswerFaithfulnessResult:
    """Answer-faithfulness suite result. Any failed case fails the suite.

    A supplied input with zero cases passes vacuously (nothing failed); the
    report renders the zero count so an empty run stays visible.
    """

    cases: tuple[AnswerCaseResult, ...]

    @property
    def passed(self) -> bool:
        return all(case.passed for case in self.cases)

    @property
    def passed_count(self) -> int:
        return sum(1 for case in self.cases if case.passed)

    @property
    def failed_count(self) -> int:
        return len(self.cases) - self.passed_count


@dataclass(frozen=True)
class PairResult:
    """Per-pair verdict for connection validity.

    ``quote_hits`` lists the labeler quotes found as exact substrings in
    evidence chunks attached to the pair's stored links. They are notes and
    never change the verdict.
    """

    pair: LabeledPair
    passed: bool
    reasons: tuple[str, ...] = ()
    quote_hits: tuple[str, ...] = ()


@dataclass(frozen=True)
class ConnectionValidityResult:
    """Connection-validity suite result plus its report-only tallies.

    A supplied input with zero pairs passes vacuously (nothing failed); the
    report renders the zero count so an empty run stays visible.
    """

    pairs: tuple[PairResult, ...]
    hard_negatives_with_forbidden_link: int = 0
    similarity_edges_by_relation: Mapping[str, int] = field(default_factory=dict)
    explicit_links_by_relation: Mapping[str, int] = field(default_factory=dict)

    @property
    def passed(self) -> bool:
        return all(result.passed for result in self.pairs)

    @property
    def passed_count(self) -> int:
        return sum(1 for result in self.pairs if result.passed)

    @property
    def failed_count(self) -> int:
        return len(self.pairs) - self.passed_count


@dataclass(frozen=True)
class VerificationReport:
    """The two suite results. ``None`` means that suite was not run."""

    answer_faithfulness: AnswerFaithfulnessResult | None = None
    connection_validity: ConnectionValidityResult | None = None


# ---------------------------------------------------------------------------
# The verifier
# ---------------------------------------------------------------------------


def verify(
    *,
    answer_faithfulness: AnswerFaithfulnessInput | None = None,
    connection_validity: ConnectionValidityInput | None = None,
) -> VerificationReport:
    """Score the two suites separately; a missing input leaves that suite unrun.

    An unrun suite is not a pass: callers must treat ``None`` results as
    "no result" and never as success.
    """
    return VerificationReport(
        answer_faithfulness=(
            _verify_answer_faithfulness(answer_faithfulness)
            if answer_faithfulness is not None
            else None
        ),
        connection_validity=(
            _verify_connection_validity(connection_validity)
            if connection_validity is not None
            else None
        ),
    )


def _collapse_whitespace(text: str) -> str:
    return " ".join(text.split())


def _passage_in_chunk(passage: str, chunk_text: str) -> bool:
    """A passage matches when, whitespace collapsed, it lies wholly inside
    that one chunk's text under the same treatment."""
    return _collapse_whitespace(passage) in _collapse_whitespace(chunk_text)


def _verify_answer_case(case: AnswerCase, articles: frozenset[str]) -> AnswerCaseResult:
    check = case.check
    response = case.response
    reasons: list[str] = []

    if check.article not in articles:
        reasons.append(f"article not ingested: {check.article}")
        return AnswerCaseResult(check=check, passed=False, reasons=tuple(reasons))

    outside = sorted({c.article for c in response.citations if c.article != check.article})
    if outside:
        reasons.append("citation from another article: " + ", ".join(outside))

    if check.kind is AnswerCheckKind.POSITIVE:
        if response.refused:
            reasons.append("reader refused a positive check")
        own_chunks = [c.text for c in response.citations if c.article == check.article]
        for passage in check.passages:
            if not any(_passage_in_chunk(passage, text) for text in own_chunks):
                reasons.append(f"passage not found in one cited chunk: {passage!r}")
    else:
        if not response.refused:
            reasons.append("negative was not refused")

    return AnswerCaseResult(check=check, passed=not reasons, reasons=tuple(reasons))


def _verify_answer_faithfulness(answer: AnswerFaithfulnessInput) -> AnswerFaithfulnessResult:
    cases = tuple(_verify_answer_case(case, answer.articles) for case in answer.cases)
    return AnswerFaithfulnessResult(cases=cases)


def _links_between(
    links: tuple[StoredLink, ...], source: str, target: str
) -> list[StoredLink]:
    """Links stored between the two articles, in either direction."""
    return [link for link in links if {link.source, link.target} == {source, target}]


def _build_concept_index(alias_table: Mapping[str, str]) -> dict[str, str]:
    """Map every normalized alias and canonical name to a canonical key."""
    index: dict[str, str] = {}
    for alias, canonical in alias_table.items():
        canonical_key = normalize_label(canonical)
        index.setdefault(canonical_key, canonical_key)
        index[normalize_label(alias)] = canonical_key
    return index


def _concept_key(name: str, index: Mapping[str, str]) -> str:
    normalized = normalize_label(name)
    return index.get(normalized, normalized)


@dataclass(frozen=True)
class _RelationPolicy:
    """Which stored links a pair's relation requires and forbids.

    ``scores_listed_concepts`` marks relations whose listed shared concepts
    must every be named by the shared-concept link (extra concepts are
    always allowed).
    """

    required: tuple[LinkKind, ...]
    forbidden: tuple[LinkKind, ...]
    scores_listed_concepts: bool

    def forbidden_kinds_present(self, presence: Mapping[LinkKind, bool]) -> tuple[LinkKind, ...]:
        """The forbidden kinds the presence map carries, in forbidden order."""
        return tuple(kind for kind in self.forbidden if presence[kind])

    def failure_reasons(self, presence: Mapping[LinkKind, bool]) -> tuple[str, ...]:
        """Reason strings this relation records against a presence map: one
        per required kind the map lacks and one per forbidden kind it
        carries."""
        reasons = [
            f"missing {_LINK_REASON_LABELS[kind]} link"
            for kind in self.required
            if not presence[kind]
        ]
        reasons.extend(
            f"forbidden {_LINK_REASON_LABELS[kind]} link"
            for kind in self.forbidden_kinds_present(presence)
        )
        return tuple(reasons)

    def has_forbidden_link(self, presence: Mapping[LinkKind, bool]) -> bool:
        """Whether the presence map carries a link this relation forbids."""
        return bool(self.forbidden_kinds_present(presence))


_LINK_REASON_LABELS: Mapping[LinkKind, str] = {
    LinkKind.SAME_THEME: "same-theme",
    LinkKind.SHARED_CONCEPT: "shared-concept",
}

_RELATION_POLICIES: Mapping[PairRelation, _RelationPolicy] = {
    PairRelation.STRONGLY_RELATED: _RelationPolicy(
        required=(LinkKind.SAME_THEME, LinkKind.SHARED_CONCEPT),
        forbidden=(),
        scores_listed_concepts=True,
    ),
    PairRelation.PARTIALLY_RELATED: _RelationPolicy(
        required=(LinkKind.SHARED_CONCEPT,),
        forbidden=(LinkKind.SAME_THEME,),
        scores_listed_concepts=True,
    ),
    PairRelation.UNRELATED: _RelationPolicy(
        required=(),
        forbidden=(LinkKind.SAME_THEME, LinkKind.SHARED_CONCEPT),
        scores_listed_concepts=False,
    ),
}


@dataclass(frozen=True)
class _PairOutcome:
    """Internal per-pair verdict plus what the report tallies need."""

    result: PairResult
    hard_negative: bool
    relation: PairRelation
    has_forbidden_link: bool
    similarity_edge_count: int
    explicit_link_count: int


def _verify_pair(
    pair: LabeledPair,
    connection: ConnectionValidityInput,
    concept_index: Mapping[str, str],
) -> _PairOutcome:
    reasons: list[str] = []

    missing = [a for a in (pair.source, pair.target) if a not in connection.articles]
    if missing:
        reasons.append("article not ingested: " + ", ".join(missing))
        return _PairOutcome(
            result=PairResult(pair=pair, passed=False, reasons=tuple(reasons)),
            hard_negative=pair.hard_negative,
            relation=pair.relation,
            has_forbidden_link=False,
            similarity_edge_count=0,
            explicit_link_count=0,
        )

    theme_links = _links_between(connection.same_theme_links, pair.source, pair.target)
    concept_links = _links_between(connection.shared_concept_links, pair.source, pair.target)
    similarity_links = _links_between(connection.similarity_edges, pair.source, pair.target)
    explicit_links = _links_between(connection.explicit_links, pair.source, pair.target)
    present: Mapping[LinkKind, bool] = {
        LinkKind.SAME_THEME: bool(theme_links),
        LinkKind.SHARED_CONCEPT: bool(concept_links),
    }

    policy = _RELATION_POLICIES[pair.relation]
    reasons.extend(policy.failure_reasons(present))

    if policy.scores_listed_concepts:
        stored_keys = {
            _concept_key(name, concept_index)
            for link in concept_links
            for name in link.concepts
        }
        for concept in pair.shared_concepts:
            if _concept_key(concept, concept_index) not in stored_keys:
                reasons.append(f"missing shared concept: {concept}")

    quote_hits = _quote_hits(pair, theme_links + concept_links + similarity_links + explicit_links)

    result = PairResult(
        pair=pair,
        passed=not reasons,
        reasons=tuple(reasons),
        quote_hits=quote_hits,
    )
    return _PairOutcome(
        result=result,
        hard_negative=pair.hard_negative,
        relation=pair.relation,
        has_forbidden_link=policy.has_forbidden_link(present),
        similarity_edge_count=len(similarity_links),
        explicit_link_count=len(explicit_links),
    )


def _quote_hits(pair: LabeledPair, links: list[StoredLink]) -> tuple[str, ...]:
    """Labeler quotes that appear as exact substrings of evidence chunks."""
    if not pair.quotes:
        return ()
    evidence_chunks = [chunk for link in links for chunk in link.evidence_chunks]
    return tuple(
        quote for quote in pair.quotes if any(quote in chunk for chunk in evidence_chunks)
    )


def _verify_connection_validity(
    connection: ConnectionValidityInput,
) -> ConnectionValidityResult:
    concept_index = _build_concept_index(connection.alias_table)
    outcomes = tuple(
        _verify_pair(pair, connection, concept_index) for pair in connection.pairs
    )

    similarity_by_relation = _count_links_by_relation(
        outcomes, lambda outcome: outcome.similarity_edge_count
    )
    explicit_by_relation = _count_links_by_relation(
        outcomes, lambda outcome: outcome.explicit_link_count
    )
    hard_negatives_with_forbidden_link = sum(
        1 for outcome in outcomes if outcome.hard_negative and outcome.has_forbidden_link
    )

    return ConnectionValidityResult(
        pairs=tuple(outcome.result for outcome in outcomes),
        hard_negatives_with_forbidden_link=hard_negatives_with_forbidden_link,
        similarity_edges_by_relation=similarity_by_relation,
        explicit_links_by_relation=explicit_by_relation,
    )


def _count_links_by_relation(
    outcomes: tuple[_PairOutcome, ...],
    link_count: Callable[[_PairOutcome], int],
) -> dict[str, int]:
    """Count stored links by the relation of the pair they connect. Each
    stored edge counts once; edges between articles no benchmark pair lists
    have no relation and are left out."""
    counts = {relation.value: 0 for relation in PairRelation}
    for outcome in outcomes:
        counts[outcome.relation.value] += link_count(outcome)
    return counts


# ---------------------------------------------------------------------------
# Report rendering
# ---------------------------------------------------------------------------


def format_report(report: VerificationReport) -> str:
    """Render the two suite results separately, each case with its own pass
    or fail, plus the connection report's tallies.

    An unrun suite renders as ``NOT RUN`` — never as a pass.
    """
    lines: list[str] = []

    answer = report.answer_faithfulness
    if answer is None:
        lines.append("answer faithfulness: NOT RUN (no reader responses supplied)")
    else:
        total = len(answer.cases)
        verdict = "PASS" if answer.passed else "FAIL"
        lines.append(f"answer faithfulness: {verdict} ({answer.passed_count}/{total} cases)")
        for case in answer.cases:
            marker = "pass" if case.passed else "FAIL"
            lines.append(f"  [{marker}] {_collapse_whitespace(case.check.question)}")
            for reason in case.reasons:
                lines.append(f"      - {reason}")

    connection = report.connection_validity
    if connection is None:
        lines.append("connection validity: NOT RUN (connection input not supplied)")
    else:
        total = len(connection.pairs)
        verdict = "PASS" if connection.passed else "FAIL"
        lines.append(f"connection validity: {verdict} ({connection.passed_count}/{total} pairs)")
        for result in connection.pairs:
            marker = "pass" if result.passed else "FAIL"
            pair = result.pair
            hard_negative = " (hard negative)" if pair.hard_negative else ""
            lines.append(
                f"  [{marker}] {pair.source} -> {pair.target}"
                f" [{pair.relation.value}]{hard_negative}"
            )
            for quote in result.quote_hits:
                lines.append(f"      evidence quote hit: {quote!r}")
            for reason in result.reasons:
                lines.append(f"      - {reason}")
        lines.append(
            f"hard negatives with a forbidden link: {connection.hard_negatives_with_forbidden_link}"
        )
        lines.append(
            "similarity edges by relation: " + _format_counts(connection.similarity_edges_by_relation)
        )
        lines.append(
            "explicit links by relation: " + _format_counts(connection.explicit_links_by_relation)
        )

    return "\n".join(lines)


def _format_counts(counts: Mapping[str, int]) -> str:
    return ", ".join(
        f"{relation.value}={counts.get(relation.value, 0)}" for relation in PairRelation
    )
