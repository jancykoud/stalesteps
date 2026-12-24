import httpx

from stalesteps.models import Origin
from stalesteps.sources import Sources
from stalesteps.sources.github import GitHubSource
from stalesteps.sources.npm import NpmSource


def all_sources(client: httpx.Client, pins: dict[str, str] | None = None) -> Sources:
    return Sources({Origin.NPM: NpmSource(client, pins), Origin.GITHUB: GitHubSource(client, pins)})
