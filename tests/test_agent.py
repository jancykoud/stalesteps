import httpx
import pytest
from fakes import ScriptedModel, review

from stalesteps.agent import Agent, Instructions
from stalesteps.cli import render
from stalesteps.llm import ModelError
from stalesteps.models import Instruction, Judgement, Lookup, Origin, Passage, Verdict
from stalesteps.sources import SourceError
from stalesteps.sources.npm import NpmSource
from stalesteps.tutorial import parse_html

REQUEST = Instruction(quote="npm install request", claim="request is a maintained package.")
LOOKUP = Lookup(origin=Origin.NPM, project="request", files=["README.md"], terms=["deprecated"])


PACKAGE = REQUEST.model_copy(update={"package": "request"})
EXPORT = Passage(text="export { createStore }", url="https://x.test", location="a", version="1")
MAIN = Passage(text="exports.go = go", url="https://x.test", location="b", version="1")
UNSURE = Judgement(verdict=Verdict.UNVERIFIABLE, explanation="Not settled.")


def works(passage, index=0, quote=None):
    quote = quote or passage.text
    return Judgement(verdict=Verdict.WORKS, passage_index=index, quote=quote, explanation="Yes.")


class BrokenSource:
    def evidence(self, instruction):
        raise SourceError("offline")

    search = overview = evidence


class FakeSource:
    """Code finds one passage by itself, and another one when asked for the right file."""

    def evidence(self, instruction):
        return [EXPORT]

    def search(self, lookup):
        return [MAIN] if lookup.files == ["lib/main.js"] else []

    def overview(self, project):
        return "Files:\nlib/main.js"


@pytest.fixture
def tutorial(fixture_text):
    return parse_html(fixture_text("page.html"))


def test_a_broken_source_never_produces_a_verdict(tutorial):
    model = ScriptedModel(Instructions(instructions=[REQUEST]), LOOKUP)
    report = review(Agent(model, BrokenSource()), tutorial)
    assert [f.verdict for f in report.findings] == [Verdict.UNVERIFIABLE]
    assert "offline" in [step.detail for step in report.steps]
    assert "UNVERIFIABLE" in render(report)


def test_one_answer_is_enough_when_code_finds_the_proof():
    model = ScriptedModel(works(EXPORT))
    finding = Agent(model, FakeSource()).check(PACKAGE, lambda step: None)
    assert finding.verdict is Verdict.WORKS


def test_the_model_looks_elsewhere_with_the_real_file_list():
    lookup = LOOKUP.model_copy(update={"files": ["lib/main.js"]})
    model = ScriptedModel(UNSURE, lookup, works(MAIN, index=1))
    finding = Agent(model, FakeSource()).check(PACKAGE, lambda step: None)
    assert finding.evidence == MAIN
    assert "lib/main.js" in model.contents[1]
    assert "Not settled." in model.contents[1]


def test_a_package_found_by_the_model_is_read_like_the_others():
    model = ScriptedModel(LOOKUP, works(EXPORT))
    finding = Agent(model, FakeSource()).check(REQUEST, lambda step: None)
    assert finding.evidence == EXPORT


def test_a_badly_copied_quote_can_be_corrected_once():
    model = ScriptedModel(works(EXPORT, quote="export createStore"), works(EXPORT))
    finding = Agent(model, FakeSource()).check(PACKAGE, lambda step: None)
    assert finding.evidence_quote == EXPORT.text
    assert "refused" in model.contents[1]


def test_a_step_without_a_model_answer_does_not_stop_the_others(tutorial):
    other = Instruction(quote="npm install react", claim="react is maintained.", package="react")

    class OneFailure:
        def ask(self, instructions, content, answer):
            if answer is Instructions:
                return Instructions(instructions=[PACKAGE, other])
            if other.quote in content:
                raise ModelError("busy")
            return works(EXPORT)

    seen = []
    report = review(Agent(OneFailure(), FakeSource()), tutorial, seen.append)
    assert [f.instruction for f in report.findings] == [PACKAGE, other]
    assert [f.model_failed for f in report.findings] == [False, True]
    assert {step.about for step in seen} == {None, PACKAGE.quote, other.quote}


def test_an_invented_instruction_is_not_checked(tutorial):
    invented = Instruction(quote="npm install left-pad", claim="left-pad exists")
    model = ScriptedModel(Instructions(instructions=[invented]))
    report = review(Agent(model, BrokenSource()), tutorial)
    assert report.findings == []
    assert report.invented == [invented]


def test_extraction_failure_is_reported(tutorial):
    with pytest.raises(ModelError):
        review(Agent(ScriptedModel(ModelError("no answer")), BrokenSource()), tutorial)


@pytest.mark.live
def test_the_real_registry_shows_that_a_package_is_deprecated(tutorial):
    """The npm registry is real; the model's three answers are scripted."""
    model = ScriptedModel(
        Instructions(instructions=[REQUEST]),
        LOOKUP,
        Judgement(
            verdict=Verdict.DISCOURAGED,
            passage_index=0,
            quote="request has been deprecated",
            explanation="The authors of request no longer maintain it.",
        ),
    )
    with httpx.Client(timeout=60) as client:
        report = review(Agent(model, NpmSource(client)), tutorial)
    [finding] = report.findings
    assert finding.verdict is Verdict.DISCOURAGED
    assert finding.evidence.location == "npm registry entry"
    print(render(report))
