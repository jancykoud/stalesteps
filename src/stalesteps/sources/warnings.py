"""Finds what a package says against its own functions, without asking the model."""

import re

from stalesteps.models import Instruction

_COMMENT = re.compile(r"/\*\*.*?\*/", re.DOTALL)
_WORD = re.compile(r"[A-Za-z_$][\w$]*")
_README = re.compile(
    r"deprecat|no longer (maintained|recommended|supported|receive)|not (be )?recommend"
    r"|unmaintained|not maintained|obsolete|be replaced by|long-term stasis",
    re.IGNORECASE,
)
_CONTEXT_LINES = 3


def names_in(instruction: Instruction, project: str) -> set[str]:
    """Return the names the step uses: words of both the quote and the claim, minus the package."""
    shared = set(_WORD.findall(instruction.quote)) & set(_WORD.findall(instruction.claim))
    return shared - set(_WORD.findall(project))


def deprecated_names(types: str, path: str, names: set[str]):
    """Yield (location, text) for each `@deprecated` comment above one of these names."""
    for comment in _COMMENT.finditer(types):
        if "@deprecated" not in comment.group():
            continue
        rest = types[comment.end() :].lstrip()
        declaration = rest.split("\n", 1)[0]
        # Only what comes before the type: `connect` in `declare const connect: Connect`.
        declared = re.split(r"[(:<={]", declaration, maxsplit=1)[0]
        if names.isdisjoint(_WORD.findall(declared)):
            continue
        start = types.count("\n", 0, comment.start()) + 1
        end = start + comment.group().count("\n") + 1
        yield f"{path}, lines {start}-{end}", f"{comment.group()}\n{declaration}"


def readme_warnings(readme: str, path: str):
    """Yield (location, text) around each line that warns against using something."""
    lines = readme.splitlines()
    end = 0
    for number, line in enumerate(lines):
        if number < end or not _README.search(line):
            continue
        start, end = max(0, number - _CONTEXT_LINES), min(len(lines), number + _CONTEXT_LINES + 1)
        yield f"{path}, lines {start + 1}-{end}", "\n".join(lines[start:end])
