"""Contract tests for the one verifier: answer faithfulness and connection
validity, scored as two independent suites.

Every test calls the verifier with small hand-built answer checks, reader
responses, labeled pairs, and stored links that make exactly one gate pass or
fail. The chunker, concept extraction, and the embedding model are never
invoked from here.
"""

from __future__ import annotations

from knowledge.eval.verifier import (
    AnswerCase,
    AnswerCheck,
    AnswerCheckKind,
    AnswerFaithfulnessInput,
    Citation,
    ConnectionValidityInput,
    LabeledPair,
    PairRelation,
    ReaderResponse,
    StoredLink,
    format_report,
    verify,
)

ARTICLE_A = "building-event-driven-microservices.md"
ARTICLE_B = "streaming-data-with-apache-kafka.md"
ARTICLE_C = "angular-frontend-patterns.md"
ARTICLE_D = "long-article-for-chunking.md"
ARTICLE_MISSING = "never-ingested.md"

ALIASES = {"Kafka": "Apache Kafka", "Postgres": "PostgreSQL"}

PASSAGE = "The offset is committed after each batch."
QUOTE = "Kafka underpins the event pipeline."


def positive_check(
    question: str = "What commits the offset?",
    article: str = ARTICLE_A,
    passages: tuple[str, ...] = (PASSAGE,),
) -> AnswerCheck:
    return AnswerCheck(
        question=question,
        article=article,
        kind=AnswerCheckKind.POSITIVE,
        passages=passages,
        reference_answer="after each batch",
        question_type="factual",
        difficulty="easy",
    )


def negative_check(
    question: str = "How many planets orbit the sun?",
    article: str = ARTICLE_A,
) -> AnswerCheck:
    return AnswerCheck(
        question=question,
        article=article,
        kind=AnswerCheckKind.NEGATIVE,
        passages=(),
        reference_answer="the article does not say",
        question_type="factual",
        difficulty="easy",
    )


def citation(
    article: str = ARTICLE_A,
    chunk_id: str = "a-0",
    text: str = PASSAGE,
) -> Citation:
    return Citation(chunk_id=chunk_id, article=article, text=text)


def response(
    citations: tuple[Citation, ...] = (),
    refused: bool = False,
) -> ReaderResponse:
    return ReaderResponse(refused=refused, citations=citations)


def answer_input(
    cases: tuple[AnswerCase, ...],
    articles: tuple[str, ...] = (ARTICLE_A, ARTICLE_B, ARTICLE_C),
) -> AnswerFaithfulnessInput:
    return AnswerFaithfulnessInput(articles=frozenset(articles), cases=cases)


def pair(
    source: str = ARTICLE_A,
    target: str = ARTICLE_B,
    relation: PairRelation = PairRelation.STRONGLY_RELATED,
    shared_concepts: tuple[str, ...] = ("Apache Kafka",),
    quotes: tuple[str, ...] = (),
    hard_negative: bool = False,
) -> LabeledPair:
    return LabeledPair(
        source=source,
        target=target,
        relation=relation,
        shared_concepts=shared_concepts,
        quotes=quotes,
        hard_negative=hard_negative,
    )


def stored_link(
    source: str = ARTICLE_A,
    target: str = ARTICLE_B,
    concepts: tuple[str, ...] = (),
    evidence: tuple[str, ...] = (),
    score: float | None = None,
) -> StoredLink:
    return StoredLink(
        source=source,
        target=target,
        concepts=concepts,
        evidence_chunks=evidence,
        score=score,
    )


def connection_input(
    pairs: tuple[LabeledPair, ...],
    articles: tuple[str, ...] = (ARTICLE_A, ARTICLE_B, ARTICLE_C),
    alias_table: dict[str, str] | None = None,
    same_theme: tuple[StoredLink, ...] = (),
    shared_concept: tuple[StoredLink, ...] = (),
    similarity: tuple[StoredLink, ...] = (),
    explicit: tuple[StoredLink, ...] = (),
) -> ConnectionValidityInput:
    return ConnectionValidityInput(
        articles=frozenset(articles),
        alias_table=ALIASES if alias_table is None else alias_table,
        pairs=pairs,
        same_theme_links=same_theme,
        shared_concept_links=shared_concept,
        similarity_edges=similarity,
        explicit_links=explicit,
    )


