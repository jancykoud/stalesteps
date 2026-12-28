from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field


class Verdict(StrEnum):
    WORKS = "works"
    # Still possible, but its own project advises against it.
    DISCOURAGED = "discouraged"
    BROKEN = "broken"
    UNVERIFIABLE = "unverifiable"


OUTDATED = {Verdict.BROKEN, Verdict.DISCOURAGED}


class Tutorial(BaseModel):
    title: str
    text: str
    url: str | None = None
    published_on: date | None = None


class Request(BaseModel):
    """What the person gave: the web address of a tutorial, or its text."""

    url: str = ""
    text: str = ""


class Instruction(BaseModel):
    """Something the tutorial tells its reader to do. `quote` must appear in the tutorial."""

    quote: str = Field(min_length=1)
    claim: str = Field(min_length=1)
    # The npm package the step depends on, or "" when there is none.
    package: str = ""


class Plan(BaseModel):
    checks: list[Instruction]
    # Instructions dropped because their quote is not in the tutorial.
    invented: list[Instruction]


class Origin(StrEnum):
    NPM = "npm"
    GITHUB = "github"


class Lookup(BaseModel):
    """Where to check an instruction: which project, which files, which words.

    `project` is an npm package name, or `owner/repository` on GitHub.
    `files` are patterns on npm ("*.d.ts") and exact paths on GitHub ("CHANGELOG.md").
    """

    origin: Origin
    project: str = Field(min_length=1)
    files: list[str] = Field(min_length=1, max_length=5)
    terms: list[str] = Field(min_length=1, max_length=8)


# Where the npm source puts the name, version and deprecation notice of a package.
REGISTRY_ENTRY = "npm registry entry"
# Where it puts its own comparison of an import with everything the package exports.
EXPORTS_CHECK = "exports checked by code"


class Passage(BaseModel):
    """Text that a source really returned."""

    text: str
    url: str
    location: str
    version: str
    # Unknown for a file on a branch: GitHub's raw files carry no date.
    published_on: date | None = None


class Judgement(BaseModel):
    """What the model believes. Never shown as is: see `guard.check`."""

    verdict: Verdict
    passage_index: int | None = None
    quote: str | None = None
    explanation: str = ""


class Finding(BaseModel):
    instruction: Instruction
    verdict: Verdict
    explanation: str
    evidence: Passage | None = None
    evidence_quote: str | None = None
    # The guard's explanation when it overruled the model.
    rejected_because: str | None = None
    # True when the model gave no usable answer, so nothing was really checked.
    model_failed: bool = False


class Step(BaseModel):
    """One thing the agent did."""

    name: str
    detail: str
    # The quote of the instruction being checked, since several are checked at the same time.
    about: str | None = None


class Report(BaseModel):
    tutorial: Tutorial
    findings: list[Finding]
    # Instructions dropped because their quote is not in the tutorial.
    invented: list[Instruction]
    steps: list[Step]
