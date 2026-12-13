from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np


@dataclass(slots=True)
class SimplexIteration:
    phase: str
    number: int
    entering: str | None
    leaving: str | None
    pivot: float | None
    objective: float
    basis: tuple[str, ...]
    reduced_costs: tuple[tuple[str, float], ...]
    tableau: tuple[tuple[float, ...], ...]
    rhs: tuple[float, ...]
    note: str = ""


@dataclass(slots=True)
class SimplexResult:
    status: str
    objective: float
    variables: np.ndarray
    iterations: list[SimplexIteration]
    variable_names: list[str]
    message: str
    phase1_objective: float = 0.0
    basis: tuple[str, ...] = ()


def _snapshot(
    phase: str,
    number: int,
    tableau: np.ndarray,
    rhs: np.ndarray,
    basis: list[int],
    costs: np.ndarray,
    labels: list[str],
    entering: int | None = None,
    leaving_row: int | None = None,
    leaving_name: str | None = None,
    pivot: float | None = None,
    note: str = "",
) -> SimplexIteration:
    if len(basis):
        objective = float(np.dot(costs[np.asarray(basis, dtype=int)], rhs))
        reduced = costs - costs[np.asarray(basis, dtype=int)] @ tableau
    else:
        objective = 0.0
        reduced = costs.copy()
    basic = set(basis)
    reduced_pairs = tuple(
        (labels[j], float(reduced[j])) for j in range(len(labels)) if j not in basic
    )
    return SimplexIteration(
        phase=phase,
        number=number,
        entering=labels[entering] if entering is not None else None,
        leaving=leaving_name if leaving_name is not None else (labels[basis[leaving_row]] if leaving_row is not None else None),
        pivot=float(pivot) if pivot is not None else None,
        objective=objective,
        basis=tuple(labels[j] for j in basis),
        reduced_costs=reduced_pairs,
        tableau=tuple(tuple(float(v) for v in row) for row in tableau),
        rhs=tuple(float(v) for v in rhs),
        note=note,
    )


def _pivot(tableau: np.ndarray, rhs: np.ndarray, basis: list[int], row: int, col: int, eps: float) -> float:
    pivot_value = float(tableau[row, col])
    if abs(pivot_value) <= eps:
        raise ArithmeticError("Разрешающий элемент слишком близок к нулю.")
    tableau[row, :] /= pivot_value
    rhs[row] /= pivot_value
    for other in range(tableau.shape[0]):
        if other == row:
            continue
        factor = tableau[other, col]
        if abs(factor) > eps:
            tableau[other, :] -= factor * tableau[row, :]
            rhs[other] -= factor * rhs[row]
    # Убираем малые численные шумы, не меняя содержательные коэффициенты.
    tableau[np.abs(tableau) < eps * 0.1] = 0.0
    rhs[np.abs(rhs) < eps * 0.1] = 0.0
    basis[row] = col
    return pivot_value


