import io
import tarfile

import httpx
import pytest

from stalesteps import guard
from stalesteps.models import Instruction, Judgement, Lookup, Origin, Verdict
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

    found = NpmSource(httpx.Client(transport=httpx.MockTransport(handle)))
    found.handle = handle
    return found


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
    quote="import { createStore } from 'demo'",
    claim="The latest demo exports createStore.",
    package="demo",
)
TYPES = b"""/** @deprecated Use `configure` instead. */
export declare function createStore(): Store;
/** @deprecated Old. */
export declare function other(options: createStore): void;
"""


def places(passages):
    return [passage.location for passage in passages]


def test_evidence_is_about_the_function_of_the_step():
    files = {"index.d.ts": TYPES, "esm/index.d.ts": TYPES}
    [_, warning, _, mention, *_] = source(files).evidence(STORE)
    assert warning.location == "index.d.ts, lines 1-2"
    assert "Use `configure` instead" in warning.text
    assert "createStore(): Store" in mention.text


def test_evidence_includes_warnings_of_the_readme_and_the_registry():
    readme = b"# demo\nWe do not recommend using this package.\n"
    [registry, warning] = source({"README.md": readme}, deprecated="Moved.").evidence(STORE)
    assert "Moved." in registry.text
    assert warning.location == "README.md, lines 1-2"


def test_evidence_includes_the_change_announced_in_the_upgrade_guide():
    guide = b"# 2.0\n\n- Added `other`.\n- Removed `createStore`.\n"
    [_, note] = source({"UPGRADING.md": guide}).evidence(STORE)
    assert "Removed `createStore`" in note.text
    assert note.location.endswith("under '2.0'")


def test_a_missing_changelog_is_read_on_github():
    urls = []

    def handle(request):
        urls.append(str(request.url))
        if request.url.path == "/acme/demo/HEAD/CHANGELOG.md":
            return httpx.Response(200, text="Removed `createStore`.")
        return found.handle(request)

    found = source({}, repository={"url": "git+https://github.com/acme/demo.git"})
    client = httpx.Client(transport=httpx.MockTransport(handle))
    [_, note] = NpmSource(client).evidence(STORE)
    assert note.url == "https://github.com/acme/demo/blob/HEAD/CHANGELOG.md"


def test_the_introduction_is_shown_when_the_step_names_no_function():
    step = Instruction(quote="npm i demo", claim="demo is still maintained.", package="demo")
    [_, about] = source({"README.md": b"# demo\nA finished project."}).evidence(step)
    assert "A finished project." in about.text


def test_evidence_says_when_an_import_is_gone():
    found = source({"index.d.ts": b"export declare function configure(): void;"})
    [_, check] = found.evidence(STORE)
    assert check.location == "exports checked by code"
    assert check.text.startswith("demo 2.0.0 does not export createStore.")
    judgement = Judgement(
        verdict=Verdict.BROKEN,
        passage_index=1,
        quote="demo 2.0.0 does not export createStore.",
    )
    assert guard.check(STORE, judgement, [found.evidence(STORE)[0], check]).evidence == check


def test_a_method_called_on_a_package_is_compared_with_its_exports():
    types = {"index.d.ts": b"export declare function configure(): void;"}
    step = Instruction(
        quote="demo.mock('../request');", claim="demo has a mock method.", package="demo"
    )
    [_, check] = source(types).evidence(step)
    assert check.text.startswith("demo 2.0.0 does not export mock.")
    # The object that a command line tool gives to the files it runs is not one of its exports.
    [_] = source(types, bin={"demo": "bin/demo.js"}).evidence(step)
