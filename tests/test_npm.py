import io
import tarfile

import httpx
import pytest

from stalesteps.models import Instruction, Lookup, Origin
from stalesteps.sources import SourceError
from stalesteps.sources.npm import REGISTRY, NpmSource


def lookup(project, *terms, files=("*",)):
    return Lookup(origin=Origin.NPM, project=project, files=list(files), terms=list(terms))


def archive(files):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for path, content in files.items():
            info = tarfile.TarInfo(f"package/{path}")
            info.size = len(content)
            tar.addfile(info, io.BytesIO(content))
    return buffer.getvalue()


def source(files, tarball=f"{REGISTRY}/demo/-/demo-2.0.0.tgz", **manifest):
    meta = {
        "dist-tags": {"latest": "2.0.0"},
        "time": {"2.0.0": "2024-05-01T10:00:00.000Z"},
        "versions": {"2.0.0": {"version": "2.0.0", "dist": {"tarball": tarball}, **manifest}},
    }

    def handle(request):
        if request.url.path == "/demo":
            return httpx.Response(200, json=meta)
        if request.url.path.endswith(".tgz"):
            return httpx.Response(200, content=archive(files))
        return httpx.Response(404)

    return NpmSource(httpx.Client(transport=httpx.MockTransport(handle)))


def test_returns_the_matching_lines_with_their_origin():
    lines = [f"line {n}" for n in range(1, 41)]
    lines[19] = "Streaming is supported"
    found = source({"README.md": "\n".join(lines).encode(), "bin.dat": b"\xff\xfestreaming"})
    [_, passage] = found.search(lookup("demo", "streaming"))
    assert "Streaming is supported" in passage.text
    assert passage.location == "README.md, lines 14-26"
    assert (passage.version, str(passage.published_on)) == ("2.0.0", "2024-05-01")


def test_best_match_comes_first_and_pattern_filters():
    found = source({"a.md": b"alpha", "b.md": b"alpha beta", "c.js": b"alpha beta"})
    [_, *passages] = found.search(lookup("demo", "alpha", "beta", files=["*.md"]))
    assert [p.location.split(",")[0] for p in passages] == ["b.md", "a.md"]


def test_a_deprecated_package_is_always_shown():
    [passage] = source({}, deprecated="Use `other` instead.").search(lookup("demo", "x"))
    assert '"deprecated": "Use `other` instead."' in passage.text
    assert passage.location == "npm registry entry"


@pytest.mark.parametrize("name", ["../etc", "demo?x=1", "https://evil.example", "@a/b/c"])
def test_unsafe_names_are_refused(name):
    with pytest.raises(SourceError):
        source({}).search(lookup(name, "x"))


def test_archive_from_another_host_is_refused():
    with pytest.raises(SourceError):
        source({}, "https://evil.example/x.tgz").search(lookup("demo", "x"))


def test_unknown_package():
    with pytest.raises(SourceError):
        source({}).search(lookup("missing", "x"))


def test_the_overview_lists_real_files_and_entry_points():
    found = source({"lib/a/b.js": b"", "index.js": b"", "index.js.map": b""}, main="index.js")
    text = found.overview("demo")
    assert '"main": "index.js"' in text
    assert text.endswith("Files:\nindex.js\nlib/a/b.js")


STORE = Instruction(
    quote="import { createStore } from 'demo'", claim="The latest demo exports createStore."
)
TYPES = b"""/** @deprecated Use `configure` instead. */
export declare function createStore(): Store;
/** @deprecated Old. */
export declare function other(options: createStore): void;
/** Fine. */
export declare function configure(): Store;
"""


def test_warnings_are_about_the_function_of_the_step():
    found = source({"index.d.ts": TYPES, "esm/index.d.ts": TYPES}).warnings(
        lookup("demo", "x"), STORE
    )
    assert [p.location for p in found] == ["index.d.ts, lines 1-2"]
    assert "Use `configure` instead" in found[0].text


def test_warnings_include_the_readme_and_the_registry():
    readme = b"# demo\nWe do not recommend using this package.\n"
    found = source({"README.md": readme, "CHANGELOG.md": b"x is deprecated"}, deprecated="Moved.")
    warnings = found.warnings(lookup("demo", "x"), STORE)
    assert [p.location for p in warnings] == ["npm registry entry", "README.md, lines 1-2"]


def test_a_healthy_package_has_no_warning():
    assert (
        source({"README.md": b"# demo\nWe recommend it."}).warnings(lookup("demo", "x"), STORE)
        == []
    )
