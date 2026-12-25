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


IMPORT = Instruction(quote="import request from 'request'", claim="request has a default export")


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


def test_a_removal_that_was_taken_back_is_no_alert():
    note = PASSAGE.model_copy(update={"text": "The default export was removed", "location": "c.md"})
    check = PASSAGE.model_copy(
        update={"text": "demo 2 exports default.", "location": "exports checked by code"}
    )
    broken = judged(Verdict.BROKEN, quote=note.text)
    assert guard.check(IMPORT, broken, [note]).verdict is Verdict.BROKEN
    assert guard.check(IMPORT, broken, [note, check]).rejected_because == guard.STILL_EXPORTED


def test_a_requirement_for_an_old_version_counts():
    needs = '"peerDependencies": {\n    "react": "^16.0.0-0"\n  }'
    passage = PASSAGE.model_copy(update={"text": needs})
    finding = guard.check(IMPORT, judged(Verdict.BROKEN, quote='"react": "^16.0.0-0"'), [passage])
    assert finding.verdict is Verdict.BROKEN


def test_a_deprecated_package_is_discouraged_and_not_broken():
    notice = '"deprecated": "This package has reached its end of support"'
    passage = PASSAGE.model_copy(update={"text": notice})
    finding = guard.check(STEP, judged(Verdict.BROKEN, quote=notice), [passage])
    assert finding.verdict is Verdict.DISCOURAGED


def test_a_real_quote_with_the_wrong_number_leads_to_its_own_passage():
    other = PASSAGE.model_copy(update={"text": "Nothing to see here", "location": "README.md"})
    finding = guard.check(STEP, judged(index=0), [other, PASSAGE])
    assert finding.verdict is Verdict.DISCOURAGED
    assert finding.evidence == PASSAGE


def test_a_package_that_is_no_longer_maintained_can_still_be_installed():
    passage = PASSAGE.model_copy(
        update={"text": "The request package was removed from the project"}
    )
    finding = guard.check(STEP, judged(Verdict.BROKEN, quote=passage.text), [passage])
    assert finding.verdict is Verdict.DISCOURAGED
