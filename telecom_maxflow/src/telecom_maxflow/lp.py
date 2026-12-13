from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .models import NetworkModel
from .simplex import SimplexResult, two_phase_simplex


@dataclass(slots=True)
class LinearProgram:
    variable_names: list[str]
    objective: np.ndarray
    A_ub: np.ndarray
    b_ub: np.ndarray
    A_eq: np.ndarray
    b_eq: np.ndarray
    equality_labels: list[str]
    inequality_labels: list[str]

    def describe(self) -> str:
        lines = ["Целевая функция: максимизировать F", "", "Ограничения пропускной способности:"]
        for i, name in enumerate(self.inequality_labels):
            edge_name = name.removeprefix("capacity:")
            lines.append(f"  {self.variable_names[i]} ≤ {self.b_ub[i]:g}  ({edge_name})")
        lines.append("\nБаланс потоков:")
        for i, label in enumerate(self.equality_labels):
            terms = []
            for j, coefficient in enumerate(self.A_eq[i]):
                if abs(coefficient) < 1e-12:
                    continue
                sign = "+" if coefficient > 0 else "−"
                magnitude = "" if abs(coefficient) == 1 else f"{abs(coefficient):g}·"
                terms.append(f"{sign} {magnitude}{self.variable_names[j]}")
            expression = " ".join(terms).lstrip("+ ") or "0"
            lines.append(f"  {expression} = 0  ({label})")
        lines.append("\nНеотрицательность:")
        lines.append("  " + ", ".join(f"{name} ≥ 0" for name in self.variable_names))
        return "\n".join(lines)


def build_max_flow_lp(model: NetworkModel) -> LinearProgram:
    errors = model.validate()
    if errors:
        raise ValueError("Нельзя построить модель:\n" + "\n".join(errors))

    edge_count = len(model.edges)
    variable_names = [f"x_{edge.id}" for edge in model.edges] + ["F"]
    variable_count = edge_count + 1
    objective = np.zeros(variable_count, dtype=float)
    objective[-1] = 1.0

    A_ub = np.zeros((edge_count, variable_count), dtype=float)
    b_ub = np.zeros(edge_count, dtype=float)
    inequality_labels: list[str] = []
    for i, edge in enumerate(model.edges):
        A_ub[i, i] = 1.0
        b_ub[i] = edge.capacity
        inequality_labels.append(f"capacity:{edge.id}")

    # Баланс источника и всех промежуточных узлов. Баланс стока следует
    # из суммирования балансов всей сети, поэтому отдельная строка не нужна.
    row_nodes = [node for node in model.nodes if node.id != model.sink_id]
    A_eq = np.zeros((len(row_nodes), variable_count), dtype=float)
    b_eq = np.zeros(len(row_nodes), dtype=float)
    equality_labels: list[str] = []
    for row, node in enumerate(row_nodes):
        for col, edge in enumerate(model.edges):
            if edge.source == node.id:
                A_eq[row, col] += 1.0
            if edge.target == node.id:
                A_eq[row, col] -= 1.0
        if node.id == model.source_id:
            A_eq[row, -1] = -1.0
            equality_labels.append(f"source:{node.id}")
        else:
            equality_labels.append(f"conservation:{node.id}")

    return LinearProgram(
        variable_names=variable_names,
        objective=objective,
        A_ub=A_ub,
        b_ub=b_ub,
        A_eq=A_eq,
        b_eq=b_eq,
        equality_labels=equality_labels,
        inequality_labels=inequality_labels,
    )


def solve_lp(lp: LinearProgram, eps: float = 1e-9, max_iterations: int = 10000) -> SimplexResult:
    return two_phase_simplex(
        c=lp.objective,
        A_ub=lp.A_ub,
        b_ub=lp.b_ub,
        A_eq=lp.A_eq,
        b_eq=lp.b_eq,
        variable_names=lp.variable_names,
        eps=eps,
        max_iterations=max_iterations,
    )
