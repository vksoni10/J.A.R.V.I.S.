import socket

import pytest

from app.exceptions import InvalidInputError
from app.internet.research import validate_public_url


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://localhost/",
        "file:///etc/passwd",
        "http://user:pass@example.com/",
    ],
)
def test_research_rejects_local_and_unsafe_urls(url: str) -> None:
    with pytest.raises(InvalidInputError):
        validate_public_url(url)


def test_research_rejects_host_resolving_to_private_address(monkeypatch) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda *_args, **_kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.8", 80))],
    )
    with pytest.raises(InvalidInputError, match="private network"):
        validate_public_url("https://internal.example/")
