import pytest

from telecom_maxflow.analysis import decompose_flow
from telecom_maxflow.models import NetworkEdge, NetworkModel, NetworkNode
from telecom_maxflow.solver import solve_network


def make_model(nodes, edges, source="S", sink="T"):
    return NetworkModel(
        nodes=[NetworkNode(node_id, node_id, i * 100.0, 0.0) for i, node_id in enumerate(nodes)],
        edges=[NetworkEdge(*edge) for edge in edges],
        source_id=source,
        sink_id=sink,
    )


def test_single_link():
    model = make_model(["S", "T"], [("e1", "S", "T", 10.0)])
    result = solve_network(model)
    assert result.max_flow == pytest.approx(10.0)
    assert result.edge_flows["e1"] == pytest.approx(10.0)
    assert result.min_cut.capacity == pytest.approx(10.0)
    assert sum(route.amount for route in result.routes) == pytest.approx(10.0)
    assert result.validation_issues == []


def test_two_parallel_routes():
    model = make_model(
        ["S", "A", "B", "T"],
        [
            ("sa", "S", "A", 10), ("at", "A", "T", 10),
            ("sb", "S", "B", 5), ("bt", "B", "T", 5),
        ],
    )
    result = solve_network(model)
    assert result.max_flow == pytest.approx(15.0)
    assert sum(route.amount for route in result.routes) == pytest.approx(15.0)
    assert result.min_cut.capacity == pytest.approx(15.0)


def test_internal_bottleneck():
    model = make_model(
        ["S", "A", "B", "T"],
        [
            ("sa", "S", "A", 100),
            ("ab", "A", "B", 7),
            ("bt", "B", "T", 100),
            ("st", "S", "T", 3),
        ],
    )
    result = solve_network(model)
    assert result.max_flow == pytest.approx(10.0)
    assert result.edge_flows["ab"] == pytest.approx(7.0)


def test_no_path_has_zero_flow():
    model = make_model(["S", "A", "T"], [("sa", "S", "A", 10)])
    result = solve_network(model)
    assert result.max_flow == pytest.approx(0.0)
    assert sum(route.amount for route in result.routes) == pytest.approx(0.0)
    assert result.min_cut.capacity == pytest.approx(0.0)


def test_parallel_edges_same_pair():
    model = make_model(
        ["S", "T"],
        [("e1", "S", "T", 4), ("e2", "S", "T", 9), ("e3", "T", "S", 6)],
    )
    result = solve_network(model)
    assert result.max_flow == pytest.approx(13.0)
    assert result.edge_flows["e1"] == pytest.approx(4.0)
    assert result.edge_flows["e2"] == pytest.approx(9.0)
    assert result.edge_flows["e3"] == pytest.approx(0.0)


def test_zero_capacity_line():
    model = make_model(["S", "T"], [("e1", "S", "T", 0)])
    result = solve_network(model)
    assert result.max_flow == pytest.approx(0.0)
    assert result.utilization["e1"] == pytest.approx(0.0)


def test_opposite_directions_are_independent():
    model = make_model(
        ["S", "T"],
        [("forward", "S", "T", 12), ("backward", "T", "S", 100)],
    )
    result = solve_network(model)
    assert result.max_flow == pytest.approx(12.0)
    assert result.edge_flows["backward"] == pytest.approx(0.0)


def test_cycles_are_separated_from_paths():
    model = make_model(
        ["S", "A", "T"],
        [("sa", "S", "A", 8), ("at", "A", "T", 8), ("as", "A", "S", 2)],
    )
    # This decomposition fixture includes a 2-unit circulation S->A->S and
    # an 6-unit source-sink path after adding the auxiliary T->S edge.
    routes, cycles = decompose_flow(
        model,
        {"sa": 8.0, "at": 6.0, "as": 2.0},
        6.0,
    )
    assert sum(route.amount for route in routes) == pytest.approx(6.0)
    assert sum(cycle.amount for cycle in cycles) == pytest.approx(2.0)


def test_many_small_graphs_match_bruteforce_min_cut():
    import itertools
    import random

    rng = random.Random(44)
    for case in range(25):
        node_ids = [f"v{i}" for i in range(5)]
        edges = []
        for source in node_ids:
            for target in node_ids:
                if source != target and rng.random() < 0.28:
                    edges.append((f"e{len(edges)}", source, target, rng.randint(0, 20)))
                    if rng.random() < 0.08:
                        edges.append((f"e{len(edges)}", source, target, rng.randint(0, 20)))
        model = make_model(node_ids, edges, source="v0", sink="v4")
        result = solve_network(model)

        best_cut = float("inf")
        inner_nodes = node_ids[1:-1]
        for mask in range(1 << len(inner_nodes)):
            source_side = {"v0"} | {
                inner_nodes[index]
                for index in range(len(inner_nodes))
                if mask & (1 << index)
            }
            capacity = sum(
                edge.capacity for edge in model.edges
                if edge.source in source_side and edge.target not in source_side
            )
            best_cut = min(best_cut, capacity)
        assert result.max_flow == pytest.approx(best_cut)
        assert result.validation_issues == []
