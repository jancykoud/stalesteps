import pytest

from stalesteps import guard
from stalesteps.models import Instruction, Judgement, Passage, Tutorial, Verdict

TUTORIAL = Tutorial(title="T", text="Run `yarn add request` in your project.")
STEP = Instruction(quote="yarn add request", claim="request is maintained")
PASSAGE = Passage(
    text='"deprecated": "request has been deprecated"',
    url="https://example.org",
    location="npm registry entry",
    version="2.0.0",
)


def judged(verdict=Verdict.DISCOURAGED, index=0, quote="request has been deprecated"):
    return Judgement(verdict=verdict, passage_index=index, quote=quote, explanation="e")


def test_verified_evidence_is_kept():
    finding = guard.check(STEP, judged(), [PASSAGE])
    assert finding.verdict is Verdict.DISCOURAGED
    assert finding.evidence == PASSAGE


def test_invented_evidence_becomes_unverifiable():
    finding = guard.check(STEP, judged(quote="request is broken since 2020"), [PASSAGE])
    assert finding.verdict is Verdict.UNVERIFIABLE
    assert finding.evidence is None
    assert finding.rejected_because


def test_a_step_that_works_needs_evidence_too():
    finding = guard.check(STEP, judged(Verdict.WORKS, quote=None), [PASSAGE])
    assert finding.verdict is Verdict.UNVERIFIABLE


@pytest.mark.parametrize("index", [None, -1, 1])
def test_passage_index_out_of_range(index):
    assert guard.check(STEP, judged(index=index), [PASSAGE]).verdict is Verdict.UNVERIFIABLE


def test_invented_instructions_are_separated():
    fake = Instruction(quote="yarn add left-pad", claim="left-pad exists")
    assert guard.split_invented(TUTORIAL, [STEP, fake]) == ([STEP], [fake])


def test_an_alert_needs_words_that_say_so():
    passage = PASSAGE.model_copy(update={"text": "const io = new Server(httpServer)"})
    finding = guard.check(STEP, judged(Verdict.BROKEN, quote=passage.text), [passage])
    assert finding.verdict is Verdict.UNVERIFIABLE
    assert "does not say" in finding.rejected_because


def test_any_registry_deprecation_notice_counts():
    notice = "This version should not be used!"
    passage = PASSAGE.model_copy(
        update={"text": f'"name": "old-package",\n"deprecated": "{notice}"'}
    )
    assert guard.check(STEP, judged(quote=notice), [passage]).verdict is Verdict.DISCOURAGED
    name = judged(quote='"name": "old-package"')
    assert guard.check(STEP, name, [passage]).verdict is Verdict.UNVERIFIABLE
