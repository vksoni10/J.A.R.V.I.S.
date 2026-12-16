"""A dependency graph (a directed acyclic graph) for planning multi-step work.

Where JARVIS uses it: the planner turns a request into steps; this decides what may run now,
what can run in parallel, in what order everything runs, and rejects plans that loop.

Terminology: `add_dependency(step, depends_on)` means *depends_on must finish before step*.

The graph can never contain a cycle: an edge that would create one is rejected when added, with
the loop spelled out. That means ordering never fails later. All traversals are iterative, so a
plan with tens of thousands of steps cannot hit Python's recursion limit.

Complexity (V = steps, E = dependencies):
    add_dependency ............ O(1) for a new step; otherwise up to O(V + E) (cycle check)
    topological_order, levels . O(V + E); with priorities O(V log V + E)
    bfs, dfs, ancestors ....... O(V + E)
    ready ..................... O(V + E)
    space ..................... O(V + E)
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Collection, Hashable, Iterable, Mapping
from typing import Literal

from app.algorithms.priority_queue import PriorityQueue

Direction = Literal["dependents", "dependencies"]


class CycleError(ValueError):
    """The requested dependency would create a loop. `cycle` lists the steps in the loop, from a
    step back to itself, where each step depends on the next: a -> c -> b -> a."""

    def __init__(self, cycle: list) -> None:
        super().__init__("dependency cycle: " + " -> ".join(str(step) for step in cycle))
        self.cycle = cycle


def find_cycle[T: Hashable](dependencies: Mapping[T, Iterable[T]]) -> list[T] | None:
    """Look for a loop in a plain {step: [steps it depends on]} mapping.

    Returns the loop as a list that starts and ends with the same step, or None. Use it to check
    a plan (for example one written by a language model) before building a graph from it.
    O(V + E).
    """
    WHITE, GREY, BLACK = 0, 1, 2  # unvisited, on the current path, finished
    nodes: dict[T, None] = {}
    for step, deps in dependencies.items():
        nodes[step] = None
        for dep in deps:
            nodes[dep] = None
    colour: dict[T, int] = dict.fromkeys(nodes, WHITE)

    for root in nodes:
        if colour[root] != WHITE:
            continue
        path = [root]
        iterators = [iter(dependencies.get(root, ()))]
        colour[root] = GREY
        while iterators:
            advanced = False
            for dep in iterators[-1]:
                if colour[dep] == GREY:
                    return [*path[path.index(dep) :], dep]
                if colour[dep] == WHITE:
                    colour[dep] = GREY
                    path.append(dep)
                    iterators.append(iter(dependencies.get(dep, ())))
                    advanced = True
                    break
            if not advanced:
                colour[path.pop()] = BLACK
                iterators.pop()
    return None


class DependencyGraph[T: Hashable]:
    def __init__(self) -> None:
        # Both maps use dicts as ordered sets, so everything is deterministic.
        self._dependencies: dict[T, dict[T, None]] = {}  # step -> steps it waits for
        self._dependents: dict[T, dict[T, None]] = {}  # step -> steps waiting for it

    @classmethod
    def from_dependencies(cls, dependencies: Mapping[T, Iterable[T]]) -> DependencyGraph[T]:
        graph: DependencyGraph[T] = cls()
        for step, deps in dependencies.items():
            graph.add_node(step)
            for dep in deps:
                graph.add_dependency(step, dep)
        return graph

    # --- building -------------------------------------------------------------------------

    def add_node(self, node: T) -> None:
        if node not in self._dependencies:
            self._dependencies[node] = {}
            self._dependents[node] = {}

    def add_dependency(self, node: T, depends_on: T) -> None:
        """`depends_on` must finish before `node`. Raises CycleError if that would loop."""
        if node == depends_on:
            raise CycleError([node, node])
        self.add_node(node)
        self.add_node(depends_on)
        # A loop appears exactly when `depends_on` already (indirectly) depends on `node`, that is,
        # when it can be reached from `node` by following dependents. A brand-new step has no
        # dependents, so the common case (building a plan step by step) needs no search at all.
        chain = (
            self.shortest_path(node, depends_on, "dependents") if self._dependents[node] else None
        )
        if chain is not None:
            raise CycleError([node, *reversed(chain)])
        self._dependencies[node][depends_on] = None
        self._dependents[depends_on][node] = None

    def remove_node(self, node: T) -> None:
        for dep in self._dependencies.pop(node):
            del self._dependents[dep][node]
        for dependent in self._dependents.pop(node):
            del self._dependencies[dependent][node]

    # --- inspection -----------------------------------------------------------------------

    def __len__(self) -> int:
        return len(self._dependencies)

    def __contains__(self, node: object) -> bool:
        return node in self._dependencies

    def nodes(self) -> list[T]:
        return list(self._dependencies)

    def edges(self) -> list[tuple[T, T]]:
        """(step, depends_on) pairs."""
        return [(node, dep) for node, deps in self._dependencies.items() for dep in deps]

    def dependencies_of(self, node: T) -> list[T]:
        return list(self._dependencies[node])

    def dependents_of(self, node: T) -> list[T]:
        return list(self._dependents[node])

    # --- traversal ------------------------------------------------------------------------

    def _neighbours(self, direction: Direction) -> dict[T, dict[T, None]]:
        return self._dependents if direction == "dependents" else self._dependencies

    def bfs(self, start: T, direction: Direction = "dependents") -> list[T]:
        """Breadth-first order from `start` (nearest steps first), including `start`."""
        graph = self._neighbours(direction)
        seen = {start}
        order = [start]
        queue = deque([start])
        while queue:
            for neighbour in graph[queue.popleft()]:
                if neighbour not in seen:
                    seen.add(neighbour)
                    order.append(neighbour)
                    queue.append(neighbour)
        return order

    def dfs(self, start: T, direction: Direction = "dependents") -> list[T]:
        """Depth-first (pre-order) from `start`, including `start`."""
        graph = self._neighbours(direction)
        seen: set[T] = set()
        order: list[T] = []
        stack = [start]
        while stack:
            node = stack.pop()
            if node in seen:
                continue
            seen.add(node)
            order.append(node)
            stack.extend(
                reversed(list(graph[node]))
            )  # reversed, so the first neighbour is visited first
        return order

    def ancestors(self, node: T) -> list[T]:
        """Everything `node` depends on, directly or indirectly."""
        return self.bfs(node, "dependencies")[1:]

    def descendants(self, node: T) -> list[T]:
        """Everything that directly or indirectly depends on `node`."""
        return self.bfs(node, "dependents")[1:]

    def shortest_path(
        self, source: T, target: T, direction: Direction = "dependents"
    ) -> list[T] | None:
        """The fewest-hops chain from source to target, or None if they are not connected."""
        graph = self._neighbours(direction)
        parent: dict[T, T | None] = {source: None}
        queue = deque([source])
        while queue:
            node = queue.popleft()
            if node == target:
                path = []
                current: T | None = node
                while current is not None:
                    path.append(current)
                    current = parent[current]
                return path[::-1]
            for neighbour in graph[node]:
                if neighbour not in parent:
                    parent[neighbour] = node
                    queue.append(neighbour)
        return None

    # --- ordering -------------------------------------------------------------------------

    def topological_order(self, priority: Callable[[T], float] | None = None) -> list[T]:
        """An order in which every step comes after everything it depends on (Kahn's algorithm).

        Without `priority` the order is deterministic (steps are taken in the order they were
        added). With `priority`, among the steps that are ready at any moment the one with the
        lowest value goes first, so urgent work is done as early as the dependencies allow.
        """
        waiting = {node: len(deps) for node, deps in self._dependencies.items()}
        order: list[T] = []
        if priority is None:
            ready = deque(node for node, count in waiting.items() if count == 0)
            while ready:
                node = ready.popleft()
                order.append(node)
                for dependent in self._dependents[node]:
                    waiting[dependent] -= 1
                    if waiting[dependent] == 0:
                        ready.append(dependent)
        else:
            queue: PriorityQueue[T] = PriorityQueue()
            for node, count in waiting.items():
                if count == 0:
                    queue.push(node, priority(node))
            while queue:
                node = queue.pop()
                order.append(node)
                for dependent in self._dependents[node]:
                    waiting[dependent] -= 1
                    if waiting[dependent] == 0:
                        queue.push(dependent, priority(dependent))
        return order

    def levels(self) -> list[list[T]]:
        """Group steps into waves. Everything in one wave can run in parallel, and each wave
        depends only on earlier waves. Wave number = length of the longest chain below a step."""
        level: dict[T, int] = {}
        for node in self.topological_order():
            level[node] = 1 + max((level[dep] for dep in self._dependencies[node]), default=-1)
        waves: list[list[T]] = [[] for _ in range(max(level.values(), default=-1) + 1)]
        for node in self._dependencies:  # insertion order inside each wave
            waves[level[node]].append(node)
        return waves

    def ready(self, done: Collection[T]) -> list[T]:
        """Steps that may start now: not finished, with every dependency finished."""
        finished = set(done)
        return [
            node
            for node, deps in self._dependencies.items()
            if node not in finished and all(dep in finished for dep in deps)
        ]

    def critical_path(
        self, cost: Callable[[T], float] = lambda _node: 1.0
    ) -> tuple[float, list[T]]:
        """The longest chain of dependent steps by total cost: the minimum time the whole plan
        can take even with unlimited parallelism. Returns (total_cost, steps_in_order)."""
        best: dict[T, float] = {}
        previous: dict[T, T | None] = {}
        for node in self.topological_order():
            via: T | None = None
            base = 0.0
            for dep in self._dependencies[node]:
                if via is None or best[dep] > base:
                    via, base = dep, best[dep]
            best[node] = base + cost(node)
            previous[node] = via
        if not best:
            return 0.0, []
        end = max(best, key=lambda node: best[node])
        path: list[T] = []
        step: T | None = end
        while step is not None:
            path.append(step)
            step = previous[step]
        return best[end], path[::-1]