def _run_simplex(
    tableau: np.ndarray,
    rhs: np.ndarray,
    basis: list[int],
    costs: np.ndarray,
    labels: list[str],
    phase: str,
    eps: float,
    max_iterations: int,
    trace: list[SimplexIteration],
) -> str:
    trace.append(_snapshot(phase, 0, tableau, rhs, basis, costs, labels, note="Начальная симплекс-таблица."))
    for iteration in range(1, max_iterations + 1):
        if basis:
            basic_costs = costs[np.asarray(basis, dtype=int)]
            reduced = costs - basic_costs @ tableau
            objective = float(np.dot(basic_costs, rhs))
        else:
            reduced = costs.copy()
            objective = 0.0

        basic_set = set(basis)
        # Правило Бланда: первая по индексу небазисная переменная с положительной оценкой.
        eligible = [j for j in range(len(labels)) if j not in basic_set and reduced[j] > eps]
        if not eligible:
            trace.append(_snapshot(phase, iteration, tableau, rhs, basis, costs, labels, note="Условие оптимальности выполнено: положительных оценок нет."))
            return "optimal"
        entering = eligible[0]

        direction = tableau[:, entering] if len(basis) else np.zeros(0)
        candidates = [i for i, value in enumerate(direction) if value > eps]
        if not candidates:
            trace.append(_snapshot(phase, iteration, tableau, rhs, basis, costs, labels, entering=entering, note="Целевая функция не ограничена сверху."))
            return "unbounded"

        ratios = [(float(rhs[i] / direction[i]), i) for i in candidates]
        min_ratio = min(value for value, _ in ratios)
        tied_rows = [i for value, i in ratios if abs(value - min_ratio) <= eps * max(1.0, abs(min_ratio))]
        # При равенстве отношений Бланда выбирает переменную с наименьшим индексом.
        leaving_row = min(tied_rows, key=lambda i: basis[i])
        leaving_name = labels[basis[leaving_row]]
        pivot_value = _pivot(tableau, rhs, basis, leaving_row, entering, eps)
        trace.append(
            _snapshot(
                phase,
                iteration,
                tableau,
                rhs,
                basis,
                costs,
                labels,
                entering=entering,
                leaving_row=leaving_row,
                leaving_name=leaving_name,
                pivot=pivot_value,
                note=f"В базис введена {labels[entering]}, из базиса выведена {leaving_name}.",
            )
        )
    return "iteration_limit"


