"""Plain code that decides what may be shown. The model cannot talk its way past it."""

import re

from stalesteps.models import (
    EXPORTS_CHECK,
    OUTDATED,
    REGISTRY_ENTRY,
    Finding,
    Instruction,
    Judgement,
    Passage,
    Tutorial,
    Verdict,
)
from stalesteps.quotes import contains_quote

# An alert must rest on a sentence that says so, or on a declared version requirement. Showing
# only the new way of doing something does not prove that the old one is gone.
_SAYS_OUTDATED = re.compile(
    r"deprecat|remov|no longer|legacy|obsolete|unmaintained|not maintained|discontinu"
    r"|unsupported|not support|dropped|replaced|recommend|stasis|end of life"
    r"|peerDependencies|engines",
    re.IGNORECASE,
)


NOT_IN_SOURCE = "The quoted evidence is not in the source."
NOT_OUTDATED = "The quoted evidence does not say that the step is outdated."
STILL_EXPORTED = "The package still exports everything that the step imports."

# What the model is told when it answers again.
ADVICE = {
    NOT_OUTDATED: "A newer way to do the same thing is not enough: quote what says that the old "
    "one is deprecated, removed or limited.",
    STILL_EXPORTED: "So the step is not broken. Answer works, or discouraged if a passage says "
    "that this step is deprecated.",
}


def split_invented(
    tutorial: Tutorial, instructions: list[Instruction]
) -> tuple[list[Instruction], list[Instruction]]:
    """Separate instructions really quoted from the tutorial from invented ones."""
    quoted, invented = [], []
    for instruction in instructions:
        found = contains_quote(tutorial.text, instruction.quote)
        (quoted if found else invented).append(instruction)
    return quoted, invented


def check(instruction: Instruction, judgement: Judgement, passages: list[Passage]) -> Finding:
    """Turn a judgement into a finding. No verified quote, no verdict."""
    if judgement.verdict is Verdict.UNVERIFIABLE:
        return Finding(
            instruction=instruction,
            verdict=Verdict.UNVERIFIABLE,
            explanation=judgement.explanation,
        )

    index = judgement.passage_index
    if index is None or not 0 <= index < len(passages):
        return _reject(instruction, "The verdict does not point to a passage that was retrieved.")
    # Models sometimes copy a real quote and give the number of another passage.
    passage = _find_quote(judgement.quote, [passages[index], *passages])
    if passage is None:
        return _reject(instruction, NOT_IN_SOURCE)
    if judgement.verdict is Verdict.BROKEN and _still_exported(passages):
        return _reject(instruction, STILL_EXPORTED)
    if judgement.verdict in OUTDATED and not _says_outdated(judgement.quote, passage):
        return _reject(instruction, NOT_OUTDATED)
    verdict = judgement.verdict
    about_support = "maintained" in instruction.claim or _in_notice(judgement.quote, passage)
    if verdict is Verdict.BROKEN and about_support:
        # An abandoned package can still be installed.
        verdict = Verdict.DISCOURAGED
    return Finding(
        instruction=instruction,
        verdict=verdict,
        explanation=judgement.explanation,
        evidence=passage,
        evidence_quote=judgement.quote,
    )


def _find_quote(quote: str | None, passages: list[Passage]) -> Passage | None:
    if not quote:
        return None
    return next((one for one in passages if contains_quote(one.text, quote)), None)


def _still_exported(passages: list[Passage]) -> bool:
    """A changelog can announce a removal that a later version took back."""
    checks = [passage for passage in passages if passage.location == EXPORTS_CHECK]
    return bool(checks) and not any("does not export" in check.text for check in checks)


def _in_notice(quote: str, passage: Passage) -> bool:
    # Models often quote the key with the notice.
    _, key, rest = passage.text.partition('"deprecated":')
    notice = key + rest
    return passage.location == REGISTRY_ENTRY and contains_quote(notice, quote)


def _says_outdated(quote: str, passage: Passage) -> bool:
    # Whatever its words, the registry's deprecation notice is one.
    in_notice = _in_notice(quote, passage)
    # A package that asks for an old version of another one does not work with the latest.
    needs = passage.text.partition('"peerDependencies":')[2]
    in_needs = passage.location == REGISTRY_ENTRY and contains_quote(needs, quote)
    not_exported = passage.location == EXPORTS_CHECK and "does not export" in quote
    return in_notice or in_needs or not_exported or bool(_SAYS_OUTDATED.search(quote))


def _reject(instruction: Instruction, why: str) -> Finding:
    return Finding(
        instruction=instruction,
        verdict=Verdict.UNVERIFIABLE,
        explanation="No verified evidence.",
        rejected_because=why,
    )
