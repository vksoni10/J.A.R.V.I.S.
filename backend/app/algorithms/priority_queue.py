"""An indexed binary min-heap: a priority queue whose items can be re-prioritised or removed.

Where JARVIS uses it: ordering tasks and agent work (lower number = more urgent), and expiring
cache entries by deadline.

A plain heap (Python's `heapq`) cannot change an item's priority or remove an arbitrary item
without scanning everything. This one keeps a second structure, a dictionary from item to its
position in the heap array, so both take O(log n).

Complexity (n = number of items):
    push, pop, update, remove ...... O(log n)
    peek, contains, priority_of .... O(1)
    items_in_order ................. O(n log n)
    space .......................... O(n)

Ties are broken first-come-first-served: of two items with the same priority, the one pushed
earlier comes out earlier. Updating an item's priority keeps its original place in that order.
"""

from __future__ import annotations

from collections.abc import Hashable


class _Entry[T]:
    __slots__ = ("item", "priority", "seq")

    def __init__(self, item: T, priority: float, seq: int) -> None:
        self.item = item
        self.priority = priority
        self.seq = seq

    def key(self) -> tuple[float, int]:
        return (self.priority, self.seq)


class PriorityQueue[T: Hashable]:
    def __init__(self) -> None:
        self._heap: list[_Entry[T]] = []
        self._pos: dict[T, int] = {}  # item -> index in self._heap
        self._counter = 0  # insertion order, for first-come-first-served ties

    # --- inspection -----------------------------------------------------------------------

    def __len__(self) -> int:
        return len(self._heap)

    def __bool__(self) -> bool:
        return bool(self._heap)

    def __contains__(self, item: object) -> bool:
        return item in self._pos

    def peek(self) -> T:
        """The most urgent item, without removing it."""
        if not self._heap:
            raise IndexError("peek from an empty PriorityQueue")
        return self._heap[0].item

    def peek_priority(self) -> float:
        if not self._heap:
            raise IndexError("peek from an empty PriorityQueue")
        return self._heap[0].priority

    def priority_of(self, item: T) -> float:
        return self._heap[self._pos[item]].priority

    def items_in_order(self) -> list[T]:
        """All items, most urgent first. Does not change the queue."""
        return [entry.item for entry in sorted(self._heap, key=_Entry.key)]

    # --- changing -------------------------------------------------------------------------

    def push(self, item: T, priority: float) -> None:
        if item in self._pos:
            raise ValueError(f"{item!r} is already queued; use update() or upsert()")
        entry = _Entry(item, priority, self._counter)
        self._counter += 1
        self._heap.append(entry)
        index = len(self._heap) - 1
        self._pos[item] = index
        self._sift_up(index)

    def upsert(self, item: T, priority: float) -> None:
        """Add the item, or change its priority if it is already queued."""
        if item in self._pos:
            self.update(item, priority)
        else:
            self.push(item, priority)

    def update(self, item: T, priority: float) -> None:
        index = self._pos[item]  # KeyError if the item is not queued
        self._heap[index].priority = priority
        self._sift_up(index)
        self._sift_down(self._pos[item])

    def pop(self) -> T:
        """Remove and return the most urgent item."""
        return self.pop_with_priority()[0]

    def pop_with_priority(self) -> tuple[T, float]:
        if not self._heap:
            raise IndexError("pop from an empty PriorityQueue")
        entry = self._heap[0]
        self._remove_at(0)
        return entry.item, entry.priority

    def remove(self, item: T) -> None:
        self._remove_at(self._pos[item])  # KeyError if the item is not queued

    def discard(self, item: T) -> bool:
        """Remove the item if present. Returns whether it was."""
        if item not in self._pos:
            return False
        self._remove_at(self._pos[item])
        return True

    def clear(self) -> None:
        self._heap.clear()
        self._pos.clear()

    # --- heap mechanics -------------------------------------------------------------------

    def _less(self, i: int, j: int) -> bool:
        return self._heap[i].key() < self._heap[j].key()

    def _swap(self, i: int, j: int) -> None:
        heap = self._heap
        heap[i], heap[j] = heap[j], heap[i]
        self._pos[heap[i].item] = i
        self._pos[heap[j].item] = j

    def _sift_up(self, index: int) -> None:
        while index > 0:
            parent = (index - 1) // 2
            if not self._less(index, parent):
                break
            self._swap(index, parent)
            index = parent

    def _sift_down(self, index: int) -> None:
        size = len(self._heap)
        while True:
            smallest = index
            for child in (2 * index + 1, 2 * index + 2):
                if child < size and self._less(child, smallest):
                    smallest = child
            if smallest == index:
                return
            self._swap(index, smallest)
            index = smallest

    def _remove_at(self, index: int) -> None:
        removed = self._heap[index]
        last = self._heap.pop()
        del self._pos[removed.item]
        if index < len(self._heap):  # we did not just remove the final slot
            self._heap[index] = last
            self._pos[last.item] = index
            self._sift_up(index)
            self._sift_down(self._pos[last.item])

    def validate(self) -> None:
        """Check the internal invariants (used by the tests). Raises AssertionError if broken."""
        assert len(self._heap) == len(self._pos), "index and heap differ in size"
        for index, entry in enumerate(self._heap):
            assert self._pos[entry.item] == index, f"index wrong for {entry.item!r}"
            if index > 0:
                parent = (index - 1) // 2
                assert not self._less(index, parent), "a child is more urgent than its parent"