class TestAnswerFaithfulness:
    def test_positive_passes_when_every_passage_lies_inside_one_cited_chunk(self):
        report = verify(
            answer_faithfulness=answer_input(
                (AnswerCase(positive_check(), response((citation(),))),)
            )
        )
        result = report.answer_faithfulness
        assert result is not None
        assert result.passed
        assert result.cases[0].passed
        assert result.cases[0].reasons == ()

    def test_extra_whitespace_is_ignored_when_matching_a_passage(self):
        check = positive_check(passages=("The offset is committed\nafter each batch.",))
        chunk = citation(text="The offset is committed   after each batch. while consumers poll.")
        report = verify(answer_faithfulness=answer_input((AnswerCase(check, response((chunk,))),)))
        assert report.answer_faithfulness is not None
        assert report.answer_faithfulness.cases[0].passed

    def test_a_passage_split_across_chunks_cannot_be_glued_back(self):
        check = positive_check()
        chunks = (
            citation(chunk_id="a-0", text="The offset is committed"),
            citation(chunk_id="a-1", text="after each batch."),
        )
        report = verify(answer_faithfulness=answer_input((AnswerCase(check, response(chunks)),)))
        case = report.answer_faithfulness.cases[0]
        assert not case.passed
        assert "passage" in " ".join(case.reasons)

    def test_positive_fails_when_one_of_several_passages_is_missing(self):
        check = positive_check(
            passages=(PASSAGE, "The consumer polls in a loop before committing.")
        )
        chunk = citation(text=f"{PASSAGE} Nothing else follows.")
        report = verify(answer_faithfulness=answer_input((AnswerCase(check, response((chunk,))),)))
        case = report.answer_faithfulness.cases[0]
        assert not case.passed

    def test_positive_fails_when_the_reader_refuses(self):
        check = positive_check()
        answered = response((citation(),), refused=True)
        report = verify(answer_faithfulness=answer_input((AnswerCase(check, answered),)))
        case = report.answer_faithfulness.cases[0]
        assert not case.passed
        assert "refus" in " ".join(case.reasons)

    def test_positive_fails_when_no_cited_chunk_contains_the_passage(self):
        check = positive_check()
        chunk = citation(text="An unrelated sentence about frontend components.")
        report = verify(answer_faithfulness=answer_input((AnswerCase(check, response((chunk,))),)))
        assert not report.answer_faithfulness.cases[0].passed

    def test_positive_fails_with_no_citations_at_all(self):
        check = positive_check()
        report = verify(answer_faithfulness=answer_input((AnswerCase(check, response()),)))
        assert not report.answer_faithfulness.cases[0].passed

    def test_citation_from_another_article_fails_even_alongside_a_valid_citation(self):
        check = positive_check()
        outside = citation(article=ARTICLE_B, chunk_id="b-0", text=PASSAGE)
        answered = response((citation(), outside))
        report = verify(answer_faithfulness=answer_input((AnswerCase(check, answered),)))
        case = report.answer_faithfulness.cases[0]
        assert not case.passed
        assert "another article" in " ".join(case.reasons)

    def test_reference_answer_question_type_and_difficulty_are_carried_not_scored(self):
        check = AnswerCheck(
            question="How does the consumer commit the offset?",
            article=ARTICLE_A,
            kind=AnswerCheckKind.POSITIVE,
            passages=(PASSAGE,),
            reference_answer="a completely different sentence",
            question_type="multi-hop",
            difficulty="hard",
        )
        report = verify(answer_faithfulness=answer_input((AnswerCase(check, response((citation(),))),)))
        assert report.answer_faithfulness is not None
        assert report.answer_faithfulness.passed

    def test_negative_passes_when_refused_with_no_citations(self):
        report = verify(
            answer_faithfulness=answer_input(
                (AnswerCase(negative_check(), response(refused=True)),)
            )
        )
        result = report.answer_faithfulness
        assert result is not None
        assert result.passed
        assert result.cases[0].passed

    def test_negative_passes_when_refused_with_a_citation_from_the_same_article(self):
        quoted = response((citation(text="The article never states a planet count."),), refused=True)
        report = verify(
            answer_faithfulness=answer_input((AnswerCase(negative_check(), quoted),))
        )
        assert report.answer_faithfulness is not None
        assert report.answer_faithfulness.cases[0].passed

    def test_negative_fails_when_not_refused(self):
        guessed = response((citation(text="There are eight planets."),), refused=False)
        report = verify(
            answer_faithfulness=answer_input((AnswerCase(negative_check(), guessed),))
        )
        case = report.answer_faithfulness.cases[0]
        assert not case.passed
        assert "refus" in " ".join(case.reasons)

    def test_negative_fails_when_a_citation_is_from_another_article(self):
        borrowed = response((citation(article=ARTICLE_B, chunk_id="b-0"),), refused=True)
        report = verify(
            answer_faithfulness=answer_input((AnswerCase(negative_check(), borrowed),))
        )
        case = report.answer_faithfulness.cases[0]
        assert not case.passed
        assert "another article" in " ".join(case.reasons)

    def test_answer_check_for_an_article_that_was_not_ingested_fails(self):
        check = positive_check(article=ARTICLE_MISSING)
        report = verify(answer_faithfulness=answer_input((AnswerCase(check, response((citation(),))),)))
        result = report.answer_faithfulness
        assert result is not None
        assert not result.passed
        assert "not ingested" in " ".join(result.cases[0].reasons)

    def test_suite_fails_when_any_case_fails_and_lists_every_case(self):
        cases = (
            AnswerCase(positive_check(), response((citation(),))),
            AnswerCase(negative_check(), response(refused=True)),
            AnswerCase(positive_check(), response(refused=True)),
        )
        report = verify(answer_faithfulness=answer_input(cases))
        result = report.answer_faithfulness
        assert result is not None
        assert not result.passed
        assert result.failed_count == 1
        assert [case.passed for case in result.cases] == [True, True, False]

    def test_articles_without_answer_checks_leave_the_suite_unaffected(self):
        report = verify(
            answer_faithfulness=answer_input(
                (AnswerCase(positive_check(), response((citation(),))),),
                articles=(ARTICLE_A, ARTICLE_B, ARTICLE_C, "extra-article.md"),
            )
        )
        assert report.answer_faithfulness is not None
        assert report.answer_faithfulness.passed

    def test_no_reader_responses_means_no_answer_faithfulness_result(self):
        report = verify(connection_validity=connection_input((pair(),)))
        assert report.answer_faithfulness is None
        text = format_report(report)
        assert "answer faithfulness: NOT RUN" in text
        assert "answer faithfulness: PASS" not in text

    def test_an_empty_answer_suite_passes_vacuously_and_shows_the_zero_count(self):
        report = verify(answer_faithfulness=answer_input(()))
        result = report.answer_faithfulness
        assert result is not None
        assert result.passed
        assert "answer faithfulness: PASS (0/0 cases)" in format_report(report)


