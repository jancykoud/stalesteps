import httpx
import pytest
from fakes import ScriptedModel

from stalesteps.agent import Agent, Instructions
from stalesteps.cli import render
from stalesteps.llm import ModelError
from stalesteps.models import Instruction, Judgement, Lookup, Origin, Passage, Verdict
from stalesteps.sources import SourceError
from stalesteps.sources.npm import NpmSource
from stalesteps.tutorial import parse_html

REQUEST = Instruction(quote="npm install request", claim="request is a maintained package.")
LOOKUP = Lookup(origin=Origin.NPM, project="request", files=["README.md"], terms=["deprecated"])


class BrokenSource:
    def search(self, lookup):
        raise SourceError("offline")

    def overview(self, project):
        return ""


class WarnedSource:
    """The function exists, and the package may warn against it."""

    def __init__(self, *warnings):
        self._warnings = [WARNED.model_copy(update={"text": text}) for text in warnings]

    def search(self, lookup):
        return [WARNED]

    def warnings(self, lookup, instruction):
        return self._warnings


WARNED = Passage(text="export { createStore }", url="https://x.test", location="l", version="1")
EXISTS = Judgement(verdict=Verdict.WORKS, passage_index=0, quote=WARNED.text, explanation="It is.")
OLD = Judgement(
    verdict=Verdict.DISCOURAGED,
    passage_index=0,
    quote="@deprecated use configureStore",
    explanation="Old.",
)


class SecondFileSource:
    """Only the file named in the overview holds the answer."""

    def search(self, lookup):
        if lookup.files != ["lib/main.js"]:
            return []
        return [Passage(text="exports.go = go", url="https://x.test", location="l", version="1")]

    def overview(self, project):
        return "Files:\nlib/main.js"

    def warnings(self, lookup, instruction):
        return []


@pytest.fixture
def tutorial(fixture_text):
    return parse_html(fixture_text("page.html"))


def test_a_broken_source_never_produces_a_verdict(tutorial):
    model = ScriptedModel(Instructions(instructions=[REQUEST]), LOOKUP, LOOKUP, LOOKUP)
    report = Agent(model, BrokenSource()).review(tutorial)
    assert [f.verdict for f in report.findings] == [Verdict.UNVERIFIABLE]
    assert "offline" in render(report)


def test_a_second_lookup_can_use_the_real_file_list():
    model = ScriptedModel(
        LOOKUP,
        LOOKUP.model_copy(update={"files": ["lib/main.js"]}),
        Judgement(
            verdict=Verdict.WORKS, passage_index=0, quote="exports.go = go", explanation="Yes."
        ),
    )
    finding = Agent(model, SecondFileSource()).check(REQUEST, lambda step: None)
    assert finding.verdict is Verdict.WORKS
    assert "lib/main.js" in model.contents[1]


def test_a_badly_copied_quote_can_be_corrected_once():
    wrong = Judgement(
        verdict=Verdict.WORKS, passage_index=0, quote="exports.go is go", explanation=""
    )
    right = wrong.model_copy(update={"quote": "exports.go = go"})
    lookup = LOOKUP.model_copy(update={"files": ["lib/main.js"]})
    model = ScriptedModel(lookup, wrong, right)
    finding = Agent(model, SecondFileSource()).check(REQUEST, lambda step: None)
    assert finding.evidence_quote == "exports.go = go"
    assert "refused" in model.contents[2]


def test_an_export_does_not_hide_a_deprecation():
    model = ScriptedModel(LOOKUP, EXISTS, OLD)
    finding = Agent(model, WarnedSource(OLD.quote)).check(REQUEST, lambda step: None)
    assert finding.verdict is Verdict.DISCOURAGED
    assert finding.evidence_quote == OLD.quote


def test_a_warning_about_something_else_changes_nothing():
    unrelated = Judgement(verdict=Verdict.UNVERIFIABLE, explanation="Another function.")
    model = ScriptedModel(LOOKUP, EXISTS, unrelated)
    finding = Agent(model, WarnedSource("other() is deprecated")).check(REQUEST, lambda step: None)
    assert finding.verdict is Verdict.WORKS
    assert finding.evidence_quote == EXISTS.quote


def test_no_warning_means_no_extra_model_call():
    model = ScriptedModel(LOOKUP, EXISTS)
    assert Agent(model, WarnedSource()).check(REQUEST, lambda s: None).verdict is Verdict.WORKS


def test_an_invented_instruction_is_not_checked(tutorial):
    invented = Instruction(quote="npm install left-pad", claim="left-pad exists")
    model = ScriptedModel(Instructions(instructions=[invented]))
    report = Agent(model, BrokenSource()).review(tutorial)
    assert report.findings == []
    assert report.invented == [invented]


def test_extraction_failure_is_reported(tutorial):
    with pytest.raises(ModelError):
        Agent(ScriptedModel(ModelError("no answer")), BrokenSource()).review(tutorial)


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
        report = Agent(model, NpmSource(client)).review(tutorial)
    [finding] = report.findings
    assert finding.verdict is Verdict.DISCOURAGED
    assert finding.evidence.location == "npm registry entry"
    print(render(report))
