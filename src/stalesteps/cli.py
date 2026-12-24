import argparse
import sys
from pathlib import Path

import httpx

from stalesteps.agent import Agent
from stalesteps.llm import ChatModel, ModelError
from stalesteps.models import Report
from stalesteps.sources.all import all_sources
from stalesteps.tracing import traces_sent
from stalesteps.tutorial import TutorialError, parse_markdown, read_tutorial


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
            if args.tutorial.startswith(("http://", "https://")):
                tutorial = read_tutorial(client, args.tutorial)
            else:
                tutorial = parse_markdown(Path(args.tutorial).read_text(encoding="utf-8"))
            report = agent.review(tutorial)
        except (ModelError, TutorialError, OSError) as error:
            print(f"stalesteps: {error}", file=sys.stderr)
            return 1
    print(report.model_dump_json(indent=2) if args.json else render(report))
    return 0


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
