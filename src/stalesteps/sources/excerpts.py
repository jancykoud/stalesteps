import re

from stalesteps.models import Passage

_CONTEXT_LINES = 6
_MAX_WINDOW = 40
_MAX_PASSAGES = 8
_HEADING = re.compile(r"#{1,6}\s+\S")


def excerpts(text: str, path: str, terms: list[str]):
    """Yield (location, excerpt) around each match, merging the ones that overlap."""
    lines = text.splitlines()
    windows: list[list[int]] = []
    for number, line in enumerate(lines):
        if not count_matches(line, terms):
            continue
        start, end = max(0, number - _CONTEXT_LINES), min(len(lines), number + _CONTEXT_LINES + 1)
        if windows and start <= windows[-1][1] and end - windows[-1][0] <= _MAX_WINDOW:
            windows[-1][1] = end
        else:
            windows.append([start, end])
    for start, end in windows:
        location = f"{path}, lines {start + 1}-{end}"
        # In a changelog, the heading above says which release a line belongs to.
        heading = next((x for x in reversed(lines[:start]) if _HEADING.match(x)), None)
        if path.lower().endswith(".md") and heading:
            location += f", under '{heading.lstrip('# ').strip()[:120]}'"
        yield location, "\n".join(lines[start:end])


def count_matches(text: str, terms: list[str]) -> int:
    lowered = text.lower()
    return sum(term.lower() in lowered for term in terms if term.strip())


def best(passages: list[Passage], terms: list[str]) -> list[Passage]:
    """Keep the passages that match the most search terms, best first."""
    return sorted(passages, key=lambda p: -count_matches(p.text, terms))[:_MAX_PASSAGES]
