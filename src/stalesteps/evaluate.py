"""Checks the annotated cases, then scores the agent on them."""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import httpx
from pydantic import BaseModel, Field

from stalesteps.agent import MAX_CHECKS, Agent
from stalesteps.llm import ChatModel, ModelError
from stalesteps.models import OUTDATED, Finding, Instruction, Lookup, Tutorial, Verdict
from stalesteps.quotes import contains_quote
from stalesteps.sources import Source, SourceError
from stalesteps.sources.all import all_sources
from stalesteps.sources.download import download
from stalesteps.tracing import set_output, span, traces_sent
from stalesteps.tutorial import parse_markdown


class Case(BaseModel):
    id: str
    # A Markdown tutorial at a fixed version.
    tutorial: str
    instruction: Instruction
    lookup: Lookup
    expected: Verdict
    evidence: str | None = None
    also_accepted: list[Verdict] = Field(default_factory=list)
    pins: dict[str, str] = Field(default_factory=dict)
    note: str = ""


class Scores(BaseModel):
    total: int
    accepted: int
    # Called a good step outdated: the costliest mistake.
    false_alerts: list[str]
    missed_outdated: list[str]
    # Saw that the step is outdated, but mixed up "broken" and "discouraged".
    wrong_severity: list[str]
    wrong_abstentions: list[str]
    should_have_abstained: list[str]
    # The model gave no usable answer. Never counted as a right abstention.
    model_failures: list[str]


class ExtractionCase(BaseModel):
    """What the agent must find when it reads a whole tutorial."""

    tutorial: str
    # By case id, the wordings that show a step was found: any one is enough.
    steps: dict[str, list[str]]


class ExtractionScore(BaseModel):
    total: int
    found: int
    missed: list[str]
    # Claims that any published package satisfies, so checking them proves nothing.
    empty_claims: list[str]
    invented: int


_EMPTY_CLAIM = re.compile(
    r"\b(must|should|can|needs? to) be (installed|added|imported)|\bis installed\b|\bexists\b",
    re.IGNORECASE,
)


def score_extraction(
    results: list[tuple[ExtractionCase, list[Instruction], list[Instruction]]],
) -> ExtractionScore:
    missed, empty, invented, total = [], [], 0, 0
    for case, quoted, made_up in results:
        # The agent does not check the steps beyond its limit, so they are not found.
        checked = quoted[:MAX_CHECKS]
        useful = [i for i in checked if not _EMPTY_CLAIM.search(i.claim)]
        texts = [f"{i.quote} {i.claim}".lower() for i in useful]
        missed += [
            id
            for id, wordings in case.steps.items()
            if not any(wording.lower() in text for wording in wordings for text in texts)
        ]
        empty += [i.claim for i in checked if i not in useful]
        invented += len(made_up)
        total += len(case.steps)
    return ExtractionScore(
        total=total,
        found=total - len(missed),
        missed=missed,
        empty_claims=empty,
        invented=invented,
    )


def score(results: list[tuple[Case, Finding]]) -> Scores:
    answered = [(c, f.verdict) for c, f in results if not f.model_failed]
    wrong = [(c, v) for c, v in answered if not is_accepted(c, v)]
    return Scores(
        total=len(results),
        accepted=len(answered) - len(wrong),
        false_alerts=[c.id for c, v in wrong if v in OUTDATED and c.expected not in OUTDATED],
        missed_outdated=[c.id for c, v in wrong if c.expected in OUTDATED and v not in OUTDATED],
        wrong_severity=[c.id for c, v in wrong if c.expected in OUTDATED and v in OUTDATED],
        wrong_abstentions=[c.id for c, v in wrong if v is Verdict.UNVERIFIABLE],
        should_have_abstained=[c.id for c, _ in wrong if c.expected is Verdict.UNVERIFIABLE],
        model_failures=[c.id for c, f in results if f.model_failed],
    )


def is_accepted(case: Case, verdict: Verdict) -> bool:
    return verdict is case.expected or verdict in case.also_accepted


