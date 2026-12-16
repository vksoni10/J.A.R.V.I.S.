"""Tests for the dependency graph."""

import random

import pytest

from app.algorithms.dag import CycleError, DependencyGraph, find_cycle

PLAN = {"report": ["summary", "chart"], "summary": ["search"], "chart": ["search"], "search": []}


def test_every_step_comes_after_what_it_depends_on() -> None:
    order = DependencyGraph.from_dependencies(PLAN).topological_order()
    assert order == ["search", "summary", "chart", "report"]
    for step, deps in PLAN.items():
        assert all(order.index(dep) < order.index(step) for dep in deps)


def test_independent_steps_keep_the_order_they_were_added() -> None:
    graph: DependencyGraph[str] = DependencyGraph()
    for node in ["c", "a", "b"]:
        graph.add_node(node)
    assert graph.topological_order() == ["c", "a", "b"]


def test_urgent_steps_go_first_when_dependencies_allow() -> None:
    graph = DependencyGraph.from_dependencies({"a": [], "b": [], "c": ["a"]})
    priority = {"a": 5, "b": 1, "c": 0}
    # c is the most urgent but has to wait for a, so b (urgent and free) goes first.
    assert graph.topological_order(priority.__getitem__) == ["b", "a", "c"]


def test_a_step_cannot_depend_on_itself() -> None:
    graph: DependencyGraph[str] = DependencyGraph()
    with pytest.raises(CycleError):
        graph.add_dependency("a", "a")


def test_loops_are_refused_and_the_loop_is_reported() -> None:
    graph: DependencyGraph[str] = DependencyGraph()
    graph.add_dependency("b", "a")  # b waits for a
    graph.add_dependency("c", "b")
    with pytest.raises(CycleError) as info:
        graph.add_dependency("a", "c")  # a waits for c: a -> c -> b -> a
    assert info.value.cycle == ["a", "c", "b", "a"]  # a depends on c depends on b depends on a
    assert "->" in str(info.value)
    assert graph.dependencies_of("a") == []  # the refused edge was not added
    assert graph.topological_order() == ["a", "b", "c"]


def test_find_cycle_on_a_plain_mapping() -> None:
    assert find_cycle(PLAN) is None
    loop = find_cycle({"a": ["b"], "b": ["c"], "c": ["a"], "x": []})
    assert loop is not None and loop[0] == loop[-1] and set(loop) == {"a", "b", "c"}
    assert find_cycle({"a": ["a"]}) == ["a", "a"]
    assert find_cycle({"a": ["b"], "b": []}) is None
    assert find_cycle({}) is None


def test_waves_of_parallel_work() -> None:
    graph = DependencyGraph.from_dependencies(PLAN)
    assert graph.levels() == [["search"], ["summary", "chart"], ["report"]]
    assert DependencyGraph().levels() == []


def test_ready_steps_depend_only_on_finished_ones() -> None:
    graph = DependencyGraph.from_dependencies(PLAN)
    assert graph.ready([]) == ["search"]
    assert graph.ready(["search"]) == ["summary", "chart"]
    assert graph.ready(["search", "summary"]) == ["chart"]
    assert graph.ready(["search", "summary", "chart"]) == ["report"]
    assert graph.ready(["search", "summary", "chart", "report"]) == []


def test_ancestors_and_descendants() -> None:
    graph = DependencyGraph.from_dependencies(PLAN)
    assert set(graph.ancestors("report")) == {"summary", "chart", "search"}
    assert graph.ancestors("search") == []
    assert set(graph.descendants("search")) == {"summary", "chart", "report"}
    assert graph.descendants("report") == []


def test_breadth_first_visits_nearest_steps_first() -> None:
    graph = DependencyGraph.from_dependencies(PLAN)
    assert graph.bfs("search") == ["search", "summary", "chart", "report"]
    assert graph.bfs("report", "dependencies") == ["report", "summary", "chart", "search"]


def test_depth_first_goes_deep_before_wide() -> None:
    graph = DependencyGraph.from_dependencies(
        {"a": [], "b": ["a"], "c": ["a"], "d": ["b"], "e": ["c"]}
    )
    assert graph.dfs("a") == ["a", "b", "d", "c", "e"]


def test_shortest_path() -> None:
    graph = DependencyGraph.from_dependencies(PLAN)
    assert graph.shortest_path("search", "report") in (
        ["search", "summary", "report"],
        ["search", "chart", "report"],
    )
    assert graph.shortest_path("search", "search") == ["search"]
    assert graph.shortest_path("report", "search") is None  # wrong direction
    assert graph.shortest_path("report", "search", "dependencies") is not None


def test_removing_a_step_cleans_up_both_sides() -> None:
    graph = DependencyGraph.from_dependencies(PLAN)
    graph.remove_node("summary")
    assert "summary" not in graph and len(graph) == 3
    assert graph.dependencies_of("report") == ["chart"]
    assert graph.dependents_of("search") == ["chart"]
    assert graph.topological_order() == ["search", "chart", "report"]


def test_the_critical_path_is_the_longest_chain_by_cost() -> None:
    graph = DependencyGraph.from_dependencies({"a": [], "b": ["a"], "c": ["a"], "d": ["b", "c"]})
    cost = {"a": 2, "b": 3, "c": 1, "d": 4}.__getitem__
    assert graph.critical_path(cost) == (9.0, ["a", "b", "d"])
    assert graph.critical_path() == (3.0, ["a", "b", "d"])  # default: every step costs 1
    assert DependencyGraph().critical_path() == (0.0, [])


def test_unknown_steps_raise_key_errors() -> None:
    graph = DependencyGraph.from_dependencies(PLAN)
    for call in (graph.dependencies_of, graph.dependents_of, graph.remove_node):
        with pytest.raises(KeyError):
            call("nope")


def test_edges_and_nodes_listing() -> None:
    graph = DependencyGraph.from_dependencies({"b": ["a"]})
    assert graph.nodes() == ["b", "a"] and graph.edges() == [("b", "a")]


def test_very_long_chains_do_not_hit_the_recursion_limit() -> None:
    size = 20_000
    graph: DependencyGraph[int] = DependencyGraph()
    for step in range(1, size):
        graph.add_dependency(step, step - 1)
    assert graph.topological_order() == list(range(size))
    assert len(graph.dfs(0)) == size and len(graph.bfs(0)) == size
    assert len(graph.levels()) == size
    assert graph.critical_path()[0] == float(size)
    assert find_cycle({step: [step - 1] for step in range(1, size)}) is None


def test_random_graphs_are_ordered_correctly() -> None:
    rng = random.Random(99)
    for _ in range(40):
        count = rng.randrange(1, 40)
        edges = [(b, a) for a in range(count) for b in range(a + 1, count) if rng.random() < 0.15]
        names = list(range(count))
        rng.shuffle(names)  # insertion order unrelated to the dependency order
        graph: DependencyGraph[int] = DependencyGraph()
        for name in names:
            graph.add_node(name)
        for step, dep in edges:
            graph.add_dependency(step, dep)
        order = graph.topological_order()
        assert sorted(order) == list(range(count))
        position = {step: i for i, step in enumerate(order)}
        assert all(position[dep] < position[step] for step, dep in edges)
        waves = graph.levels()
        wave_of = {step: i for i, wave in enumerate(waves) for step in wave}
        assert all(wave_of[dep] < wave_of[step] for step, dep in edges)
        assert graph.ready([]) == [s for s in names if not graph.dependencies_of(s)]
