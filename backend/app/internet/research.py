"""Free web search and bounded, SSRF-checked page extraction."""

from __future__ import annotations

import asyncio
import ipaddress
import socket
import time
from collections.abc import Iterable
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlparse, urlunparse

import httpx
from httpcore._backends.auto import AutoBackend

from app.exceptions import InvalidInputError, ServiceUnavailableError

MAX_PAGE_BYTES = 1_000_000
MAX_REDIRECTS = 4
_CACHE: dict[str, tuple[float, str]] = {}
_CACHE_TTL = 300


class _PinnedNetworkBackend(AutoBackend):
    """Connect to the IP checked before the request while TLS keeps the URL hostname."""

    def __init__(self, address: str) -> None:
        self.address = address

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> Any:
        return await super().connect_tcp(self.address, port, timeout, local_address, socket_options)


def _public_addresses(url: str) -> tuple[str, ...]:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username:
        raise InvalidInputError("Only public HTTP or HTTPS page URLs can be researched.")
    try:
        addresses = tuple(
            dict.fromkeys(
                str(item[4][0])
                for item in socket.getaddrinfo(
                    parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80)
                )
            )
        )
        parsed_addresses = tuple(ipaddress.ip_address(item) for item in addresses)
    except OSError as exc:
        raise ServiceUnavailableError("The research host could not be resolved.") from exc
    except ValueError as exc:
        raise InvalidInputError("The research host resolved to an invalid address.") from exc
    if not parsed_addresses or any(not address.is_global for address in parsed_addresses):
        raise InvalidInputError("Research cannot access local or private network addresses.")
    return addresses


def _pinned_client(address: str) -> httpx.AsyncClient:
    """Keep DNS validation and TCP connection on the same public address; ignore proxy env vars."""
    transport = httpx.AsyncHTTPTransport(trust_env=False)
    # httpx exposes no public network-backend argument; this is the httpcore pool hook it wraps.
    transport._pool._network_backend = _PinnedNetworkBackend(address)
    return httpx.AsyncClient(
        transport=transport,
        timeout=httpx.Timeout(10, connect=4),
        follow_redirects=False,
        trust_env=False,
    )


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.blocked = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "nav", "footer", "header"}:
            self.blocked += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "nav", "footer", "header"} and self.blocked:
            self.blocked -= 1

    def handle_data(self, data: str) -> None:
        if not self.blocked and data.strip():
            self.parts.append(data.strip())


def validate_public_url(url: str) -> str:
    _public_addresses(url)
    return url


async def search_web(query: str, limit: int = 5) -> list[dict[str, str]]:
    try:
        from ddgs import DDGS

        return await asyncio.to_thread(
            lambda: [
                {
                    "title": str(item.get("title", "")),
                    "url": validate_public_url(str(item.get("href", ""))),
                    "snippet": str(item.get("body", "")),
                }
                for item in DDGS().text(query, max_results=limit)
                if item.get("href")
            ]
        )
    except ImportError as exc:
        raise ServiceUnavailableError(
            "Install the free ddgs package to enable web research."
        ) from exc
    except Exception as exc:
        raise ServiceUnavailableError(
            "Web search is unavailable. Check the internet connection and try again."
        ) from exc


async def fetch_page(url: str) -> str:
    current = url
    if current in _CACHE and _CACHE[current][0] > time.monotonic():
        return _CACHE[current][1]
    if not await robots_allowed(current):
        raise InvalidInputError("The site disallows automated research in robots.txt.")
    for _ in range(MAX_REDIRECTS + 1):
        address = _public_addresses(current)[0]
        async with (
            _pinned_client(address) as client,
            client.stream(
                "GET", current, headers={"User-Agent": "JARVIS local research/1.0"}
            ) as response,
        ):
            if response.is_redirect:
                target = response.headers.get("location")
                if not target:
                    raise ServiceUnavailableError("The page returned an invalid redirect.")
                current = validate_public_url(urljoin(current, target))
                continue
            response.raise_for_status()
            if int(response.headers.get("content-length", "0") or 0) > MAX_PAGE_BYTES:
                raise InvalidInputError("Research pages are limited to 1 MB.")
            chunks: list[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > MAX_PAGE_BYTES:
                    raise InvalidInputError("Research pages are limited to 1 MB.")
                chunks.append(chunk)
            body = b"".join(chunks)
            encoding = response.encoding or "utf-8"
            content_type = response.headers.get("content-type", "")
            if "text/html" not in content_type and "text/plain" not in content_type:
                raise InvalidInputError("Research only extracts HTML and plain-text pages.")
        parser = _Text()
        parser.feed(body.decode(encoding, errors="replace"))
        text = " ".join(parser.parts)[:20_000]
        _CACHE[current] = (time.monotonic() + _CACHE_TTL, text)
        return text
    raise ServiceUnavailableError("The page redirected too many times.")


async def robots_allowed(url: str) -> bool:
    parsed = urlparse(url)
    robots_url = urlunparse((parsed.scheme, parsed.netloc, "/robots.txt", "", "", ""))
    try:
        robots_text = await _fetch_small_text(robots_url)
    except (httpx.HTTPError, OSError, InvalidInputError, ServiceUnavailableError):
        return True  # unavailable robots.txt does not block ordinary research
    from urllib.robotparser import RobotFileParser

    parser = RobotFileParser()
    parser.parse(robots_text.splitlines())
    return parser.can_fetch("JARVIS", url)


async def _fetch_small_text(url: str) -> str:
    address = _public_addresses(url)[0]
    async with _pinned_client(address) as client:
        response = await client.get(url, headers={"User-Agent": "JARVIS local research/1.0"})
        response.raise_for_status()
        if len(response.content) > 64_000:
            raise InvalidInputError("robots.txt is too large.")
        return response.text