def problem_with(case: Case, tutorial: Tutorial, source: Source) -> str | None:
    """Explain why an annotation cannot be trusted, or return None."""
    if not contains_quote(tutorial.text, case.instruction.quote):
        return "the step is not quoted from the tutorial"
    try:
        passages = source.search(case.lookup)
    except SourceError as error:
        return str(error)
    if not passages:
        return "the lookup finds nothing"
    if case.expected is Verdict.UNVERIFIABLE:
        return "an abstention needs no evidence" if case.evidence else None
    if not case.evidence:
        return "the verdict has no evidence"
    if not any(contains_quote(passage.text, case.evidence) for passage in passages):
        return "the evidence is not in the passages"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(prog="stalesteps-eval", description=__doc__)
    parser.add_argument("cases", type=Path)
    parser.add_argument(
        "--check-only", action="store_true", help="check the annotations without a model"
    )
    parser.add_argument(
        "--extraction", action="store_true", help="score the reading of whole tutorials"
    )
    args = parser.parse_args()
    if args.extraction:
        return _run_extraction(args.cases)
    cases = [Case.model_validate(item) for item in json.loads(args.cases.read_text("utf-8"))]

    with httpx.Client(timeout=60) as client:
        try:
            if args.check_only:
                return _check(cases, client)
            with traces_sent():
                return _run(cases, client)
        except (ModelError, SourceError) as error:
            print(f"stalesteps-eval: {error}", file=sys.stderr)
            return 1


def _check(cases: list[Case], client: httpx.Client) -> int:
    failures = 0
    for case in cases:
        problem = problem_with(case, _tutorial(case, client), all_sources(client, case.pins))
        failures += problem is not None
        print(f"{'FAIL' if problem else 'ok':4} {case.id}{f': {problem}' if problem else ''}")
    counts = Counter(case.expected.value for case in cases)
    print(f"\n{len(cases)} cases {dict(counts)}, {failures} to fix")
    return 1 if failures else 0


def _run(cases: list[Case], client: httpx.Client) -> int:
    model = ChatModel.from_env(client)
    results = []
    for case in cases:
        agent = Agent(model, all_sources(client, case.pins))
        with span(f"case {case.id}", "CHAIN", case.instruction.claim) as current:
            finding = agent.check(case.instruction, lambda step: None)
            set_output(current, finding.verdict)
            _trace_score(case, finding)
        results.append((case, finding))
        print(f"{case.id}: {finding.verdict} (expected {case.expected})", file=sys.stderr)
    print(score(results).model_dump_json(indent=2))
    return 0


def _run_extraction(path: Path) -> int:
    cases = [ExtractionCase.model_validate(item) for item in json.loads(path.read_text("utf-8"))]
    results = []
    with httpx.Client(timeout=60) as client:
        try:
            agent = Agent(ChatModel.from_env(client), all_sources(client))
            with traces_sent():
                for case in cases:
                    tutorial = _tutorial(case, client)
                    with span("extract steps", "CHAIN", case.tutorial) as current:
                        quoted, invented = agent.extract(tutorial)
                        set_output(current, "\n".join(i.claim for i in quoted))
                    results.append((case, quoted, invented))
                    print(f"{case.tutorial}: {len(quoted)} steps", file=sys.stderr)
        except (ModelError, SourceError) as error:
            print(f"stalesteps-eval: {error}", file=sys.stderr)
            return 1
    print(score_extraction(results).model_dump_json(indent=2))
    return 0


def _trace_score(case: Case, finding: Finding) -> None:
    if finding.model_failed:
        return
    accepted = is_accepted(case, finding.verdict)
    with span("verdict_correct", "EVALUATOR", finding.verdict) as current:
        current.set_attributes(
            {
                "gen_ai.evaluation.name": "verdict_correct",
                "gen_ai.evaluation.score.value": float(accepted),
                "gen_ai.evaluation.score.label": "pass" if accepted else "fail",
                "gen_ai.evaluation.explanation": f"Expected {case.expected}.",
            }
        )


def _tutorial(case: Case | ExtractionCase, client: httpx.Client) -> Tutorial:
    body = download(client, case.tutorial)
    if body is None:
        raise SourceError(f"{case.tutorial} does not exist.")
    return parse_markdown(body.decode("utf-8"))


if __name__ == "__main__":
    sys.exit(main())
