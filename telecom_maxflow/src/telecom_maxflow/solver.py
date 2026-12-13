from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .analysis import CutResult, CycleFlow, RouteFlow, calculate_min_cut, decompose_flow, validate_flow_solution
from .lp import LinearProgram, build_max_flow_lp, solve_lp
from .models import NetworkModel
from .simplex import SimplexResult


@dataclass(slots=True)
class NetworkSolution:
    max_flow: float
    edge_flows: dict[str, float]
    utilization: dict[str, float | None]
    routes: list[RouteFlow]
    cycles: list[CycleFlow]
    min_cut: CutResult
    lp: LinearProgram
    simplex: SimplexResult
    validation_issues: list[str]


def has_source_sink_path(model: NetworkModel) -> bool:
    if model.source_id is None or model.sink_id is None:
        return False
    outgoing: dict[str, list[str]] = {node.id: [] for node in model.nodes}
    for edge in model.edges:
        if edge.capacity > 0:
            outgoing[edge.source].append(edge.target)
    seen = {model.source_id}
    stack = [model.source_id]
    while stack:
        current = stack.pop()
        if current == model.sink_id:
            return True
        for target in outgoing[current]:
            if target not in seen:
                seen.add(target)
                stack.append(target)
    return model.sink_id in seen


def solve_network(model: NetworkModel, eps: float = 1e-9, max_iterations: int = 10000) -> NetworkSolution:
    errors = model.validate()
    if errors:
        raise ValueError("Проверьте модель сети:\n" + "\n".join(errors))

    lp = build_max_flow_lp(model)
    simplex = solve_lp(lp, eps=eps, max_iterations=max_iterations)
    if simplex.status != "optimal":
        raise RuntimeError(f"Симплекс-метод завершился со статусом {simplex.status}: {simplex.message}")

    max_flow = float(simplex.variables[-1])
    if abs(max_flow) <= eps:
        max_flow = 0.0
    edge_flows = {
        edge.id: max(0.0, float(simplex.variables[i]))
        for i, edge in enumerate(model.edges)
    }
    utilization: dict[str, float | None] = {}
    for edge in model.edges:
        if edge.capacity <= eps:
            utilization[edge.id] = 0.0 if edge_flows[edge.id] <= eps else None
        else:
            utilization[edge.id] = 100.0 * edge_flows[edge.id] / edge.capacity

    routes, cycles = decompose_flow(model, edge_flows, max_flow, eps=max(eps * 10, 1e-8))
    min_cut = calculate_min_cut(model, edge_flows, eps=max(eps * 10, 1e-8))
    validation_issues = validate_flow_solution(model, edge_flows, max_flow)
    if abs(min_cut.capacity - max_flow) > max(1e-6, abs(max_flow) * 1e-7):
        validation_issues.append(
            f"Проверка минимального разреза: его ёмкость {min_cut.capacity:g} не совпадает с F={max_flow:g}."
        )
    route_total = sum(route.amount for route in routes)
    if abs(route_total - max_flow) > max(1e-6, abs(max_flow) * 1e-7):
        validation_issues.append(
            f"Сумма потоков по маршрутам {route_total:g} не совпадает с F={max_flow:g}."
        )

    return NetworkSolution(
        max_flow=max_flow,
        edge_flows=edge_flows,
        utilization=utilization,
        routes=routes,
        cycles=cycles,
        min_cut=min_cut,
        lp=lp,
        simplex=simplex,
        validation_issues=validation_issues,
    )
