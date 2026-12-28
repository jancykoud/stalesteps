import argparse
import hashlib
import sys
from functools import partial
from pathlib import Path

import httpx

from stalesteps.agent import Agent
from stalesteps.llm import ChatModel, ModelError
from stalesteps.models import Report, Request, Step
from stalesteps.omega import Omega, OmegaError, save_request
from stalesteps.sources.all import all_sources
from stalesteps.tracing import traces_sent
from stalesteps.tutorial import TutorialError, read_request


def main() -> int:
    parser = argparse.ArgumentParser(
        prog="stalesteps", description="Check whether the steps of a tutorial still work."
    )
    parser.add_argument("tutorial", help="web address or Markdown file")
    parser.add_argument("--json", action="store_true", help="print the full report as JSON")
    args = parser.parse_args()

    with httpx.Client(timeout=60) as client, traces_sent():
        try:
            agent = Agent(ChatModel.from_env(client), all_sources(client))
            omega = Omega(agent, partial(read_request, client))
            if args.tutorial.startswith(("http://", "https://")):
                request = Request(url=args.tutorial)
            else:
                request = Request(text=Path(args.tutorial).read_text(encoding="utf-8"))
            saved = _file_of(request)
            if not saved.exists():
                save_request(saved, request)
            report = omega.review(saved, _show)
        except KeyboardInterrupt:
            print("\nStopped. Run the same command again to finish this review.", file=sys.stderr)
            return 130
        except (ModelError, OmegaError, TutorialError, OSError) as error:
            print(f"stalesteps: {error}", file=sys.stderr)
            return 1
    print(report.model_dump_json(indent=2) if args.json else render(report))
    return 0


def _file_of(request: Request) -> Path:
    """The same tutorial has the same file, so running the command again finishes the review."""
    name = hashlib.sha256(request.model_dump_json().encode()).hexdigest()[:16]
    return Path(".stalesteps") / f"{name}.json"


def _show(step: Step) -> None:
    if step.name == "resume":
        print(f"Resumed: {step.detail}.", file=sys.stderr)


def render(report: Report) -> str:
    lines = [report.tutorial.title, ""]
    if not report.findings:
        lines.append("No checkable step found.")
    for finding in report.findings:
        lines += [f"[{finding.verdict.upper()}] {finding.instruction.quote}"]
        if finding.evidence:
            source = finding.evidence
            lines += [
                f'  Source: "{finding.evidence_quote}"',
                f"          {source.url} ({source.location})",
            ]
        lines += [f"  {finding.rejected_because or finding.explanation}", ""]
    return "\n".join(lines).rstrip()
