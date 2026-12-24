import re
from urllib.parse import quote

import httpx

from stalesteps.models import Instruction, Lookup, Passage
from stalesteps.sources import SourceError
from stalesteps.sources.download import download
from stalesteps.sources.excerpts import best, excerpts

RAW = "https://raw.githubusercontent.com"
_PROJECT = re.compile(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+")


class GitHubSource:
    """Searches files of a public repository, on its default branch unless pinned."""

    def __init__(self, client: httpx.Client, pins: dict[str, str] | None = None):
        self._client = client
        self._pins = pins or {}

    def search(self, lookup: Lookup) -> list[Passage]:
        project = lookup.project
        if not _PROJECT.fullmatch(project) or project.split("/")[1] in (".", ".."):
            raise SourceError(f"Invalid GitHub repository: {project!r}")
        ref = self._pins.get(project, "HEAD")

        passages: list[Passage] = []
        found_a_file = False
        for path in lookup.files:
            if path.startswith("/") or ".." in path.split("/"):
                raise SourceError(f"Invalid file path: {path!r}")
            body = download(self._client, f"{RAW}/{project}/{ref}/{quote(path)}")
            if body is None:
                continue
            found_a_file = True
            for location, text in excerpts(body.decode("utf-8", "replace"), path, lookup.terms):
                passages.append(
                    Passage(
                        text=text,
                        url=f"https://github.com/{project}/blob/{ref}/{quote(path)}",
                        location=location,
                        version=ref,
                    )
                )
        if not found_a_file:
            raise SourceError(f"None of these files exist in {project}: {', '.join(lookup.files)}")
        return best(passages, lookup.terms)

    def warnings(self, lookup: Lookup, instruction: Instruction) -> list[Passage]:
        return []  # Only a package says which version of its types and README applies.

    def overview(self, project: str) -> str:
        # Listing a repository needs GitHub's API, which has a low limit without an account.
        return ""
