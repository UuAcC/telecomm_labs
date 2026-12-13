from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from .models import NetworkModel


@dataclass(slots=True)
class RouteFlow:
    edge_ids: list[str]
    node_ids: list[str]
    amount: float


@dataclass(slots=True)
class CycleFlow:
    edge_ids: list[str]
    amount: float


@dataclass(slots=True)
class CutResult:
    source_side: set[str]
    sink_side: set[str]
    edge_ids: list[str]
    capacity: float


def decompose_flow(
    model: NetworkModel,
    edge_flows: dict[str, float],
    max_flow: float,
    eps: float = 1e-8,
) -> tuple[list[RouteFlow], list[CycleFlow]]:
    """Decompose a feasible flow into source-sink paths and circulation cycles.

    An auxiliary t->s edge carrying F turns the network flow into a circulation.
    Cycle extraction then guarantees that extracted path weights sum to F even
    when the simplex solution contains cycles passing through source/sink.
    """
    residual: dict[str, float] = {
        edge.id: max(0.0, float(edge_flows.get(edge.id, 0.0))) for edge in model.edges
    }
    auxiliary_id = "__AUX_T_TO_S__"
    while auxiliary_id in residual:
        auxiliary_id += "_"
    residual[auxiliary_id] = max(0.0, float(max_flow))

    edge_lookup = {edge.id: edge for edge in model.edges}
    edge_lookup[auxiliary_id] = type("AuxEdge", (), {"id": auxiliary_id, "source": model.sink_id, "target": model.source_id})()
    outgoing: dict[str, list[str]] = {node.id: [] for node in model.nodes}
    for edge in model.edges:
        outgoing[edge.source].append(edge.id)
    outgoing[model.sink_id].append(auxiliary_id)

    routes: list[RouteFlow] = []
    cycles: list[CycleFlow] = []

    def find_cycle() -> list[str] | None:
        state = {node.id: 0 for node in model.nodes}
        node_stack: list[str] = []
        edge_stack: list[str] = []

        def visit(node_id: str) -> list[str] | None:
            state[node_id] = 1
            node_stack.append(node_id)
            for edge_id in outgoing.get(node_id, []):
                if residual.get(edge_id, 0.0) <= eps:
                    continue
                target = edge_lookup[edge_id].target
                if state[target] == 0:
                    edge_stack.append(edge_id)
                    found = visit(target)
                    if found is not None:
                        return found
                    edge_stack.pop()
                elif state[target] == 1:
                    start = node_stack.index(target)
                    return edge_stack[start:] + [edge_id]
            node_stack.pop()
            state[node_id] = 2
            return None

        for node in model.nodes:
            if state[node.id] == 0:
                found = visit(node.id)
                if found is not None:
                    return found
        return None

    iteration_guard = 0
    while True:
        cycle = find_cycle()
        if cycle is None:
            break
        amount = min(residual[edge_id] for edge_id in cycle)
        if amount <= eps:
            break
        for edge_id in cycle:
            residual[edge_id] -= amount
            if abs(residual[edge_id]) <= eps:
                residual[edge_id] = 0.0
        if auxiliary_id in cycle:
            aux_index = cycle.index(auxiliary_id)
            path_edges = cycle[aux_index + 1:] + cycle[:aux_index]
            node_ids = [model.source_id]
            current = model.source_id
            valid_path = True
            for edge_id in path_edges:
                edge = edge_lookup[edge_id]
                if edge.source != current:
                    valid_path = False
                    break
                current = edge.target
                node_ids.append(current)
            if valid_path and current == model.sink_id:
                routes.append(RouteFlow(path_edges, node_ids, amount))
            else:
                # При нарушении инварианта не теряем данные: явно отмечаем цикл.
                cycles.append(CycleFlow(cycle, amount))
        else:
            cycles.append(CycleFlow(cycle, amount))
        iteration_guard += 1
        if iteration_guard > (len(model.edges) + len(model.nodes) + 1) * 1000:
            break

    return routes, cycles


def calculate_min_cut(
    model: NetworkModel,
    edge_flows: dict[str, float],
    eps: float = 1e-8,
) -> CutResult:
    """Find the source side of the residual graph after the simplex solution."""
    outgoing: dict[str, list[tuple[str, str]]] = {node.id: [] for node in model.nodes}
    for edge in model.edges:
        flow = float(edge_flows.get(edge.id, 0.0))
        if edge.capacity - flow > eps:
            outgoing[edge.source].append((edge.target, edge.id))  # residual forward arc
        if flow > eps:
            outgoing[edge.target].append((edge.source, edge.id))  # residual reverse arc

    reachable = {model.source_id}
    stack = [model.source_id]
    while stack:
        node_id = stack.pop()
        for target, _edge_id in outgoing.get(node_id, []):
            if target not in reachable:
                reachable.add(target)
                stack.append(target)

    sink_side = {node.id for node in model.nodes} - reachable
    cut_edges = [
        edge.id for edge in model.edges
        if edge.source in reachable and edge.target in sink_side
    ]
    capacity = sum(model.edge_by_id(edge_id).capacity for edge_id in cut_edges)
    return CutResult(reachable, sink_side, cut_edges, float(capacity))


def validate_flow_solution(
    model: NetworkModel,
    edge_flows: dict[str, float],
    max_flow: float,
    eps: float = 1e-7,
) -> list[str]:
    issues: list[str] = []
    balance = {node.id: 0.0 for node in model.nodes}  # out - in
    for edge in model.edges:
        value = float(edge_flows.get(edge.id, 0.0))
        if value < -eps:
            issues.append(f"Линия {edge.id}: отрицательный поток.")
        if value > edge.capacity + eps:
            issues.append(f"Линия {edge.id}: поток превышает пропускную способность.")
        balance[edge.source] += value
        balance[edge.target] -= value
    for node in model.nodes:
        expected = 0.0
        if node.id == model.source_id:
            expected = max_flow
        elif node.id == model.sink_id:
            expected = -max_flow
        if abs(balance[node.id] - expected) > eps:
            issues.append(f"Узел {node.id}: нарушен баланс потока ({balance[node.id]:g} вместо {expected:g}).")
    return issues
