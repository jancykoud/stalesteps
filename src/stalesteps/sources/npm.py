import io
import json
import re
import tarfile
from datetime import date, datetime
from fnmatch import fnmatch
from urllib.parse import quote

import httpx

from stalesteps.models import EXPORTS_CHECK, REGISTRY_ENTRY, Instruction, Lookup, Passage
from stalesteps.sources import SourceError
from stalesteps.sources.download import download
from stalesteps.sources.evidence import (
    change_notes,
    introduction,
    is_code,
    is_notes,
    is_readme,
    mentions,
    names_in,
)
from stalesteps.sources.excerpts import best, excerpts
from stalesteps.sources.exports import (
    Unknown,
    called_names,
    imported_names,
    is_module,
    list_exports,
)
from stalesteps.sources.github import RAW
from stalesteps.sources.warnings import deprecated_names, readme_warnings

REGISTRY = "https://registry.npmjs.org"
_NAME = re.compile(r"(@[a-z0-9~-][a-z0-9._~-]*/)?[a-z0-9~-][a-z0-9._~-]*")
_MAX_FILE = 5 * 1024 * 1024
_MAX_LISTED = 150
_MAX_WARNINGS = 4
_MAX_NOTES = 4
_MAX_MENTIONS = 5
_MAX_NAMES = 60
_GITHUB = re.compile(r"github\.com[/:]([\w.-]+/[\w-]+(?:\.(?!git\b)[\w-]+)*)")
_NOTES_ON_GITHUB = ("CHANGELOG.md", "MIGRATION.md", "UPGRADING.md")
_ENTRY_POINTS = ("repository", "main", "module", "types", "typings", "exports")


