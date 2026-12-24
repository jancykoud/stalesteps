import io
import json
import re
import tarfile
from datetime import date, datetime
from fnmatch import fnmatch
from urllib.parse import quote

import httpx

from stalesteps.models import REGISTRY_ENTRY, Instruction, Lookup, Passage
from stalesteps.sources import SourceError
from stalesteps.sources.download import download
from stalesteps.sources.excerpts import best, excerpts
from stalesteps.sources.warnings import deprecated_names, names_in, readme_warnings

REGISTRY = "https://registry.npmjs.org"
_NAME = re.compile(r"(@[a-z0-9~-][a-z0-9._~-]*/)?[a-z0-9~-][a-z0-9._~-]*")
_MAX_FILE = 5 * 1024 * 1024
_MAX_LISTED = 150
_MAX_WARNINGS = 8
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

    def warnings(self, lookup: Lookup, instruction: Instruction) -> list[Passage]:
        project = lookup.project
        version, published_on, manifest, archive = self._latest(project)
        names = names_in(instruction, project)
        found = []
        for path, content in _text_files(archive, ["*.d.ts", "*.d.mts", "*.d.cts", "*.md"]):
            if path.lower() == "readme.md":
                found += readme_warnings(content, path)
            elif not path.lower().endswith(".md"):
                found += deprecated_names(content, path, names)
        # Packages often ship the same types several times.
        unique = {text: location for location, text in reversed(found)}
        origin = _origin(project, version, published_on)
        passages = [Passage(text=t, location=where, **origin) for t, where in unique.items()]
        # The comments on the function itself come before the general warnings of the README.
        passages.sort(key=lambda passage: "@deprecated" not in passage.text)
        if manifest.get("deprecated"):
            passages.insert(0, _registry_entry(manifest, origin))
        return passages[:_MAX_WARNINGS]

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


def _origin(name: str, version: str, published_on: date) -> dict:
    return {
        "url": f"https://www.npmjs.com/package/{name}/v/{version}",
        "version": version,
        "published_on": published_on,
    }


def _registry_entry(manifest: dict, origin: dict) -> Passage:
    fields = ("name", "version", "deprecated")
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