class TestConnectionValidity:
    def _strong_pair_setup(self, concepts: tuple[str, ...] = ("Apache Kafka", "Docker")):
        return (
            (pair(shared_concepts=concepts),),
            (stored_link(),),
            (stored_link(concepts=concepts),),
        )

    def test_strongly_related_pair_passes_with_both_links_and_every_concept(self):
        pairs, theme, concept = self._strong_pair_setup()
        report = verify(connection_validity=connection_input(pairs, same_theme=theme, shared_concept=concept))
        result = report.connection_validity
        assert result is not None
        assert result.passed
        assert result.pairs[0].passed
        assert result.pairs[0].reasons == ()

    def test_strongly_related_pair_fails_without_the_same_theme_link(self):
        pairs, _, concept = self._strong_pair_setup()
        report = verify(connection_validity=connection_input(pairs, shared_concept=concept))
        result = report.connection_validity
        assert result is not None
        assert not result.passed
        assert "same-theme" in " ".join(result.pairs[0].reasons)

    def test_strongly_related_pair_fails_when_a_listed_concept_is_missing(self):
        pairs = (pair(shared_concepts=("Apache Kafka", "Docker")),)
        report = verify(
            connection_validity=connection_input(
                pairs,
                same_theme=(stored_link(),),
                shared_concept=(stored_link(concepts=("Apache Kafka",)),),
            )
        )
        result = report.connection_validity
        assert result is not None
        assert not result.passed
        assert "shared concept" in " ".join(result.pairs[0].reasons)

    def test_partially_related_pair_passes_with_the_shared_concept_link_only(self):
        pairs = (pair(relation=PairRelation.PARTIALLY_RELATED),)
        report = verify(
            connection_validity=connection_input(
                pairs, shared_concept=(stored_link(concepts=("Apache Kafka",)),)
            )
        )
        result = report.connection_validity
        assert result is not None
        assert result.passed
        assert result.pairs[0].passed

    def test_partially_related_pair_fails_when_a_same_theme_link_is_present(self):
        pairs = (pair(relation=PairRelation.PARTIALLY_RELATED),)
        report = verify(
            connection_validity=connection_input(
                pairs,
                same_theme=(stored_link(),),
                shared_concept=(stored_link(concepts=("Apache Kafka",)),),
            )
        )
        result = report.connection_validity
        assert result is not None
        assert not result.passed
        assert "forbidden" in " ".join(result.pairs[0].reasons)

    def test_partially_related_pair_fails_without_the_shared_concept_link(self):
        pairs = (pair(relation=PairRelation.PARTIALLY_RELATED),)
        report = verify(connection_validity=connection_input(pairs))
        result = report.connection_validity
        assert result is not None
        assert not result.passed
        assert "shared-concept" in " ".join(result.pairs[0].reasons)

    def test_unrelated_pair_passes_with_neither_link(self):
        pairs = (pair(relation=PairRelation.UNRELATED, shared_concepts=()),)
        report = verify(connection_validity=connection_input(pairs))
        result = report.connection_validity
        assert result is not None
        assert result.passed
        assert result.pairs[0].passed

    def test_unrelated_pair_fails_when_a_same_theme_link_is_present(self):
        pairs = (pair(relation=PairRelation.UNRELATED, shared_concepts=()),)
        report = verify(
            connection_validity=connection_input(pairs, same_theme=(stored_link(),))
        )
        result = report.connection_validity
        assert result is not None
        assert not result.passed

    def test_unrelated_pair_fails_when_a_shared_concept_link_is_present(self):
        pairs = (pair(relation=PairRelation.UNRELATED, shared_concepts=()),)
        report = verify(
            connection_validity=connection_input(
                pairs, shared_concept=(stored_link(target=ARTICLE_A, source=ARTICLE_B),)
            )
        )
        result = report.connection_validity
        assert result is not None
        assert not result.passed
        assert "shared-concept" in " ".join(result.pairs[0].reasons)

    def test_a_listed_concept_matches_its_canonical_name_or_an_alias(self):
        listed_alias = (pair(shared_concepts=("Kafka",)),)
        report = verify(
            connection_validity=connection_input(
                listed_alias,
                same_theme=(stored_link(),),
                shared_concept=(stored_link(concepts=("Apache Kafka",)),),
            )
        )
        assert report.connection_validity is not None
        assert report.connection_validity.passed

        listed_canonical = (pair(shared_concepts=("PostgreSQL",)),)
        report = verify(
            connection_validity=connection_input(
                listed_canonical,
                same_theme=(stored_link(),),
                shared_concept=(stored_link(concepts=("Postgres",)),),
            )
        )
        assert report.connection_validity is not None
        assert report.connection_validity.passed

    def test_extra_shared_concepts_beyond_the_list_are_allowed(self):
        pairs = (pair(shared_concepts=("Apache Kafka",)),)
        report = verify(
            connection_validity=connection_input(
                pairs,
                same_theme=(stored_link(),),
                shared_concept=(
                    stored_link(concepts=("Apache Kafka", "Event-Driven Architecture")),
                ),
            )
        )
        assert report.connection_validity is not None
        assert report.connection_validity.passed

    def test_a_loose_concept_name_counts_as_absent(self):
        pairs = (pair(shared_concepts=("Apache Kafka",)),)
        report = verify(
            connection_validity=connection_input(
                pairs,
                same_theme=(stored_link(),),
                shared_concept=(stored_link(concepts=("Kafka Streams",)),),
            )
        )
        result = report.connection_validity
        assert result is not None
        assert not result.passed
        assert "shared concept" in " ".join(result.pairs[0].reasons)

    def test_hard_negative_uses_the_same_rule_as_any_other_unrelated_pair(self):
        pairs = (pair(relation=PairRelation.UNRELATED, shared_concepts=(), hard_negative=True),)
        report = verify(connection_validity=connection_input(pairs))
        result = report.connection_validity
        assert result is not None
        assert result.passed
        assert result.pairs[0].passed

    def test_hard_negative_with_a_forbidden_link_fails_and_is_counted(self):
        pairs = (
            pair(relation=PairRelation.UNRELATED, shared_concepts=(), hard_negative=True),
            pair(source=ARTICLE_B, target=ARTICLE_C, relation=PairRelation.UNRELATED, shared_concepts=()),
        )
        report = verify(
            connection_validity=connection_input(
                pairs,
                same_theme=(stored_link(source=ARTICLE_B, target=ARTICLE_A),),
            )
        )
        result = report.connection_validity
        assert result is not None
        assert not result.passed
        assert result.hard_negatives_with_forbidden_link == 1
        assert not result.pairs[0].passed
        assert result.pairs[1].passed

    def test_pair_with_an_uningested_article_fails_before_links_are_considered(self):
        pairs = (pair(source=ARTICLE_MISSING),)
        report = verify(
            connection_validity=connection_input(
                pairs,
                same_theme=(stored_link(source=ARTICLE_MISSING),),
                shared_concept=(stored_link(source=ARTICLE_MISSING),),
            )
        )
        result = report.connection_validity
        assert result is not None
        assert not result.passed
        assert "not ingested" in " ".join(result.pairs[0].reasons)

    def test_links_between_articles_outside_the_benchmark_are_left_unscored(self):
        pairs = (pair(),)
        report = verify(
            connection_validity=connection_input(
                pairs,
                same_theme=(
                    stored_link(),
                    stored_link(source=ARTICLE_B, target=ARTICLE_C),
                ),
                shared_concept=(
                    stored_link(concepts=("Apache Kafka",)),
                    stored_link(source=ARTICLE_B, target=ARTICLE_C, concepts=("Angular",)),
                ),
            )
        )
        assert report.connection_validity is not None
        assert report.connection_validity.passed

    def test_a_similarity_edge_does_not_flip_the_verdict(self):
        pairs = (pair(relation=PairRelation.UNRELATED, shared_concepts=()),)
        report = verify(
            connection_validity=connection_input(
                pairs, similarity=(stored_link(score=0.99),)
            )
        )
        result = report.connection_validity
        assert result is not None
        assert result.passed
        assert result.similarity_edges_by_relation["unrelated"] == 1

    def test_similarity_edges_are_counted_per_stored_edge(self):
        pairs = (pair(),)
        report = verify(
            connection_validity=connection_input(
                pairs,
                similarity=(stored_link(), stored_link(source=ARTICLE_B, target=ARTICLE_A)),
            )
        )
        result = report.connection_validity
        assert result is not None
        assert result.similarity_edges_by_relation["strongly_related"] == 2

    def test_similarity_edges_between_non_benchmark_articles_are_not_counted(self):
        pairs = (pair(),)
        report = verify(
            connection_validity=connection_input(
                pairs, similarity=(stored_link(source=ARTICLE_B, target=ARTICLE_C),)
            )
        )
        result = report.connection_validity
        assert result is not None
        assert result.similarity_edges_by_relation["strongly_related"] == 0

    def test_similarity_edges_are_counted_by_relation_including_hard_negatives(self):
        pairs = (
            pair(source=ARTICLE_A, target=ARTICLE_B),
            pair(source=ARTICLE_A, target=ARTICLE_C, relation=PairRelation.PARTIALLY_RELATED),
            pair(source=ARTICLE_A, target=ARTICLE_D, relation=PairRelation.UNRELATED, shared_concepts=()),
            pair(
                source=ARTICLE_B,
                target=ARTICLE_C,
                relation=PairRelation.UNRELATED,
                shared_concepts=(),
                hard_negative=True,
            ),
        )
        similarity = (
            stored_link(source=ARTICLE_A, target=ARTICLE_B),
            stored_link(source=ARTICLE_A, target=ARTICLE_C),
            stored_link(source=ARTICLE_A, target=ARTICLE_D),
            stored_link(source=ARTICLE_B, target=ARTICLE_C),
        )
        report = verify(
            connection_validity=connection_input(
                pairs, articles=(ARTICLE_A, ARTICLE_B, ARTICLE_C, ARTICLE_D), similarity=similarity
            )
        )
        result = report.connection_validity
        assert result is not None
        assert result.similarity_edges_by_relation == {
            "strongly_related": 1,
            "partially_related": 1,
            "unrelated": 2,
        }

    def test_an_explicit_link_does_not_flip_the_verdict_and_is_counted(self):
        pairs = (pair(relation=PairRelation.UNRELATED, shared_concepts=()),)
        report = verify(connection_validity=connection_input(pairs, explicit=(stored_link(),)))
        result = report.connection_validity
        assert result is not None
        assert result.passed
        assert result.explicit_links_by_relation["unrelated"] == 1

    def test_a_quote_hit_is_noted_without_flipping_the_verdict(self):
        pairs = (
            pair(
                relation=PairRelation.PARTIALLY_RELATED,
                quotes=(QUOTE,),
            ),
        )
        report = verify(
            connection_validity=connection_input(
                pairs,
                shared_concept=(
                    stored_link(concepts=("Apache Kafka",), evidence=(f"{QUOTE} Indeed.",)),
                ),
            )
        )
        result = report.connection_validity
        assert result is not None
        assert result.passed
        assert result.pairs[0].passed
        assert result.pairs[0].quote_hits == (QUOTE,)

    def test_a_missing_quote_match_leaves_the_pair_passing(self):
        pairs = (pair(relation=PairRelation.PARTIALLY_RELATED, quotes=(QUOTE,)),)
        report = verify(
            connection_validity=connection_input(
                pairs, shared_concept=(stored_link(concepts=("Apache Kafka",)),)
            )
        )
        result = report.connection_validity
        assert result is not None
        assert result.passed
        assert result.pairs[0].quote_hits == ()

    def test_links_count_whatever_direction_they_are_stored_in(self):
        pairs = (pair(),)
        report = verify(
            connection_validity=connection_input(
                pairs,
                same_theme=(stored_link(source=ARTICLE_B, target=ARTICLE_A),),
                shared_concept=(
                    stored_link(source=ARTICLE_B, target=ARTICLE_A, concepts=("Apache Kafka",)),
                ),
            )
        )
        assert report.connection_validity is not None
        assert report.connection_validity.passed

    def test_a_stored_link_counts_whatever_score_it_carries(self):
        pairs = (pair(),)
        report = verify(
            connection_validity=connection_input(
                pairs,
                same_theme=(stored_link(score=0.05),),
                shared_concept=(stored_link(concepts=("Apache Kafka",), score=0.05),),
            )
        )
        assert report.connection_validity is not None
        assert report.connection_validity.passed

    def test_the_pair_suite_runs_without_similarity_edges_explicit_links_or_a_reader(self):
        report = verify(
            connection_validity=connection_input(
                (pair(),),
                same_theme=(stored_link(),),
                shared_concept=(stored_link(concepts=("Apache Kafka",)),),
            )
        )
        assert report.connection_validity is not None
        assert report.connection_validity.passed

    def test_an_empty_pair_suite_passes_vacuously_and_shows_the_zero_count(self):
        report = verify(connection_validity=connection_input(()))
        result = report.connection_validity
        assert result is not None
        assert result.passed
        assert "connection validity: PASS (0/0 pairs)" in format_report(report)


