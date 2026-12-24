from typing import Protocol

from stalesteps.models import Instruction, Lookup, Origin, Passage


class SourceError(Exception):
    """The source could not answer. The step then stays unverifiable."""


class Source(Protocol):
    def search(self, lookup: Lookup) -> list[Passage]: ...

    def overview(self, project: str) -> str:
        """Say which files the project really has, or return "" when that is unknown."""
        ...

    def warnings(self, lookup: Lookup, instruction: Instruction) -> list[Passage]:
        """Return what the project says against using this function or this package."""
        ...


class Sources:
    """Sends each lookup to the source it names."""

    def __init__(self, by_origin: dict[Origin, Source]):
        self._by_origin = by_origin

    def search(self, lookup: Lookup) -> list[Passage]:
        return self._by_origin[lookup.origin].search(lookup)

    def overview(self, project: str) -> str:
        return "\n".join(filter(None, (s.overview(project) for s in self._by_origin.values())))

    def warnings(self, lookup: Lookup, instruction: Instruction) -> list[Passage]:
        return self._by_origin[lookup.origin].warnings(lookup, instruction)
