"""Tests for the tries."""

import random

import pytest

from app.algorithms.trie import PhraseTrie, TextTrie, Trie, tokenize


def test_insert_get_overwrite_and_size() -> None:
    trie: Trie[int] = Trie()
    trie.insert("open", 1)
    trie.insert("operate", 2)
    trie.insert("open", 10)  # overwriting does not add a key
    assert len(trie) == 2 and trie.get("open") == 10 and trie.get("operate") == 2
    assert trie.get("ope") is None and trie.get("opens", default=-1) == -1
    assert trie.contains("open") and not trie.contains("ope")


def test_empty_keys_are_refused() -> None:
    trie: Trie[int] = Trie()
    with pytest.raises(ValueError):
        trie.insert("", 1)
    assert trie.delete("") is False


def test_deleting_keeps_other_keys_and_frees_empty_branches() -> None:
    trie: Trie[int] = Trie()
    for index, word in enumerate(["car", "card", "care", "dog"]):
        trie.insert(word, index)
    assert trie.delete("card") is True and trie.delete("card") is False
    assert trie.contains("car") and trie.contains("care") and len(trie) == 3
    assert trie.delete("dog") is True
    assert "d" not in trie._root.children  # the whole "dog" branch is gone
    assert trie.delete("ca") is False  # a prefix that is not itself a key
    assert trie.delete("cat") is False
    trie.delete("care")
    trie.delete("car")
    assert len(trie) == 0 and not trie._root.children


def test_a_key_that_is_a_prefix_of_another_survives_deleting_the_longer_one() -> None:
    trie: Trie[int] = Trie()
    trie.insert("open", 1)
    trie.insert("open calculator", 2)
    trie.delete("open calculator")
    assert trie.get("open") == 1


def test_longest_prefix_match() -> None:
    trie: Trie[str] = Trie()
    trie.insert("open", "A")
    trie.insert("open calculator", "B")
    assert trie.longest_prefix_of("open calculator now") == (tuple("open calculator"), "B")
    assert trie.longest_prefix_of("open notepad") == (tuple("open"), "A")
    assert trie.longest_prefix_of("close it") is None
    assert trie.longest_prefix_of("") is None
    assert trie.longest_prefix_of("ope") is None


def test_listing_by_prefix_is_sorted_and_can_be_limited() -> None:
    trie: Trie[int] = Trie()
    for index, word in enumerate(["bat", "bar", "cat", "bark", "ba"]):
        trie.insert(word, index)
    keys = ["".join(k) for k, _ in trie.with_prefix("ba")]
    assert keys == ["ba", "bar", "bark", "bat"]
    assert ["".join(k) for k, _ in trie.with_prefix("ba", limit=2)] == ["ba", "bar"]
    assert trie.with_prefix("zzz") == []
    assert len(trie.with_prefix()) == 5  # no prefix: everything


def test_matches_a_dictionary_under_random_use() -> None:
    rng = random.Random(8)
    trie: Trie[int] = Trie()
    model: dict[str, int] = {}
    for step in range(3000):
        word = "".join(rng.choices("abc", k=rng.randrange(1, 6)))
        if rng.random() < 0.65:
            trie.insert(word, step)
            model[word] = step
        else:
            assert trie.delete(word) == (word in model)
            model.pop(word, None)
        assert len(trie) == len(model)
    for word in list(model):
        assert trie.get(word) == model[word]
    prefix = "ab"
    assert ["".join(k) for k, _ in trie.with_prefix(prefix)] == sorted(
        w for w in model if w.startswith(prefix)
    )
    for _ in range(200):
        text = "".join(rng.choices("abc", k=8))
        expected = max((w for w in model if text.startswith(w)), key=len, default=None)
        hit = trie.longest_prefix_of(text)
        assert (None if hit is None else "".join(hit[0])) == expected


def test_text_trie_ignores_case_and_extra_spaces() -> None:
    trie: TextTrie[str] = TextTrie()
    trie.insert("Open  Calculator", "calc")
    trie.insert("open notepad", "pad")
    assert "OPEN CALCULATOR" in trie and trie.get("open calculator") == "calc"
    assert trie.complete("op") == [("open calculator", "calc"), ("open notepad", "pad")]
    assert trie.complete("open c") == [("open calculator", "calc")]
    assert trie.complete("open", limit=1) == [("open calculator", "calc")]
    assert trie.complete("x") == [] and len(trie) == 2
    assert trie.delete("OPEN notepad") and "open notepad" not in trie
    assert "" not in trie and 5 not in trie


def test_tokenize_lowercases_and_drops_punctuation() -> None:
    assert tokenize("  Open the  Calculator, please! ") == ("open", "the", "calculator", "please")
    assert tokenize("") == () and tokenize("?!") == ()


def test_phrase_matching_finds_the_command_and_what_follows() -> None:
    commands: PhraseTrie[str] = PhraseTrie()
    commands.insert("add task", "tasks.add")
    commands.insert("open", "computer.open")
    commands.insert("open the calculator", "computer.calculator")
    match = commands.match_start("Add task: buy milk and eggs")
    assert match is not None
    assert (match.phrase, match.value, match.rest) == ("add task", "tasks.add", "buy milk and eggs")
    longest = commands.match_start("open the calculator please")
    assert (
        longest is not None and longest.value == "computer.calculator" and longest.rest == "please"
    )
    shorter = commands.match_start("open notepad")
    assert shorter is not None and shorter.value == "computer.open" and shorter.rest == "notepad"
    exact = commands.match_start("add task")
    assert exact is not None and exact.rest == ""


def test_phrases_match_whole_words_only() -> None:
    commands: PhraseTrie[str] = PhraseTrie()
    commands.insert("open calc", "x")
    assert commands.match_start("open calculator") is None  # "calc" is not the word "calculator"
    assert commands.match_start("please open calc") is None  # must be at the start
    assert commands.match_start("") is None


def test_phrase_trie_basics() -> None:
    commands: PhraseTrie[int] = PhraseTrie()
    commands.insert("Set a Timer!", 1)
    assert "set a timer" in commands and commands.get("SET  A  TIMER") == 1 and len(commands) == 1
    assert "set a" not in commands and 7 not in commands and "" not in commands
    with pytest.raises(ValueError):
        commands.insert("  ?! ", 2)
    assert commands.delete("set a timer") is True and len(commands) == 0
