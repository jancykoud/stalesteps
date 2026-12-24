import httpx

from stalesteps.sources import SourceError

_MAX_BYTES = 30 * 1024 * 1024


def download(client: httpx.Client, url: str) -> bytes | None:
    """Fetch a file with a size limit. Returns None when it does not exist."""
    try:
        with client.stream("GET", url) as response:
            if response.status_code == 404:
                return None
            if not response.is_success:
                raise SourceError(f"{url} answered {response.status_code}.")
            body = bytearray()
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > _MAX_BYTES:
                    raise SourceError(f"{url} is too large to check.")
            return bytes(body)
    except httpx.HTTPError as error:
        raise SourceError(f"{url} did not answer: {error}") from error
