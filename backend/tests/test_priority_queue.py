"""Tests for the indexed priority queue."""

import random

import pytest

from app.algorithms.priority_queue import PriorityQueue


def drain(queue: PriorityQueue[str]) -> list[str]:
    out = []
    while queue:
        out.append(queue.pop())
    return out


def test_lowest_priority_number_comes_out_first() -> None:
    queue: PriorityQueue[str] = PriorityQueue()
    for item, priority in [("low", 9), ("urgent", 1), ("middle", 5)]:
        queue.push(item, priority)
    assert queue.peek() == "urgent" and queue.peek_priority() == 1
    assert drain(queue) == ["urgent", "middle", "low"]


def test_equal_priorities_are_first_come_first_served() -> None:
    queue: PriorityQueue[str] = PriorityQueue()
    for item in "abcdef":
        queue.push(item, 1)
    assert drain(queue) == list("abcdef")


def test_pop_with_priority_and_empty_queue_errors() -> None:
    queue: PriorityQueue[str] = PriorityQueue()
    for call in (queue.pop, queue.peek, queue.peek_priority, queue.pop_with_priority):
        with pytest.raises(IndexError):
            call()
    queue.push("x", 2.5)
    assert queue.pop_with_priority() == ("x", 2.5)


def test_pushing_an_item_twice_is_an_error_but_upsert_is_fine() -> None:
    queue: PriorityQueue[str] = PriorityQueue()
    queue.push("a", 1)
    with pytest.raises(ValueError):
        queue.push("a", 2)
    queue.upsert("a", 5)
    queue.upsert("b", 3)
    assert queue.priority_of("a") == 5 and drain(queue) == ["b", "a"]


def test_changing_a_priority_reorders_in_both_directions() -> None:
    queue: PriorityQueue[str] = PriorityQueue()
    for item, priority in [("a", 1), ("b", 2), ("c", 3), ("d", 4)]:
        queue.push(item, priority)
    queue.update("d", 0)  # becomes the most urgent
    queue.update("a", 10)  # becomes the least urgent
    queue.validate()
    assert drain(queue) == ["d", "b", "c", "a"]


def test_updating_keeps_the_original_place_among_equals() -> None:
    queue: PriorityQueue[str] = PriorityQueue()
    for item in "abc":
        queue.push(item, 5)
    queue.update("a", 9)
    queue.update("a", 5)  # back to the same priority: it was first, so it is still first
    assert drain(queue) == ["a", "b", "c"]


def test_removing_any_item() -> None:
    queue: PriorityQueue[str] = PriorityQueue()
    for index, item in enumerate("abcdefg"):
        queue.push(item, index)
    queue.remove("d")
    queue.remove("a")  # the root
    queue.remove("g")  # the last slot
    queue.validate()
    assert queue.discard("zzz") is False and queue.discard("b") is True
    assert drain(queue) == ["c", "e", "f"]
    with pytest.raises(KeyError):
        queue.remove("a")
    with pytest.raises(KeyError):
        queue.update("a", 1)


def test_contains_len_bool_and_clear() -> None:
    queue: PriorityQueue[str] = PriorityQueue()
    assert not queue and len(queue) == 0 and "a" not in queue
    queue.push("a", 1)
    assert queue and len(queue) == 1 and "a" in queue
    queue.clear()
    assert not queue and "a" not in queue
    queue.push("a", 1)  # usable again after clear
    assert queue.pop() == "a"


def test_items_in_order_does_not_change_the_queue() -> None:
    queue: PriorityQueue[str] = PriorityQueue()
    for item, priority in [("c", 3), ("a", 1), ("b", 2)]:
        queue.push(item, priority)
    assert queue.items_in_order() == ["a", "b", "c"]
    assert len(queue) == 3 and queue.peek() == "a"


def test_an_item_can_be_pushed_again_after_it_is_removed() -> None:
    queue: PriorityQueue[str] = PriorityQueue()
    queue.push("a", 1)
    queue.pop()
    queue.push("a", 2)
    assert queue.priority_of("a") == 2


def test_behaves_like_a_sorted_list_under_random_operations() -> None:
    rng = random.Random(1234)
    queue: PriorityQueue[int] = PriorityQueue()
    model: dict[int, tuple[float, int]] = {}  # item -> (priority, push order)
    counter = 0
    for _ in range(4000):
        action = rng.choice(["push", "push", "update", "remove", "pop"])
        if action == "push":
            item = rng.randrange(200)
            if item not in model:
                priority = rng.randrange(20)
                queue.push(item, priority)
                model[item] = (priority, counter)
                counter += 1
        elif action == "update" and model:
            item = rng.choice(sorted(model))
            priority = rng.randrange(20)
            queue.update(item, priority)
            model[item] = (priority, model[item][1])
        elif action == "remove" and model:
            item = rng.choice(sorted(model))
            queue.remove(item)
            del model[item]
        elif action == "pop" and model:
            expected = min(model, key=lambda i: model[i])
            assert queue.pop() == expected
            del model[expected]
        assert len(queue) == len(model)
    queue.validate()
    assert queue.items_in_order() == sorted(model, key=lambda i: model[i])


def test_ten_thousand_items_come_out_sorted() -> None:
    rng = random.Random(7)
    queue: PriorityQueue[int] = PriorityQueue()
    values = [rng.random() for _ in range(10_000)]
    for index, value in enumerate(values):
        queue.push(index, value)
    out = []
    while queue:
        out.append(queue.pop_with_priority()[1])
    assert out == sorted(values)
