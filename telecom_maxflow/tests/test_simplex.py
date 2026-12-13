import numpy as np
import pytest

from telecom_maxflow.simplex import two_phase_simplex


def test_two_phase_simple_lp():
    # max 3x + 2y; x+y<=4, x<=2, y<=3; optimum is x=2,y=2,z=10.
    result = two_phase_simplex(
        c=[3, 2],
        A_ub=[[1, 1], [1, 0], [0, 1]],
        b_ub=[4, 2, 3],
        A_eq=[],
        b_eq=[],
        variable_names=["x", "y"],
    )
    assert result.status == "optimal"
    assert result.objective == pytest.approx(10.0)
    assert result.variables.tolist() == pytest.approx([2.0, 2.0])


def test_equality_constraint_and_artificial_variables():
    # max x+y, x+y=5, x<=3, y<=4 gives x=3,y=2.
    result = two_phase_simplex(
        c=[1, 1],
        A_ub=[[1, 0], [0, 1]],
        b_ub=[3, 4],
        A_eq=[[1, 1]],
        b_eq=[5],
        variable_names=["x", "y"],
    )
    assert result.status == "optimal"
    assert result.objective == pytest.approx(5.0)
    assert result.variables.tolist() == pytest.approx([3.0, 2.0])
    assert abs(result.phase1_objective) < 1e-8


def test_redundant_equality_row_is_removed():
    result = two_phase_simplex(
        c=[1],
        A_ub=[[1]],
        b_ub=[7],
        A_eq=[[0], [0]],
        b_eq=[0, 0],
        variable_names=["x"],
    )
    assert result.status == "optimal"
    assert result.objective == pytest.approx(7.0)


def test_degenerate_problem_finishes():
    # Multiple active constraints at the origin; tests the Bland tie-break.
    result = two_phase_simplex(
        c=[1, 1],
        A_ub=[[1, 0], [0, 1], [1, 1]],
        b_ub=[0, 0, 0],
        A_eq=[],
        b_eq=[],
        variable_names=["x", "y"],
    )
    assert result.status == "optimal"
    assert result.objective == pytest.approx(0.0)


def test_infeasible_equalities_are_detected_in_phase_one():
    result = two_phase_simplex(
        c=[1],
        A_ub=[],
        b_ub=[],
        A_eq=[[1], [1]],
        b_eq=[1, 2],
        variable_names=["x"],
    )
    assert result.status == "infeasible"
    assert result.phase1_objective < -1e-8