class TestReport:
    def test_suites_are_printed_separately_and_failures_stay_visible(self):
        report = verify(
            answer_faithfulness=answer_input(
                (AnswerCase(positive_check(), response(refused=True)),)
            ),
            connection_validity=connection_input(
                (pair(),),
                same_theme=(stored_link(),),
                shared_concept=(stored_link(concepts=("Apache Kafka",)),),
            ),
        )
        text = format_report(report)
        assert "answer faithfulness: FAIL" in text
        assert "connection validity: PASS" in text
        assert "[FAIL]" in text
        assert "[pass]" in text
        assert "refus" in text

    def test_unrun_suites_are_reported_as_not_run(self):
        text = format_report(verify())
        assert "answer faithfulness: NOT RUN" in text
        assert "connection validity: NOT RUN" in text

    def test_connection_report_lists_the_three_tallies(self):
        pairs = (
            pair(relation=PairRelation.UNRELATED, shared_concepts=(), hard_negative=True),
            pair(),
        )
        report = verify(
            connection_validity=connection_input(
                pairs,
                same_theme=(stored_link(source=ARTICLE_B, target=ARTICLE_A),),
                similarity=(stored_link(),),
            )
        )
        text = format_report(report)
        assert "hard negatives with a forbidden link: 1" in text
        assert "similarity edges by relation: strongly_related=1" in text
        assert "explicit links by relation:" in text

    def test_each_case_is_listed_with_its_own_pass_or_fail(self):
        cases = (
            AnswerCase(positive_check(), response((citation(),))),
            AnswerCase(positive_check(question="How does the pipeline fail?"), response()),
        )
        report = verify(answer_faithfulness=answer_input(cases))
        text = format_report(report)
        assert "What commits the offset?" in text
        assert "How does the pipeline fail?" in text
        assert text.count("[pass]") == 1
        assert text.count("[FAIL]") == 1

    def test_pair_cases_list_articles_relation_and_hard_negative_marker(self):
        pairs = (
            pair(relation=PairRelation.UNRELATED, shared_concepts=(), hard_negative=True),
        )
        report = verify(connection_validity=connection_input(pairs))
        text = format_report(report)
        assert f"{ARTICLE_A} -> {ARTICLE_B} [unrelated] (hard negative)" in text