class NpmSource:
    """Searches the files that a package really ships, in its latest version by default."""

    def __init__(self, client: httpx.Client, pins: dict[str, str] | None = None):
        self._client = client
        self._pins = pins or {}

    def search(self, lookup: Lookup) -> list[Passage]:
        name = lookup.project
        version, published_on, manifest, archive = self._latest(name)
        origin = _origin(name, version, published_on)
        passages = [
            Passage(text=text, location=location, **origin)
            for path, content in _text_files(archive, lookup.files)
            for location, text in excerpts(content, path, lookup.terms)
        ]
        # The most telling fact about a package is not in its files: whether it is deprecated.
        return [_registry_entry(manifest, origin), *best(passages, lookup.terms)]

    def overview(self, project: str) -> str:
        if not _NAME.fullmatch(project):
            return ""
        _, _, manifest, archive = self._latest(project)
        shown = {key: manifest[key] for key in _ENTRY_POINTS if manifest.get(key)}
        # Shallow files first: they are the ones people read and import.
        paths = sorted(_paths(archive), key=lambda path: (path.count("/"), path))
        listed = "\n".join(paths[:_MAX_LISTED])
        hidden = len(paths) - _MAX_LISTED
        more = f"\n({hidden} more files)" if hidden > 0 else ""
        return f"npm package {project}\n{json.dumps(shown)}\nFiles:\n{listed}{more}"

    def evidence(self, instruction: Instruction) -> list[Passage]:
        """Return what the package itself says about the step, without asking the model."""
        name = instruction.package
        version, published_on, manifest, archive = self._latest(name)
        names = names_in(instruction, name)
        origin = _origin(name, version, published_on)

        # Without a function name, the step is about the package as a whole.
        subjects = names or {name}
        against, notes, existing, about = [], [], [], []
        for path, content in _text_files(archive, ["*"]):
            if is_notes(path):
                notes += change_notes(content, path, subjects, _MAX_NOTES)
            elif is_readme(path):
                against += readme_warnings(content, path)
                if not names and "/" not in path:
                    about.append(introduction(content, path))
                existing += mentions(content, path, instruction, names)
            elif is_code(path):
                if path.endswith("ts"):
                    against += deprecated_names(content, path, names)
                existing += mentions(content, path, instruction, names)
        # The comments on the function itself come before the general warnings of the README.
        against.sort(key=lambda found: "@deprecated" not in found[1])
        # An upgrade guide explains what to do, while a changelog lists everything.
        notes.sort(key=lambda found: "change" in found[0].split(",")[0].lower())
        existing.sort(key=lambda found: -found[0])
        chosen = [
            *_distinct(against)[:_MAX_WARNINGS],
            *about,
            *_distinct(notes)[:_MAX_NOTES],
            *_distinct([(where, text) for _, where, text in existing])[:_MAX_MENTIONS],
        ]
        passages = [Passage(text=text, location=where, **origin) for where, text in chosen]
        if checked := self._check_exports(instruction, manifest):
            # After the warnings: a function can still exist and be deprecated.
            place = min(len(_distinct(against)), _MAX_WARNINGS)
            passages.insert(place, Passage(text=checked, location=EXPORTS_CHECK, **origin))
        passages += self._from_github(manifest, subjects, bool(notes), bool(against))
        return [_registry_entry(manifest, origin), *passages]

    def _check_exports(self, instruction: Instruction, manifest: dict) -> str | None:
        """Compare the names a step imports with all the names the package exports."""
        name = instruction.package
        wanted = imported_names(instruction.quote, name)
        if not is_module(manifest):
            wanted = [one for one in wanted if one != "default"]
        # A command line tool can offer an object that it does not export: `jest.mock()`.
        called = [] if manifest.get("bin") else called_names(instruction.quote, name)
        # Only the names of the claim: another step covers the others.
        words = set(re.findall(r"[\w$]+", instruction.claim))
        wanted, called = ([one for one in some if one in words] for some in (wanted, called))
        if not wanted and not called:
            return None
        try:
            exports = list_exports(name, self._types)
        except (Unknown, SourceError):
            return None
        if "default" not in exports.names:
            # Otherwise the methods belong to an object that the list does not describe.
            wanted += called
        if not wanted or not exports.names:
            return None
        lines = [
            f"{name} {manifest['version']} exports {one}."
            if one in exports.names
            else f"{name} {manifest['version']} does not export {one}."
            for one in wanted
        ]
        shown = ", ".join(sorted(exports.names)[:_MAX_NAMES])
        return "\n".join(lines) + f"\nAll names in {exports.path}: {shown}"

    def _types(self, name: str) -> tuple[dict[str, str], dict] | None:
        """Return the type files and the manifest, from `@types` when the package has none."""
        if not _NAME.fullmatch(name):
            return None
        version, _, manifest, archive = self._latest(name)
        files = dict(_text_files(archive, ["*.d.ts", "*.d.mts", "*.d.cts"]))
        if files or name.startswith("@"):
            return files, manifest
        typed, _, manifest, archive = self._latest(f"@types/{name}")
        if typed.split(".")[0] != version.split(".")[0]:
            return None  # These types describe another version.
        return dict(_text_files(archive, ["*.d.ts"])), manifest

    def _from_github(
        self, manifest: dict, names: set[str], has_notes: bool, has_warnings: bool
    ) -> list[Passage]:
        """Read what the archive lacks: often the changelog, or a README updated since."""
        repository = manifest.get("repository") or ""
        address = repository.get("url", "") if isinstance(repository, dict) else repository
        project = _GITHUB.search(address)
        if project is None:
            return []
        found: list[Passage] = []
        for path in [
            *([] if has_warnings else ["README.md"]),
            *([] if has_notes else _NOTES_ON_GITHUB),
        ]:
            ref = self._pins.get(project[1], "HEAD")
            body = download(self._client, f"{RAW}/{project[1]}/{ref}/{path}")
            if body is None:
                continue
            text = body.decode("utf-8", "replace")
            if path == "README.md":
                lines = list(readme_warnings(text, path))[:_MAX_WARNINGS]
            else:
                lines = change_notes(text, path, names, _MAX_NOTES)
            url = f"https://github.com/{project[1]}/blob/{ref}/{path}"
            found += [Passage(text=t, url=url, location=w, version=ref) for w, t in lines]
        return found

    def _latest(self, name: str) -> tuple[str, date, dict, bytes]:
        """Return the version, its date, its manifest and its archive."""
        if not _NAME.fullmatch(name):
            raise SourceError(f"Invalid npm package name: {name!r}")
        body = download(self._client, f"{REGISTRY}/{quote(name, safe='@')}")
        if body is None:
            raise SourceError(f"There is no npm package named {name}.")
        try:
            meta = json.loads(body)
            version = self._pins.get(name) or meta["dist-tags"]["latest"]
            published_on = datetime.fromisoformat(meta["time"][version]).date()
            manifest = meta["versions"][version]
            archive_url = manifest["dist"]["tarball"]
        except (KeyError, ValueError) as error:
            raise SourceError(f"Unexpected npm metadata for {name}.") from error
        if not archive_url.startswith(f"{REGISTRY}/"):
            raise SourceError("The archive is not hosted by the npm registry.")
        archive = download(self._client, archive_url)
        if archive is None:
            raise SourceError(f"The archive of {name} {version} is missing.")
        return version, published_on, manifest, archive


def _distinct(found: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Packages often ship the same text several times: keep the first."""
    first: dict[str, str] = {}
    for where, text in found:
        first.setdefault(text, where)
    return [(where, text) for text, where in first.items()]


def _origin(name: str, version: str, published_on: date) -> dict:
    return {
        "url": f"https://www.npmjs.com/package/{name}/v/{version}",
        "version": version,
        "published_on": published_on,
    }


def _registry_entry(manifest: dict, origin: dict) -> Passage:
    fields = ("name", "version", "deprecated", "peerDependencies")
    status = {key: manifest[key] for key in fields if manifest.get(key)}
    text = json.dumps(status, indent=2, ensure_ascii=False)
    return Passage(text=text, location=REGISTRY_ENTRY, **origin)


def _paths(archive: bytes) -> list[str]:
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
            names = [m.name.split("/", 1)[-1] for m in tar if m.isfile()]
    except tarfile.TarError as error:
        raise SourceError("The npm archive could not be read.") from error
    return [name for name in names if not name.endswith(".map")]


def _text_files(archive: bytes, patterns: list[str]):
    """Read matching files in memory; nothing from the package is written or run."""
    try:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
            for member in tar:
                path = member.name.split("/", 1)[-1]
                if not member.isfile() or member.size > _MAX_FILE:
                    continue
                if not any(fnmatch(path, pattern) for pattern in patterns):
                    continue
                content = tar.extractfile(member)
                if content is None:
                    continue
                try:
                    yield path, content.read().decode("utf-8")
                except UnicodeDecodeError:
                    continue
    except tarfile.TarError as error:
        raise SourceError("The npm archive could not be read.") from error
