import pytest

from stalesteps.agent import MAX_CHECKS
from stalesteps.evaluate import Case, ExtractionCase, problem_with, score, score_extraction
from stalesteps.models import Finding, Instruction, Lookup, Origin, Passage, Tutorial, Verdict

TUTORIAL = Tutorial(title="T", text="First, call `client.stream()` to start.")


def case(id="c", expected=Verdict.BROKEN, evidence="The stream method was removed", **extra):
    return Case(
        id=id,
        tutorial="https://example.org",
        instruction=Instruction(quote="call client.stream()", claim="c"),
        lookup=Lookup(origin=Origin.GITHUB, project="a/b", files=["f"], terms=["t"]),
        expected=expected,
        evidence=evidence,
        **extra,
    )


class FixedSource:
    def search(self, lookup):
        return [Passage(text="The stream method was removed.", url="u", location="l", version="v")]


def found(verdict, **extra):
    return Finding(instruction=case().instruction, verdict=verdict, explanation="", **extra)


def test_a_model_failure_is_not_a_right_abstention():
    abstain = case("abstain", Verdict.UNVERIFIABLE, None)
    scores = score([(abstain, found(Verdict.UNVERIFIABLE, model_failed=True))])
    assert scores.accepted == 0
    assert scores.model_failures == ["abstain"]


def test_scores_separate_each_kind_of_mistake():
    scores = score(
        [
            (case("right"), found(Verdict.BROKEN)),
            (case("missed"), found(Verdict.WORKS)),
            (case("alarm", Verdict.UNVERIFIABLE, None), found(Verdict.BROKEN)),
            (case("timid", Verdict.WORKS), found(Verdict.UNVERIFIABLE)),
            (case("mild"), found(Verdict.DISCOURAGED)),
            (case("debatable", also_accepted=[Verdict.UNVERIFIABLE]), found(Verdict.UNVERIFIABLE)),
        ]
    )
    assert (scores.total, scores.accepted) == (6, 2)
    assert scores.missed_outdated == ["missed"]
    assert scores.false_alerts == scores.should_have_abstained == ["alarm"]
    assert scores.wrong_severity == ["mild"]
    assert scores.wrong_abstentions == ["timid"]


def test_a_sound_annotation_passes():
    assert problem_with(case(), TUTORIAL, FixedSource()) is None


@pytest.mark.parametrize(
    "bad",
    [
        case(evidence="Streaming works fine"),
        case(evidence=None),
        case(expected=Verdict.UNVERIFIABLE),
    ],
)
def test_a_wrong_annotation_is_caught(bad):
    assert problem_with(bad, TUTORIAL, FixedSource())


def test_a_step_absent_from_the_tutorial_is_caught():
    other = Tutorial(title="T", text="Something else entirely.")
    assert "not quoted" in problem_with(case(), other, FixedSource())


def test_extraction_counts_only_useful_steps():
    case = ExtractionCase(
        tutorial="t", steps={"store": ["createStore"], "mock": ["redux-mock-store"]}
    )
    useful = Instruction(quote="import { createStore } from 'redux'", claim="redux has createStore")
    empty = Instruction(
        quote="yarn add redux-mock-store", claim="redux-mock-store must be installed"
    )
    result = score_extraction([(case, [useful, empty], [])])
    assert (result.found, result.missed) == (1, ["mock"])
    assert result.empty_claims == [empty.claim]
    late = score_extraction([(case, [empty] * MAX_CHECKS + [useful], [])])
    assert late.found == 0
