import re
from datetime import date
from ipaddress import ip_address
from urllib.parse import urljoin, urlsplit

import httpx
import trafilatura

from stalesteps.models import Request, Tutorial

MAX_LENGTH = 200_000
_MAX_BYTES = 5 * 1024 * 1024
_MAX_REDIRECTS = 5
_FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)


class TutorialError(Exception):
    """The tutorial could not be read."""


def read_request(client: httpx.Client, request: Request) -> Tutorial:
    return read_tutorial(client, request.url) if request.url else parse_markdown(request.text)


def read_tutorial(client: httpx.Client, url: str) -> Tutorial:
    """Read a tutorial from a web page or a Markdown file."""
    response = _get(client, url)
    if "html" in response.headers.get("content-type", ""):
        tutorial = parse_html(response.text)
    else:
        tutorial = parse_markdown(response.text)
    if len(tutorial.text) > MAX_LENGTH:
        raise TutorialError("This tutorial is too long to check.")
    tutorial.url = url
    return tutorial


def parse_html(html: str) -> Tutorial:
    """Keep the article and drop the menus, comments and scripts around it."""
    page = trafilatura.bare_extraction(
        html, include_comments=False, favor_recall=True, with_metadata=True
    )
    if page is None or not page.text:
        raise TutorialError("This page has no text that can be read.")
    return Tutorial(
        title=page.title or "Untitled tutorial",
        text=page.text,
        published_on=_to_date(page.date),
    )


def parse_markdown(markdown: str) -> Tutorial:
    markdown = markdown.replace("\r\n", "\n")
    front = _FRONT_MATTER.match(markdown)
    fields = front.group(1) if front else ""
    body = markdown[front.end() :] if front else markdown
    title = re.search(r"^title:\s*(.+)$", fields, re.M) or re.search(r"^#\s+(.+)$", body, re.M)
    day = re.search(r"^date:\s*['\"]?(\d{4}-\d{2}-\d{2})", fields, re.M)
    return Tutorial(
        title=title.group(1).strip().strip("'\"") if title else "Untitled tutorial",
        text=body,
        published_on=_to_date(day.group(1)) if day else None,
    )


def _get(client: httpx.Client, url: str) -> httpx.Response:
    for _ in range(_MAX_REDIRECTS + 1):
        _refuse_local(url)
        try:
            with client.stream("GET", url, follow_redirects=False) as response:
                if response.is_redirect:
                    url = urljoin(url, response.headers["location"])
                    continue
                if not response.is_success:
                    raise TutorialError(f"The page answered {response.status_code}.")
                body = bytearray()
                for chunk in response.iter_bytes():
                    body += chunk
                    if len(body) > _MAX_BYTES:
                        raise TutorialError("This page is too large to check.")
        except httpx.HTTPError as error:
            raise TutorialError(f"The page did not answer: {error}") from error
        kind = response.headers.get("content-type", "")
        return httpx.Response(200, headers={"content-type": kind}, content=bytes(body))
    raise TutorialError("This page redirects too many times.")


def _refuse_local(url: str) -> None:
    """A page must not make the server read this machine or its network."""
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError as error:
        raise TutorialError("This is not a web address.") from error
    if parts.scheme not in ("http", "https") or "." not in host.strip("."):
        raise TutorialError("This is not a public web address.")
    try:
        ip_address(host)
    except ValueError:
        return
    raise TutorialError("This is not a public web address.")


def _to_date(value: str | None) -> date | None:
    try:
        return date.fromisoformat(value) if value else None
    except ValueError:
        return None
