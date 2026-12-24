"""Plain code that decides what may be shown. The model cannot talk its way past it."""

import re

from stalesteps.models import (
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
    passage = passages[index]
    if not judgement.quote or not contains_quote(passage.text, judgement.quote):
        return _reject(instruction, "The quoted evidence is not in the source.")
    if judgement.verdict in OUTDATED and not _says_outdated(judgement.quote, passage):
        return _reject(instruction, "The quoted evidence does not say that the step is outdated.")
    return Finding(
        instruction=instruction,
        verdict=judgement.verdict,
        explanation=judgement.explanation,
        evidence=passage,
        evidence_quote=judgement.quote,
    )


def _says_outdated(quote: str, passage: Passage) -> bool:
    # Whatever its words, the registry's deprecation notice is one.
    notice = passage.text.partition('"deprecated":')[2]
    in_notice = passage.location == REGISTRY_ENTRY and contains_quote(notice, quote)
    return in_notice or bool(_SAYS_OUTDATED.search(quote))


def _reject(instruction: Instruction, why: str) -> Finding:
    return Finding(
        instruction=instruction,
        verdict=Verdict.UNVERIFIABLE,
        explanation="No verified evidence.",
        rejected_because=why,
    )
