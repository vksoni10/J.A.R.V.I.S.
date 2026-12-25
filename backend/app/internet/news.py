"""Bounded RSS/Atom news fetching using the research URL safety checks."""

from __future__ import annotations

import asyncio
import email.utils
import time
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from urllib.parse import urljoin

from app.exceptions import InvalidInputError, ServiceUnavailableError
from app.internet.research import (
    MAX_PAGE_BYTES,
    MAX_REDIRECTS,
    _pinned_client,
    _public_addresses,
    validate_public_url,
)

FEEDS = {
    "BBC World": "https://feeds.bbci.co.uk/news/world/rss.xml",
    "NPR News": "https://feeds.npr.org/1001/rss.xml",
}
_CACHE: tuple[float, list[dict[str, str]]] | None = None


def _date(value: str | None) -> str:
    if not value:
        return ""
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed.astimezone(UTC).isoformat()
    except (TypeError, ValueError, OverflowError):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC).isoformat()
        except (TypeError, ValueError, OverflowError):
            return ""


def parse_feed(name: str, payload: bytes) -> list[dict[str, str]]:
    if len(payload) > MAX_PAGE_BYTES:
        raise InvalidInputError("News feeds are limited to 1 MB.")
    try:
        root = ET.fromstring(payload)
    except ET.ParseError as exc:
        raise InvalidInputError("A news feed contains invalid XML.") from exc
    entries = root.findall("./channel/item") or root.findall("./{*}entry")
    result = []
    for entry in entries[:30]:
        title = (entry.findtext("title") or entry.findtext("{*}title") or "").strip()
        link = (entry.findtext("link") or "").strip()
        if not link:
            atom_link = entry.find("{*}link")
            link = (atom_link.get("href", "") if atom_link is not None else "").strip()
        summary = (entry.findtext("description") or entry.findtext("{*}summary") or "").strip()
        published = (
            entry.findtext("pubDate")
            or entry.findtext("{*}published")
            or entry.findtext("{*}updated")
        )
        if not title or not link:
            continue
        try:
            validate_public_url(link)
        except (InvalidInputError, ServiceUnavailableError):
            continue
        result.append(
            {
                "title": title[:300],
                "url": link,
                "summary": summary[:2000],
                "published_at": _date(published),
                "source": name,
            }
        )
    return result


async def _fetch(name: str, url: str) -> list[dict[str, str]]:
    current = validate_public_url(url)
    for _ in range(MAX_REDIRECTS + 1):
        address = _public_addresses(current)[0]
        async with (
            _pinned_client(address) as client,
            client.stream(
                "GET", current, headers={"User-Agent": "JARVIS local news/1.0"}
            ) as response,
        ):
            if response.is_redirect:
                target = response.headers.get("location")
                if not target:
                    raise ServiceUnavailableError("A news feed returned an invalid redirect.")
                current = validate_public_url(urljoin(current, target))
                continue
            response.raise_for_status()
            if int(response.headers.get("content-length", "0") or 0) > MAX_PAGE_BYTES:
                raise InvalidInputError("News feeds are limited to 1 MB.")
            chunks: list[bytes] = []
            total = 0
            async for chunk in response.aiter_bytes():
                total += len(chunk)
                if total > MAX_PAGE_BYTES:
                    raise InvalidInputError("News feeds are limited to 1 MB.")
                chunks.append(chunk)
            return parse_feed(name, b"".join(chunks))
    raise ServiceUnavailableError("A news feed redirected too many times.")


async def latest_news() -> list[dict[str, str]]:
    global _CACHE
    now = time.monotonic()
    if _CACHE and _CACHE[0] > now:
        return _CACHE[1]
    results = await asyncio.gather(
        *(_fetch(name, url) for name, url in FEEDS.items()), return_exceptions=True
    )
    items = [item for group in results if isinstance(group, list) for item in group]
    if not items:
        raise ServiceUnavailableError("News feeds could not be reached. Try again when online.")
    unique = {item["url"]: item for item in items}
    ordered = sorted(unique.values(), key=lambda item: item["published_at"], reverse=True)
    _CACHE = (now + 300, ordered[:40])
    return _CACHE[1]
