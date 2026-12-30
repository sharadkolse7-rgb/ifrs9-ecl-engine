"""PD term-structure checks: marginal vs cumulative PD, both curves.

The engine uses two lifetime-PD curves (constant hazard for staging /
simplified / SQL, shaped hazard for DCF measurement). These tests pin the
definitions a validator would check first -- marginal PDs sum to cumulative
PD, cumulative + survival = 1, year 1 reproduces the input 12-month PD --
and the exact points where the two curves cross, so the difference between
them is measured rather than asserted. See docs/pd_term_structure.md; the
last test fails if the numbers quoted there drift from the code.
"""
from pathlib import Path

import numpy as np
import pytest

from ecl_engine.staging import lifetime_pd
from ecl_engine.term_structure import (ANNUAL_PD_CAP, SHAPE_FACTORS,
                                       constant_hazard_lifetime_pd,
                                       cumulative_pd_shaped, monthly_hazard,
                                       pd_term_structure, shape_factor)

DOC = Path(__file__).resolve().parents[1] / "docs" / "pd_term_structure.md"


def test_shape_factors_peak_in_year_2_then_decay_and_flatten():
    assert SHAPE_FACTORS == (1.00, 1.15, 1.05, 0.92, 0.82, 0.75)
    assert shape_factor(0) == 1.00
    assert shape_factor(11) == 1.00
    assert shape_factor(12) == 1.15
    assert shape_factor(71) == 0.75
    # Beyond the table the conditional PD stays at the year-6 level.
    assert shape_factor(72) == shape_factor(239) == 0.75
    with pytest.raises(ValueError):
        shape_factor(-1)


@pytest.mark.parametrize("pd_12m", [0.001, 0.01, 0.03, 0.10, 0.30, 0.80])
def test_first_year_cumulative_reproduces_input_pd(pd_12m):
    curve = pd_term_structure(pd_12m, 12)
    assert curve["cumulative_pd"].iloc[-1] == pytest.approx(pd_12m, abs=1e-12)


def test_conditional_annual_pd_is_pd_times_shape():
    # Implied conditional PD for each year, recovered from survival ratios,
    # must equal pd_12m * shape (below the cap).
    curve = pd_term_structure(0.03, 84)
    survival = np.concatenate([[1.0], curve["survival_end"].to_numpy()[11::12]])
    conditional = 1.0 - survival[1:] / survival[:-1]
    expected = 0.03 * np.array([1.00, 1.15, 1.05, 0.92, 0.82, 0.75, 0.75])
    assert conditional == pytest.approx(expected, abs=1e-12)


def test_marginal_cumulative_survival_identities():
    curve = pd_term_structure(0.045, 60)
    assert curve["marginal_pd"].sum() == pytest.approx(
        curve["cumulative_pd"].iloc[-1], abs=1e-15)
    assert np.allclose(curve["cumulative_pd"] + curve["survival_end"], 1.0)
    assert np.allclose(curve["marginal_pd"],
                       curve["survival_start"] * curve["conditional_monthly_pd"])
    # Survival chains: each month starts where the previous month ended.
    assert np.allclose(curve["survival_start"].to_numpy()[1:],
                       curve["survival_end"].to_numpy()[:-1])
    assert (curve["marginal_pd"] >= 0).all()
    assert curve["cumulative_pd"].is_monotonic_increasing
    assert curve["cumulative_pd"].between(0, 1).all()


def test_marginal_pd_peaks_at_start_of_year_2():
    # Hazard jumps 15% in year 2 while survival has barely fallen, so the
    # largest single-month default probability is month 13, not month 1.
    curve = pd_term_structure(0.03, 72)
    assert int(curve["marginal_pd"].idxmax()) + 1 == 13
    assert curve["marginal_pd"].iloc[12] > curve["marginal_pd"].iloc[0]


