from datetime import date

import httpx
import pytest

from stalesteps.quotes import contains_quote
from stalesteps.tutorial import TutorialError, parse_html, parse_markdown, read_tutorial


def client(handle):
    return httpx.Client(transport=httpx.MockTransport(handle))


def test_a_page_keeps_its_article_and_its_code(fixture_text):
    tutorial = parse_html(fixture_text("page.html"))
    assert tutorial.title == "Build a counter with React"
    assert tutorial.published_on == date(2018, 5, 4)
    for quote in (
        "npm install request",
        "ReactDOM.render(<App />, document.getElementById('root'));",
        "Run npm run start to see the counter",
    ):
        assert contains_quote(tutorial.text, quote)
    assert "newsletter" not in tutorial.text and "trackVisitor" not in tutorial.text


def test_a_page_without_text_is_refused():
    with pytest.raises(TutorialError):
        parse_html("<html><body></body></html>")


def test_markdown_title_and_date():
    tutorial = parse_markdown("---\ntitle: 'Learn X'\ndate: 2020-01-31\n---\nRun it.\n")
    assert (tutorial.title, tutorial.published_on) == ("Learn X", date(2020, 1, 31))
    assert parse_markdown("# From heading\n").title == "From heading"
    assert parse_markdown("nothing").title == "Untitled tutorial"


def test_follows_a_redirect():
    def handle(request):
        if request.url.path == "/old":
            return httpx.Response(302, headers={"location": "/new"})
        return httpx.Response(200, text="# Found", headers={"content-type": "text/plain"})

    tutorial = read_tutorial(client(handle), "https://example.org/old")
    assert (tutorial.title, tutorial.url) == ("Found", "https://example.org/old")


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8000/x",
        "http://127.0.0.1/x",
        "http://[::1]/x",
        "http://169.254.169.254/latest",
        "file:///etc/passwd",
        "not a url",
        "",
    ],
)
def test_local_addresses_are_never_read(url):
    def handle(request):
        raise AssertionError("no request may leave")

    with pytest.raises(TutorialError):
        read_tutorial(client(handle), url)


def test_a_redirect_cannot_reach_this_machine():
    def handle(request):
        assert request.url.host == "example.org"
        return httpx.Response(302, headers={"location": "http://127.0.0.1/admin"})

    with pytest.raises(TutorialError):
        read_tutorial(client(handle), "https://example.org/")


def test_missing_and_oversized_pages():
    for response in (httpx.Response(404), httpx.Response(200, content=b"x" * 6_000_000)):
        with pytest.raises(TutorialError):
            read_tutorial(client(lambda request, r=response: r), "https://example.org/")
