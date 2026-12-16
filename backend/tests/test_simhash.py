"""Tests for SimHash fingerprints and the near-duplicate index."""

import random

import pytest

from app.algorithms.simhash import (
    FINGERPRINT_BITS,
    SimHashIndex,
    hamming_distance,
    is_near_duplicate,
    shingles,
    simhash,
)

BASE = (
    "JARVIS is a personal assistant that runs on your own computer. It can chat with you, "
    "search your documents, remember what you tell it, and carry out tasks on your behalf. "
    "Everything stays private because the language model, the search index and the voice "
    "engine all run locally, and nothing is sent to a cloud service unless you explicitly "
    "ask it to look something up on the internet for you."
)
UNRELATED = (
    "The migration of monarch butterflies across North America is one of the longest insect "
    "journeys on earth, spanning thousands of kilometres and several generations of butterflies "
    "before the survivors return to the same mountain forests in Mexico."
)


def test_shingles_are_overlapping_word_groups() -> None:
    assert dict(shingles("a b c d", 3)) == {"a b c": 1, "b c d": 1}
    assert dict(shingles("Hello, HELLO world", 1)) == {"hello": 2, "world": 1}
    assert dict(shingles("hi there", 3)) == {"hi": 1, "there": 1}  # shorter than one group
    assert not shingles("") and not shingles("  ?! ")


def test_the_fingerprint_is_stable_across_runs_and_machines() -> None:
    # If this number ever changes, every saved fingerprint would stop matching.
    assert simhash("hello world foo bar") == 1768226362579168284
    assert 0 <= simhash(BASE) < 2**FINGERPRINT_BITS


def test_case_spacing_and_punctuation_do_not_matter() -> None:
    assert simhash(BASE) == simhash("  " + BASE.upper().replace(" ", "   ") + "!!")


def test_empty_text_has_the_zero_fingerprint() -> None:
    assert simhash("") == 0 and simhash("   !!! ") == 0


def test_small_edits_move_the_fingerprint_a_little_and_unrelated_text_a_lot() -> None:
    fingerprint = simhash(BASE)
    one_word_changed = hamming_distance(fingerprint, simhash(BASE.replace("personal", "private")))
    sentence_added = hamming_distance(
        fingerprint, simhash(BASE + " It also keeps a log of everything it does.")
    )
    unrelated = hamming_distance(fingerprint, simhash(UNRELATED))
    assert one_word_changed <= 10 and sentence_added <= 10
    assert unrelated >= 20


def test_near_duplicate_helper() -> None:
    assert is_near_duplicate(BASE, BASE.replace("personal", "private"))
    assert not is_near_duplicate(BASE, UNRELATED)
    assert not is_near_duplicate(BASE, BASE.replace("personal", "private"), max_distance=0)


def test_hamming_distance_counts_differing_bits() -> None:
    assert hamming_distance(0, 0) == 0
    assert hamming_distance(0b1010, 0b0110) == 2
    assert hamming_distance(0, 2**64 - 1) == 64


def test_the_index_finds_near_duplicates_closest_first() -> None:
    index: SimHashIndex[str] = SimHashIndex()
    index.add("original", simhash(BASE))
    index.add("edited", simhash(BASE.replace("personal", "private")))
    index.add("butterflies", simhash(UNRELATED))
    hits = index.query(simhash(BASE))
    assert [key for key, _ in hits] == ["original", "edited"]
    assert hits[0][1] == 0 and 0 < hits[1][1] <= 6
    assert index.query(simhash(UNRELATED)) == [("butterflies", 0)]


def test_adding_the_same_key_again_replaces_its_fingerprint() -> None:
    index: SimHashIndex[str] = SimHashIndex()
    far_away = 0xFFFF_FFFF_FFFF_0000  # nowhere near 0b1111
    index.add("doc", 0b1111)
    index.add("doc", far_away)
    assert len(index) == 1 and "doc" in index
    assert index.query(0b1111) == []
    assert index.query(far_away) == [("doc", 0)]


def test_removing_from_the_index() -> None:
    index: SimHashIndex[str] = SimHashIndex()
    index.add("a", 12345)
    assert index.remove("a") is True and index.remove("a") is False
    assert len(index) == 0 and index.query(12345) == []


def test_a_query_cannot_ask_for_more_than_the_index_guarantees() -> None:
    index: SimHashIndex[str] = SimHashIndex(max_distance=3)
    assert index.query(0, max_distance=3) == []
    with pytest.raises(ValueError):
        index.query(0, max_distance=4)
    with pytest.raises(ValueError):
        SimHashIndex(max_distance=-1)
    with pytest.raises(ValueError):
        SimHashIndex(max_distance=64)


def test_ties_are_listed_in_the_order_they_were_added() -> None:
    index: SimHashIndex[str] = SimHashIndex()
    for key in ["first", "second", "third"]:
        index.add(key, 0xABCDEF)
    assert [key for key, _ in index.query(0xABCDEF)] == ["first", "second", "third"]


def test_the_index_never_misses_a_match_and_never_invents_one() -> None:
    """The pigeonhole guarantee, checked against brute force for several index settings."""
    rng = random.Random(31337)
    for max_distance in (0, 1, 2, 3, 5, 6, 7, 11):
        index: SimHashIndex[int] = SimHashIndex(max_distance)
        stored: dict[int, int] = {}
        for key in range(300):
            fingerprint = rng.getrandbits(FINGERPRINT_BITS)
            stored[key] = fingerprint
            index.add(key, fingerprint)
        for _ in range(150):
            base = stored[rng.randrange(300)]
            flips = rng.sample(range(FINGERPRINT_BITS), rng.randint(0, max_distance))
            query = base
            for bit in flips:
                query ^= 1 << bit
            expected = {
                k for k, fp in stored.items() if hamming_distance(query, fp) <= max_distance
            }
            found = index.query(query)
            assert {key for key, _ in found} == expected
            assert all(hamming_distance(query, stored[key]) == distance for key, distance in found)
            assert [d for _, d in found] == sorted(d for _, d in found)
