from stalesteps.models import OUTDATED, Finding
from stalesteps.web.store import Opinion, Review


def write_corrections(review: Review) -> str | None:
    """Write a note for the tutorial's author, from the steps a person confirmed only."""
    findings = _confirmed(review)
    if not findings:
        return None
    lines = [f"# Outdated steps in: {review.title}", ""]
    if review.report.tutorial.url:
        lines += [review.report.tutorial.url, ""]
    for finding in findings:
        lines += [
            f"## {_on_one_line(finding.instruction.quote)}",
            "",
            finding.explanation,
            "",
            f'Source: "{_on_one_line(finding.evidence_quote)}"',
            f"{finding.evidence.url} ({finding.evidence.location})",
            "",
        ]
    return "\n".join(lines)


def _confirmed(review: Review) -> list[Finding]:
    if review.report is None:
        return []
    return [
        finding
        for position, finding in enumerate(review.report.findings)
        if finding.verdict in OUTDATED and review.opinions.get(position) is Opinion.CONFIRMED
    ]


def _on_one_line(text: str) -> str:
    return " ".join(text.split())