def two_phase_simplex(
    c: Sequence[float],
    A_ub: Sequence[Sequence[float]] | np.ndarray,
    b_ub: Sequence[float] | np.ndarray,
    A_eq: Sequence[Sequence[float]] | np.ndarray,
    b_eq: Sequence[float] | np.ndarray,
    variable_names: Sequence[str] | None = None,
    eps: float = 1e-9,
    max_iterations: int = 10000,
) -> SimplexResult:
    """Solve max c*x subject to A_ub*x<=b_ub, A_eq*x=b_eq, x>=0.

    This is an in-project, tableau-based two-phase simplex implementation.
    Inequality right-hand sides must be nonnegative; this is true for link capacities.
    """
    c_arr = np.asarray(c, dtype=float).reshape(-1)
    n = len(c_arr)
    ub = np.asarray(A_ub, dtype=float)
    eq = np.asarray(A_eq, dtype=float)
    bub = np.asarray(b_ub, dtype=float).reshape(-1)
    beq = np.asarray(b_eq, dtype=float).reshape(-1)
    if ub.size == 0:
        ub = np.zeros((0, n), dtype=float)
    if eq.size == 0:
        eq = np.zeros((0, n), dtype=float)
    if ub.ndim != 2 or eq.ndim != 2 or ub.shape[1] != n or eq.shape[1] != n:
        raise ValueError("Матрицы ограничений имеют несовместимые размеры.")
    if ub.shape[0] != len(bub) or eq.shape[0] != len(beq):
        raise ValueError("Размеры векторов правых частей не совпадают с матрицами.")
    if not np.all(np.isfinite(c_arr)) or not np.all(np.isfinite(ub)) or not np.all(np.isfinite(eq)):
        raise ValueError("Коэффициенты задачи должны быть конечными числами.")
    if not np.all(np.isfinite(bub)) or not np.all(np.isfinite(beq)):
        raise ValueError("Правые части ограничений должны быть конечными числами.")
    if np.any(bub < -eps):
        raise ValueError("Для данного варианта двухфазного симплекс-метода правые части ограничений <= должны быть неотрицательными.")
    bub = np.maximum(bub, 0.0)

    user_names = list(variable_names or [f"x{j + 1}" for j in range(n)])
    if len(user_names) != n:
        raise ValueError("Количество имён переменных не совпадает с размерностью целевой функции.")

    m_ub, m_eq = ub.shape[0], eq.shape[0]
    total_cols = n + m_ub + m_eq
    tableau = np.zeros((m_ub + m_eq, total_cols), dtype=float)
    rhs = np.concatenate([bub, beq]).astype(float)
    if m_ub:
        tableau[:m_ub, :n] = ub
        tableau[np.arange(m_ub), n + np.arange(m_ub)] = 1.0
    if m_eq:
        tableau[m_ub:, :n] = eq
        tableau[m_ub + np.arange(m_eq), n + m_ub + np.arange(m_eq)] = 1.0

    labels = user_names + [f"s{i + 1}" for i in range(m_ub)] + [f"a{i + 1}" for i in range(m_eq)]
    basis = list(range(n, n + m_ub)) + list(range(n + m_ub, total_cols))
    trace: list[SimplexIteration] = []

    # Фаза I: max(-sum artificial), чтобы найти допустимый базис.
    costs1 = np.zeros(total_cols, dtype=float)
    if m_eq:
        costs1[n + m_ub:] = -1.0
    status1 = _run_simplex(tableau, rhs, basis, costs1, labels, "Фаза I", eps, max_iterations, trace)
    if status1 != "optimal":
        return SimplexResult(status1, 0.0, np.zeros(n), trace, user_names, "Не удалось завершить первую фазу симплекс-метода.")
    phase1_objective = float(np.dot(costs1[np.asarray(basis, dtype=int)], rhs)) if basis else 0.0
    if phase1_objective < -eps:
        return SimplexResult("infeasible", 0.0, np.zeros(n), trace, user_names, "Исходная система ограничений несовместна.", phase1_objective)

    # Удаляем искусственные переменные из базиса. Нулевые строки без реальных
    # небазисных коэффициентов являются линейно зависимыми и удаляются.
    artificial_start = n + m_ub
    rows_to_remove: list[int] = []
    non_art_columns = list(range(artificial_start))
    for row in range(len(basis)):
        if basis[row] < artificial_start:
            continue
        basic_set = set(basis)
        candidates = [j for j in non_art_columns if j not in basic_set and abs(tableau[row, j]) > eps]
        if candidates:
            _pivot(tableau, rhs, basis, row, min(candidates), eps)
        else:
            if abs(rhs[row]) > eps:
                return SimplexResult("infeasible", 0.0, np.zeros(n), trace, user_names, "Остаточная искусственная переменная имеет ненулевое значение.", phase1_objective)
            rows_to_remove.append(row)

    if rows_to_remove:
        keep_rows = [i for i in range(len(basis)) if i not in set(rows_to_remove)]
        tableau = tableau[keep_rows, :]
        rhs = rhs[keep_rows]
        basis = [basis[i] for i in keep_rows]

    # Отбрасываем искусственные столбцы и перенумеровываем базис.
    tableau = tableau[:, :artificial_start]
    labels = labels[:artificial_start]
    costs2 = np.concatenate([c_arr, np.zeros(m_ub, dtype=float)])
    trace.append(
        _snapshot(
            "Переход к фазе II", 0, tableau, rhs, basis, costs2, labels,
            note="Искусственные переменные исключены; сохранён допустимый базис. Далее оптимизируется исходная целевая функция.",
        )
    )

    status2 = _run_simplex(tableau, rhs, basis, costs2, labels, "Фаза II", eps, max_iterations, trace)
    if status2 != "optimal":
        return SimplexResult(status2, 0.0, np.zeros(n), trace, user_names, "Вторая фаза не завершилась оптимальным решением.", phase1_objective, tuple(labels[j] for j in basis))

    values = np.zeros(n, dtype=float)
    for row, basic_col in enumerate(basis):
        if basic_col < n:
            values[basic_col] = rhs[row]
    values[np.abs(values) < eps] = 0.0
    objective = float(np.dot(c_arr, values))
    return SimplexResult(
        status="optimal",
        objective=objective,
        variables=values,
        iterations=trace,
        variable_names=user_names,
        message="Оптимальное решение найдено двухфазным симплекс-методом.",
        phase1_objective=phase1_objective,
        basis=tuple(labels[j] for j in basis),
    )
