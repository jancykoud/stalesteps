"""Lists what a package exports, from the types it ships, to tell whether a name is gone."""

import json
import posixpath
import re
from collections.abc import Callable
from dataclasses import dataclass, field

_COMMENT = re.compile(r"/\*.*?\*/|(?<!:)//[^\n]*", re.DOTALL)
_LIST = re.compile(r"\bexport\s+(?:type\s+)?\{([^}]*)\}")
_DECLARED = re.compile(
    r"\bexport\s+(?:declare\s+)?(?:abstract\s+)?(?:async\s+)?"
    r"(?:const\s+enum|const|let|var|function|class|enum|interface|type|namespace)\s+([\w$]+)"
)
_STAR = re.compile(r"\bexport\s+(?:type\s+)?\*\s+(?:as\s+([\w$]+)\s+)?from\s+['\"]([^'\"]+)['\"]")
_DEFAULT = re.compile(r"\bexport\s+default\b")
_NAMES = r"\{([^}]*)\}"
_MAX_FILES = 200


class Unknown(Exception):
    """The types do not give a complete list, so nothing can be said to be missing."""


@dataclass
class Exports:
    names: set[str] = field(default_factory=set)
    # The file that `import ... from` reads first.
    path: str = ""


# Returns the files of a package and its manifest, or None when there is no such package.
Package = Callable[[str], tuple[dict[str, str], dict] | None]


def list_exports(name: str, package: Package) -> Exports:
    """Follow the types of a package, and of the packages it passes on."""
    found = package(name)
    if found is None:
        raise Unknown
    files, manifest = found
    entry = _entry(manifest, files)
    exports = Exports(path=entry)
    _collect(entry, files, package, exports.names, set(), {name})
    return exports


def imported_names(quote: str, package: str) -> list[str]:
    """Return the names that a line takes from a package; "default" for a whole import."""
    source = rf"(?:from\s+|require\(\s*)['\"]{re.escape(package)}['\"]"
    if not re.search(source, quote):
        return []
    names = []
    if braces := re.search(_NAMES, quote):
        for part in braces[1].split(","):
            words = re.split(r"\s+as\s+|\s*:\s*", part.strip())
            if re.fullmatch(r"[\w$]+", words[0]):
                names.append(words[0])
    if re.search(r"\bimport\s+(?!type\b)[\w$]+\s*(,|\s+from)", quote):
        names.append("default")
    return names


def called_names(quote: str, package: str) -> list[str]:
    """Return the methods called on the whole package, such as `ReactDOM.render()`."""
    plain = re.sub(r"[\W_]", "", package).lower()
    calls = re.findall(r"\b([\w$]+)\.([\w$]+)\s*\(", quote)
    return [name for thing, name in calls if thing.lower() == plain]


def is_module(manifest: dict) -> bool:
    """Older packages have no real default export, yet importing one works."""
    return bool(
        manifest.get("type") == "module"
        or manifest.get("module")
        or '"import"' in json.dumps(manifest.get("exports"))
    )


def _entry(manifest: dict, files: dict[str, str]) -> str:
    root = manifest.get("exports")
    root = root.get(".", root) if isinstance(root, dict) else None
    for path in (_types_in(root), manifest.get("types"), manifest.get("typings"), "index.d.ts"):
        if path and (found := _resolve(posixpath.normpath(path), files)):
            return found
    raise Unknown


def _types_in(conditions) -> str | None:
    """Find the first "types" of an `exports` field, whose conditions can be nested."""
    if not isinstance(conditions, dict):
        return None
    if isinstance(types := conditions.get("types"), str):
        return types
    return next(filter(None, (_types_in(value) for value in conditions.values())), None)


def _collect(
    path: str,
    files: dict[str, str],
    package: Package,
    names: set[str],
    seen: set[str],
    packages: set[str],
) -> None:
    if path in seen:
        return
    seen.add(path)
    if len(seen) > _MAX_FILES:
        raise Unknown
    text = _COMMENT.sub("", files[path])
    # A file without its own import or export only declares modules, in ways too varied to read.
    if re.search(r"\bexport\s*=", text) or not re.search(r"^\s*(import|export)\b", text, re.M):
        raise Unknown
    for listed in _LIST.findall(text):
        for part in filter(str.strip, listed.split(",")):
            names.add(re.split(r"\s+", part.strip())[-1])
    names.update(_DECLARED.findall(text))
    if _DEFAULT.search(text):
        names.add("default")
    for alias, source in _STAR.findall(text):
        if alias:
            names.add(alias)
            continue
        inner: set[str] = set()
        if source.startswith("."):
            target = _resolve(
                posixpath.normpath(posixpath.join(posixpath.dirname(path), source)), files
            )
            if target is None:
                raise Unknown
            _collect(target, files, package, inner, seen, packages)
        elif source in packages:
            raise Unknown
        else:
            found = package(source)
            if found is None:
                raise Unknown
            others, manifest = found
            _collect(_entry(manifest, others), others, package, inner, set(), packages | {source})
        # `export *` passes on everything but the default export.
        names |= inner - {"default"}


def _resolve(path: str, files: dict[str, str]) -> str | None:
    stem = re.sub(r"\.(d\.)?[mc]?[jt]s$", "", path)
    options = [path] if re.search(r"\.d\.[mc]?ts$", path) else []
    options += [f"{stem}.d.ts", f"{stem}.d.mts", f"{stem}.d.cts", f"{path}/index.d.ts"]
    return next((option for option in options if option in files), None)
