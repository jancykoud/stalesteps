"""Picks, in the files of a package, the lines that matter for one step. No model involved."""

import re

from stalesteps.models import Instruction
from stalesteps.sources.warnings import WARNS

_WORD = re.compile(r"[A-Za-z_$][\w$]*")
_IMPORT_WHOLE = re.compile(r"import\s+(\*\s+as\s+)?[\w$]+\s+from|=\s*require\([^)]*\)\s*;?\s*$")
_NOTES = re.compile(r"(^|/)(upgrad|migrat|change|history|release|break)[^/]*\.(md|markdown)$", re.I)
_CODE = re.compile(r"\.(d\.[mc]?ts|ts|[mc]?js)$")
_README = re.compile(r"(^|/)readme[^/]*$", re.I)
_DEFAULT = re.compile(
    r"export default|export =|module\.exports\s*=|\bas default\b|exports\.default"
)
# One name in an export list written over several lines.
_LISTED = re.compile(r"\s*([\w$]+\s+as\s+)?[\w$]+,?\s*$")
_LOADS = re.compile(r"require\(|\bfrom ['\"]")
_AS_CODE = re.compile(r"`|require\(|\w\(")
# Words of the code or of the claim itself, never the name of something a package offers.
_COMMON = set(
    "a add an and as async at await const default deprecate dev does export exports file for from "
    "function has i import in install is it its js json latest let maintained method module new "
    "not npm of package project reads recommended require root save still that the to ts var with "
    "yarn".split()
)
_MAX_LINE = 400
_INTRODUCTION_LINES = 60
_INTRODUCTION_LENGTH = 2500


def names_in(instruction: Instruction, project: str) -> set[str]:
    """Return what the step uses: words of both the quote and the claim, minus the package."""
    shared = set(_WORD.findall(instruction.quote)) & set(_WORD.findall(instruction.claim))
    return shared - set(_WORD.findall(project)) - _COMMON


def is_notes(path: str) -> bool:
    return bool(_NOTES.search(path))


def is_code(path: str) -> bool:
    return bool(_CODE.search(path)) and ".min." not in path


def is_readme(path: str) -> bool:
    return bool(_README.search(path))


def change_notes(text: str, path: str, names: set[str], limit: int) -> list[tuple[str, str]]:
    """Return (location, text) where a changelog or upgrade guide says a name changed."""
    word = _any_word(names)
    lines = text.splitlines()
    heading = ""
    found = []
    for number, line in enumerate(lines):
        if line.startswith("#"):
            heading = line.lstrip("# ").strip()
        if word is None or not word.search(line):
            continue
        # The announcement is on the line itself, or just above an example of the old code.
        if WARNS.search(line):
            score = 2 if _AS_CODE.search(line) else 1
        elif WARNS.search("\n".join(lines[max(0, number - 6) : number])) and "- " not in line[:4]:
            score = 1 if _AS_CODE.search(line) else 0
        else:
            continue
        # An example of the import itself is what the reader wrote.
        score += 2 if _LOADS.search(line) else 0
        found.append((score, number, heading))
    # Best first, then most recent, since changelogs start with the latest version.
    found.sort(key=lambda note: (-note[0], note[1]))
    chosen, end = [], -1
    for _, number, heading in sorted(found[:limit], key=lambda note: note[1]):
        if number < end:
            continue
        start, end = max(0, number - 6), min(len(lines), number + 8)
        where = f"{path}, lines {start + 1}-{end}"
        where += f", under '{heading[:120]}'" if heading else ""
        chosen.append((where, _cut(lines[start:end])))
    return chosen


def mentions(text: str, path: str, instruction: Instruction, names: set[str]):
    """Yield (score, location, text) for the lines that show the function exists."""
    word = _any_word(names)
    wants_default = not names or bool(_IMPORT_WHOLE.search(instruction.quote))
    lines = text.splitlines()
    for number, line in enumerate(lines):
        named = word.search(line) if word else None
        # A declaration proves more than an example in a README.
        if named and ("export" in line or _LISTED.match(line)):
            score = 4
        elif wants_default and is_code(path) and _DEFAULT.search(line):
            score = 3
        elif wants_default and path.endswith("ts") and line.startswith("export {"):
            score = 2
        elif named and is_readme(path):
            score = 2
        else:
            continue
        start, end = max(0, number - 2), min(len(lines), number + 3)
        shown = lines[start:end]
        if named and named.start() > _MAX_LINE // 2:
            shown[number - start] = line[named.start() - _MAX_LINE // 2 :]
        yield score - path.count("/") / 10, f"{path}, lines {start + 1}-{end}", _cut(shown)


def introduction(readme: str, path: str) -> tuple[str, str]:
    """Return (location, text) for the top of a README, where a project says what it is."""
    lines = _cut(readme.splitlines()[:_INTRODUCTION_LINES])
    return f"{path}, lines 1-{_INTRODUCTION_LINES}", lines[:_INTRODUCTION_LENGTH]


def _any_word(names: set[str]) -> re.Pattern | None:
    if not names:
        return None
    return re.compile(rf"(?<![\w$])({'|'.join(map(re.escape, sorted(names)))})(?![\w$])")


def _cut(lines: list[str]) -> str:
    """Bundled files have lines of thousands of characters."""
    return "\n".join(line[:_MAX_LINE] for line in lines)
