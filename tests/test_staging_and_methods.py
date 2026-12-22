import numpy as np
import pandas as pd
import pytest

from ecl_engine.data_generation import generate_portfolio
from ecl_engine.methods import (BASE_TRANSITION, SCENARIOS,
                                cumulative_default_prob, ecl_dcf,
                                ecl_roll_rate, ecl_scenario_weighted,
                                ecl_simplified, single_loan_ecl)
from ecl_engine.staging import assign_stage, lifetime_pd


@pytest.fixture(scope="module")
def staged():
    return assign_stage(generate_portfolio(n=5000, seed=1))


def test_portfolio_shape_and_ranges(staged):
    assert len(staged) == 5000
    assert staged["pd_current_12m"].between(0, 1).all()
    assert staged["lgd"].between(0, 1).all()
    assert (staged["ead"] >= staged["drawn_balance"] - 0.01).all()


def test_stage3_is_90dpd(staged):
    assert (staged.loc[staged["stage"] == 3, "dpd"] >= 90).all()
    assert (staged.loc[staged["dpd"] >= 90, "stage"] == 3).all()


def test_30dpd_backstop(staged):
    mask = staged["dpd"].between(30, 89)
    assert (staged.loc[mask, "stage"] >= 2).all()


def test_lifetime_pd_monotonic():
    assert lifetime_pd(np.array([0.05]), np.array([3])) > lifetime_pd(np.array([0.05]), np.array([1]))
    assert lifetime_pd(np.array([0.0]), np.array([5]))[0] == 0


def test_ecl_increases_with_pd_and_lgd():
    low = single_loan_ecl(0.01, 0.4, 100000, stage=2)
    high_pd = single_loan_ecl(0.08, 0.4, 100000, stage=2)
    high_lgd = single_loan_ecl(0.01, 0.8, 100000, stage=2)
    for method in low:
        assert high_lgd[method] > low[method]
        if method == "roll_rate":
            # Roll-rate is delinquency-driven and does not consume PD at all.
            assert high_pd[method] == low[method]
        else:
            assert high_pd[method] > low[method]


def test_stage2_ecl_exceeds_stage1():
    s1 = single_loan_ecl(0.03, 0.55, 50000, stage=1)
    s2 = single_loan_ecl(0.03, 0.55, 50000, stage=2)
    s3 = single_loan_ecl(0.03, 0.55, 50000, stage=3)
    assert s2["scenario_weighted"] > s1["scenario_weighted"]
    assert s3["scenario_weighted"] > s2["scenario_weighted"]


def test_simplified_overstates_dcf_on_amortising_book(staged):
    # No discounting / no amortisation must overstate lifetime ECL.
    stage2 = staged[staged["stage"] == 2]
    assert ecl_simplified(stage2).sum() > ecl_dcf(stage2).sum()


def test_scenario_weights_and_ordering(staged):
    assert abs(sum(s["weight"] for s in SCENARIOS.values()) - 1) < 1e-9
    weighted, by_scenario = ecl_scenario_weighted(staged)
    assert by_scenario["downside"].sum() > by_scenario["base"].sum()
    assert by_scenario["base"].sum() > by_scenario["upside"].sum()
    assert by_scenario["upside"].sum() < weighted.sum() < by_scenario["downside"].sum()


def test_transition_matrix_rows_sum_to_one():
    assert np.allclose(BASE_TRANSITION.sum(axis=1), 1.0)


def test_cumulative_default_prob_ordering():
    cum12 = cumulative_default_prob(12)
    assert cum12[3] > cum12[2] > cum12[1] > cum12[0]
    assert cumulative_default_prob(36)[0] > cum12[0]


def test_all_methods_positive_and_bounded(staged):
    for fn in [ecl_simplified, ecl_dcf, ecl_roll_rate]:
        ecl = fn(staged)
        assert (ecl >= 0).all()
        assert (ecl <= staged["ead"].to_numpy() + 1e-6).all()
