import httpx
import pytest

from stalesteps.models import Lookup, Origin
from stalesteps.sources import SourceError
from stalesteps.sources.github import GitHubSource

CHANGELOG = "# Changelog\n\n## 2.6.0 (October 19, 2021)\n" + "\n" * 8 + "* manifests are now GA\n"


def lookup(project="acme/tool", files=("CHANGELOG.md",)):
    return Lookup(origin=Origin.GITHUB, project=project, files=list(files), terms=["now GA"])


def source(files, pins=None):
    def handle(request):
        body = files.get(request.url.path)
        return httpx.Response(404) if body is None else httpx.Response(200, text=body)

    return GitHubSource(httpx.Client(transport=httpx.MockTransport(handle)), pins)


def test_a_changelog_line_keeps_its_release():
    [passage] = source({"/acme/tool/HEAD/CHANGELOG.md": CHANGELOG}).search(lookup())
    assert "manifests are now GA" in passage.text
    assert passage.location.endswith("under '2.6.0 (October 19, 2021)'")
    assert passage.published_on is None


def test_missing_files_are_skipped_when_another_exists():
    found = source({"/acme/tool/HEAD/CHANGELOG.md": CHANGELOG})
    assert len(found.search(lookup(files=["HISTORY.md", "CHANGELOG.md"]))) == 1


def test_no_file_at_all_is_an_error():
    with pytest.raises(SourceError, match="None of these files"):
        source({}).search(lookup())


def test_a_pin_selects_the_version():
    found = source({"/acme/tool/v1/CHANGELOG.md": CHANGELOG}, {"acme/tool": "v1"})
    assert found.search(lookup())[0].url == "https://github.com/acme/tool/blob/v1/CHANGELOG.md"


@pytest.mark.parametrize("project", ["acme", "acme/..", "a/b/c", "acme/tool?x", "https://x/y"])
def test_unsafe_projects_are_refused(project):
    with pytest.raises(SourceError):
        source({}).search(lookup(project))


@pytest.mark.parametrize("path", ["../../secret", "/etc/passwd"])
def test_unsafe_paths_are_refused(path):
    with pytest.raises(SourceError):
        source({}).search(lookup(files=[path]))