def test_zero_pd_and_cap_behaviour():
    assert pd_term_structure(0.0, 36)["cumulative_pd"].iloc[-1] == 0.0
    # The 0.95 annual cap binds before pd_12m = 1: first-year cumulative PD
    # is the cap, not the input. Pinned so the cap is a stated choice.
    assert pd_term_structure(1.0, 12)["cumulative_pd"].iloc[-1] == \
        pytest.approx(ANNUAL_PD_CAP, abs=1e-12)
    hazard = monthly_hazard(np.array([0.99]), 12)  # 0.99 * 1.15, capped
    assert hazard[0] == pytest.approx(1 - (1 - ANNUAL_PD_CAP) ** (1 / 12))


def test_invalid_inputs_raise():
    with pytest.raises(ValueError):
        pd_term_structure(-0.01, 12)
    with pytest.raises(ValueError):
        pd_term_structure(1.01, 12)
    with pytest.raises(ValueError):
        pd_term_structure(0.03, -1)
    with pytest.raises(ValueError):
        cumulative_pd_shaped(np.array([0.03]), np.array([-1]))
    empty = pd_term_structure(0.03, 0)
    assert len(empty) == 0
    assert list(empty.columns) == list(pd_term_structure(0.03, 1).columns)


def test_vectorised_cumulative_matches_scalar_curve():
    pd_12m = np.array([0.01, 0.03, 0.10, 0.30, 0.03])
    months = np.array([0, 12, 36, 60, 71])
    vector = cumulative_pd_shaped(pd_12m, months)
    scalar = [0.0] + [pd_term_structure(p, m)["cumulative_pd"].iloc[-1]
                      for p, m in zip(pd_12m[1:], months[1:])]
    assert vector == pytest.approx(np.array(scalar), abs=1e-15)


def test_staging_lifetime_pd_is_the_constant_hazard_curve():
    pd_12m = np.array([0.01, 0.03, 0.10])
    years = np.array([1.0, 3.0, 5.0])
    assert np.array_equal(lifetime_pd(pd_12m, years),
                          constant_hazard_lifetime_pd(pd_12m, years))
    assert lifetime_pd(pd_12m, years) == pytest.approx(
        1 - (1 - pd_12m) ** years)


# Exact crossover points at pd_12m = 3%: shaped sits above constant at
# 2-3 years (seasoning peak), crosses near year 5, and is materially below
# by year 10 because the shape decays to 0.75 and stays there.
@pytest.mark.parametrize("years,shaped,constant", [
    (1, 0.030000, 0.030000),
    (2, 0.063465, 0.059100),
    (3, 0.092966, 0.087327),
    (5, 0.139697, 0.141266),
    (10, 0.232223, 0.262576),
])
def test_shaped_vs_constant_cumulative_at_3pct(years, shaped, constant):
    assert cumulative_pd_shaped(np.array([0.03]),
                                np.array([years * 12]))[0] == \
        pytest.approx(shaped, abs=5e-7)
    assert constant_hazard_lifetime_pd(np.array([0.03]),
                                       np.array([years]))[0] == \
        pytest.approx(constant, abs=5e-7)


def test_shaped_above_constant_early_below_late_across_pd_levels():
    for pd_12m in [0.01, 0.03, 0.10, 0.30]:
        shaped_3y = cumulative_pd_shaped(np.array([pd_12m]), np.array([36]))[0]
        const_3y = constant_hazard_lifetime_pd(np.array([pd_12m]),
                                               np.array([3]))[0]
        shaped_10y = cumulative_pd_shaped(np.array([pd_12m]),
                                          np.array([120]))[0]
        const_10y = constant_hazard_lifetime_pd(np.array([pd_12m]),
                                                np.array([10]))[0]
        assert shaped_3y > const_3y
        assert shaped_10y < const_10y


def test_doc_numbers_match_code():
    doc = DOC.read_text()
    for years in [1, 2, 3, 5, 10]:
        shaped = cumulative_pd_shaped(np.array([0.03]),
                                      np.array([years * 12]))[0]
        constant = constant_hazard_lifetime_pd(np.array([0.03]),
                                               np.array([years]))[0]
        assert f"{shaped * 100:.2f}%" in doc
        assert f"{constant * 100:.2f}%" in doc
    for factor in SHAPE_FACTORS:
        assert f"{factor:.2f}" in doc
