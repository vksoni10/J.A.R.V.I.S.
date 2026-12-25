from __future__ import annotations

import pytest

from app.exceptions import InvalidInputError
from app.internet import news


def test_parse_rss_items_and_normalizes_publication_dates(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(news, "validate_public_url", lambda url: url)
    payload = b"""<rss><channel><item><title>Local models</title>
      <link>https://news.example/models</link><description>New release</description>
      <pubDate>Thu, 25 Dec 2026 10:00:00 GMT</pubDate></item></channel></rss>"""
    assert news.parse_feed("Example", payload) == [
        {
            "title": "Local models",
            "url": "https://news.example/models",
            "summary": "New release",
            "published_at": "2026-12-25T10:00:00+00:00",
            "source": "Example",
        }
    ]


def test_parse_atom_and_skips_invalid_links(monkeypatch: pytest.MonkeyPatch) -> None:
    def public(url: str) -> str:
        if url.startswith("https://"):
            return url
        raise InvalidInputError("private")

    monkeypatch.setattr(news, "validate_public_url", public)
    payload = b"""<feed xmlns='http://www.w3.org/2005/Atom'><entry><title>AI</title>
      <link href='https://news.example/ai'/><updated>2026-12-25T10:00:00Z</updated>
      <summary>Recent update</summary></entry><entry><title>Bad</title>
      <link href='http://127.0.0.1/private'/></entry></feed>"""
    items = news.parse_feed("Example", payload)
    assert len(items) == 1 and items[0]["title"] == "AI"
    assert items[0]["published_at"] == "2026-12-25T10:00:00+00:00"


def test_parse_feed_rejects_malformed_and_oversized_xml() -> None:
    with pytest.raises(InvalidInputError, match="invalid XML"):
        news.parse_feed("Example", b"<rss>")
    with pytest.raises(InvalidInputError, match="1 MB"):
        news.parse_feed("Example", b" " * (news.MAX_PAGE_BYTES + 1))
