"""Prefix trees (tries): fast lookup of words and phrases by their beginnings.

Where JARVIS uses it: matching spoken or typed commands ("open calculator", "add task ...") in
constant time per word, before any slow language-model call, and autocompleting command names.

A trie stores one step per symbol: looking up a key of length m costs O(m) no matter how many
keys are stored, and keys that share a beginning share storage.

Three classes:
    Trie        - the general structure, over any sequence of hashable symbols
    TextTrie    - keys are strings, matched letter by letter (autocomplete, case-insensitive)
    PhraseTrie  - keys are phrases, matched word by word (command matching)

Complexity (m = key length, n = number of keys):
    insert, get, contains, delete, longest_prefix_of ... O(m)
    with_prefix ......................................... O(m + size of the result)
    space ............................................... O(total length of all keys)
"""

from __future__ import annotations

import re
from collections.abc import Hashable, Sequence
from dataclasses import dataclass


class _Node[V]:
    __slots__ = ("children", "has_value", "value")

    def __init__(self) -> None:
        self.children: dict[Hashable, _Node[V]] = {}
        self.has_value = False
        self.value: V | None = None


class Trie[V]:
    def __init__(self) -> None:
        self._root: _Node[V] = _Node()
        self._size = 0

    def __len__(self) -> int:
        return self._size

    def _find(self, key: Sequence[Hashable]) -> _Node[V] | None:
        node = self._root
        for symbol in key:
            child = node.children.get(symbol)
            if child is None:
                return None
            node = child
        return node

    def insert(self, key: Sequence[Hashable], value: V) -> None:
        """Store `value` under `key`, replacing any earlier value."""
        if len(key) == 0:
            raise ValueError("the key cannot be empty")
        node = self._root
        for symbol in key:
            node = node.children.setdefault(symbol, _Node())
        if not node.has_value:
            self._size += 1
        node.has_value = True
        node.value = value

    def get(self, key: Sequence[Hashable], default: V | None = None) -> V | None:
        node = self._find(key)
        return node.value if node is not None and node.has_value else default

    def contains(self, key: Sequence[Hashable]) -> bool:
        node = self._find(key)
        return node is not None and node.has_value

    def delete(self, key: Sequence[Hashable]) -> bool:
        """Remove a key. Branches left empty are removed too, so memory is given back."""
        path: list[tuple[_Node[V], Hashable]] = []
        node = self._root
        for symbol in key:
            child = node.children.get(symbol)
            if child is None:
                return False
            path.append((node, symbol))
            node = child
        if not node.has_value or len(key) == 0:
            return False
        node.has_value = False
        node.value = None
        self._size -= 1
        for parent, symbol in reversed(path):
            child = parent.children[symbol]
            if child.children or child.has_value:
                break
            del parent.children[symbol]
        return True

    def longest_prefix_of(
        self, sequence: Sequence[Hashable]
    ) -> tuple[tuple[Hashable, ...], V] | None:
        """The longest stored key that the sequence *starts with*, and its value.

        With keys "open" and "open calculator", the text "open calculator now" matches the
        second one. Returns None if no stored key is a beginning of the sequence.
        """
        node = self._root
        best: tuple[int, V] | None = None
        for index, symbol in enumerate(sequence):
            child = node.children.get(symbol)
            if child is None:
                break
            node = child
            if node.has_value:
                best = (index + 1, node.value)  # type: ignore[assignment]
        if best is None:
            return None
        length, value = best
        return tuple(sequence[:length]), value

    def with_prefix(
        self, prefix: Sequence[Hashable] = (), limit: int | None = None
    ) -> list[tuple[tuple[Hashable, ...], V]]:
        """Every (key, value) whose key starts with `prefix`, in a stable sorted order."""
        start = self._find(prefix)
        if start is None:
            return []
        results: list[tuple[tuple[Hashable, ...], V]] = []
        stack: list[tuple[_Node[V], tuple[Hashable, ...]]] = [(start, tuple(prefix))]
        while stack:
            node, path = stack.pop()
            if node.has_value:
                results.append((path, node.value))  # type: ignore[arg-type]
                if limit is not None and len(results) >= limit:
                    break
            # Pushed in reverse so the smallest symbol is popped (visited) first.
            for symbol, child in sorted(
                node.children.items(), key=lambda kv: str(kv[0]), reverse=True
            ):
                stack.append((child, (*path, symbol)))
        return results


def _normalise_text(text: str) -> str:
    return " ".join(text.lower().split())


class TextTrie[V]:
    """Strings matched letter by letter, ignoring case and extra spaces."""

    def __init__(self) -> None:
        self._trie: Trie[V] = Trie()

    def __len__(self) -> int:
        return len(self._trie)

    def __contains__(self, text: object) -> bool:
        return (
            isinstance(text, str)
            and bool(_normalise_text(text))
            and self._trie.contains(_normalise_text(text))
        )

    def insert(self, text: str, value: V) -> None:
        self._trie.insert(_normalise_text(text), value)

    def get(self, text: str, default: V | None = None) -> V | None:
        return self._trie.get(_normalise_text(text), default)

    def delete(self, text: str) -> bool:
        return self._trie.delete(_normalise_text(text))

    def complete(self, prefix: str, limit: int | None = 10) -> list[tuple[str, V]]:
        """Stored strings that start with `prefix` (autocomplete)."""
        return [
            ("".join(str(symbol) for symbol in key), value)
            for key, value in self._trie.with_prefix(_normalise_text(prefix), limit)
        ]


_WORD = re.compile(r"\w+", re.UNICODE)


def tokenize(text: str) -> tuple[str, ...]:
    """Lower-case words, with punctuation and extra spaces removed."""
    return tuple(_WORD.findall(text.lower()))


@dataclass(frozen=True)
class PhraseMatch[V]:
    phrase: str  # the stored phrase that matched
    value: V
    rest: str  # what came after it, e.g. "buy milk" for "add task buy milk"


class PhraseTrie[V]:
    """Phrases matched word by word, so "open calc" never matches "open calculator"."""

    def __init__(self) -> None:
        self._trie: Trie[V] = Trie()

    def __len__(self) -> int:
        return len(self._trie)

    def __contains__(self, phrase: object) -> bool:
        words = tokenize(phrase) if isinstance(phrase, str) else ()
        return bool(words) and self._trie.contains(words)

    def insert(self, phrase: str, value: V) -> None:
        words = tokenize(phrase)
        if not words:
            raise ValueError("the phrase must contain at least one word")
        self._trie.insert(words, value)

    def get(self, phrase: str, default: V | None = None) -> V | None:
        return self._trie.get(tokenize(phrase), default)

    def delete(self, phrase: str) -> bool:
        return self._trie.delete(tokenize(phrase))

    def match_start(self, text: str) -> PhraseMatch[V] | None:
        """If `text` begins with a stored phrase, return the longest such phrase and the rest."""
        words = tokenize(text)
        hit = self._trie.longest_prefix_of(words)
        if hit is None:
            return None
        key, value = hit
        return PhraseMatch(" ".join(str(w) for w in key), value, " ".join(words[len(key) :]))
