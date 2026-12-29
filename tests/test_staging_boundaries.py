"""Boundary tests for IFRS 9 staging (assign_stage / lifetime_pd).

The portfolio-level tests in test_staging_and_methods.py check aggregate
properties on synthetic data. These tests instead pin the exact decision
boundaries with hand-built loans, because staging is where a one-unit
error (29 vs 30 DPD, ratio 1.99 vs 2.00) silently moves a loan between
12-month and lifetime ECL:

- quantitative SICR needs BOTH lifetime-PD ratio >= 2.0 AND absolute
  increase >= 1pp, so a tiny PD multiplying several times over does not
  flag, and a large absolute rise below 2x does not flag either;
- DPD boundaries at 29/30 (Stage 2 backstop) and 89/90 (Stage 3);
- qualitative triggers alone, and trigger-attribution precedence when
  several triggers fire at once (the reported trigger masks the rest);
- horizon saturation: at long remaining maturities both lifetime PDs
  approach 1, so the ratio compresses toward 1 and the same annual PD
  deterioration stops flagging SICR. That is a known property of a
  ratio-on-lifetime-PD rule, pinned here so it is a documented choice,
  not a surprise.

Cure/probation is not tested because it is not simulated: this snapshot
engine has no payment history, so a loan cannot serve probation in
Stage 2 before returning to Stage 1 (see staging.assign_stage docstring
and docs/data_dictionary.md). Adding history-based cure rules is future
work, not current behaviour.

All loans use 12 months remaining maturity unless stated, so lifetime PD
equals the 12-month PD and the arithmetic can be checked by hand.
"""
import numpy as np
import pandas as pd
import pytest

from ecl_engine.staging import assign_stage, lifetime_pd


def loan(pd_orig=0.02, pd_curr=0.02, dpd=0, months=12,
         forbearance=False, watchlist=False):
    return {
        "pd_orig_12m": pd_orig,
        "pd_current_12m": pd_curr,
        "remaining_maturity_months": months,
        "dpd": dpd,
        "forbearance_flag": forbearance,
        "watchlist_flag": watchlist,
    }


def stage_of(**kwargs):
    out = assign_stage(pd.DataFrame([loan(**kwargs)]))
    return int(out.loc[0, "stage"]), out.loc[0, "stage_trigger"]


# --- Quantitative SICR: ratio AND absolute floor ---------------------------

def test_sicr_exactly_at_both_thresholds_flags_stage2():
    # Ratio exactly 2.0x and increase exactly 1pp: both are >=, so Stage 2.
    stage, trigger = stage_of(pd_orig=0.01, pd_curr=0.02)
    assert stage == 2
    assert trigger == "Quantitative SICR (lifetime PD)"


def test_tiny_pd_multiplying_does_not_flag():
    # 5x ratio but only +0.4pp: the absolute floor keeps this in Stage 1.
    stage, trigger = stage_of(pd_orig=0.001, pd_curr=0.005)
    assert stage == 1
    assert trigger == "No SICR"


def test_large_absolute_rise_below_2x_does_not_flag():
    # +5pp but only 1.5x: the ratio condition keeps this in Stage 1.
    stage, _ = stage_of(pd_orig=0.10, pd_curr=0.15)
    assert stage == 1


def test_ratio_just_below_2x_does_not_flag():
    stage, _ = stage_of(pd_orig=0.02, pd_curr=0.039)  # 1.95x, +1.9pp
    assert stage == 1


def test_pd_improvement_never_flags():
    stage, _ = stage_of(pd_orig=0.08, pd_curr=0.02)
    assert stage == 1


def test_custom_thresholds_change_the_decision():
    df = pd.DataFrame([loan(pd_orig=0.02, pd_curr=0.032)])  # 1.6x, +1.2pp
    assert assign_stage(df).loc[0, "stage"] == 1
    assert assign_stage(df, sicr_ratio=1.5).loc[0, "stage"] == 2
    # A stricter absolute floor blocks even a clear ratio breach.
    df2 = pd.DataFrame([loan(pd_orig=0.01, pd_curr=0.03)])  # 3x, +2pp
    assert assign_stage(df2, sicr_abs_pp=0.05).loc[0, "stage"] == 1


def test_long_horizon_compresses_sicr_ratio():
    # Same annual PDs (2% -> 5%): flags at 1 and 10 years remaining, but
    # at 20 years lifetime PDs are 33.2% vs 64.2% (ratio 1.93x), so the
    # ratio test fails despite a +30.9pp lifetime increase.
    assert stage_of(pd_orig=0.02, pd_curr=0.05, months=12)[0] == 2
    assert stage_of(pd_orig=0.02, pd_curr=0.05, months=120)[0] == 2
    stage, trigger = stage_of(pd_orig=0.02, pd_curr=0.05, months=240)
    assert stage == 1
    assert trigger == "No SICR"


# --- DPD backstop and credit-impaired boundaries ---------------------------

@pytest.mark.parametrize("dpd,expected", [(0, 1), (29, 1), (30, 2),
                                          (89, 2), (90, 3), (180, 3)])
def test_dpd_boundaries(dpd, expected):
    stage, _ = stage_of(dpd=dpd)
    assert stage == expected


def test_stage3_without_any_sicr():
    # 90+ DPD is credit-impaired even if PD has improved since origination.
    stage, trigger = stage_of(pd_orig=0.08, pd_curr=0.02, dpd=95)
    assert stage == 3
    assert trigger == "90+ DPD credit-impaired"


def test_30dpd_trigger_label():
    stage, trigger = stage_of(dpd=30)
    assert (stage, trigger) == (2, "30 DPD backstop")


# --- Qualitative triggers and attribution precedence -----------------------

@pytest.mark.parametrize("flag", ["forbearance", "watchlist"])
def test_qualitative_trigger_alone_flags_stage2(flag):
    stage, trigger = stage_of(**{flag: True})
    assert stage == 2
    assert trigger == "Qualitative (forbearance/watchlist)"


def test_trigger_precedence_masks_lower_triggers():
    # Backstop + quantitative SICR + qualitative all fire: only the
    # backstop is reported. Stage is right; attribution is lossy, which
    # docs/data_dictionary.md already flags as a caveat.
    stage, trigger = stage_of(pd_orig=0.01, pd_curr=0.04, dpd=45,
                              forbearance=True)
    assert (stage, trigger) == (2, "30 DPD backstop")
    # Quantitative outranks qualitative when there is no backstop.
    stage, trigger = stage_of(pd_orig=0.01, pd_curr=0.04, watchlist=True)
    assert (stage, trigger) == (2, "Quantitative SICR (lifetime PD)")
    # 90+ DPD outranks everything.
    stage, trigger = stage_of(pd_orig=0.01, pd_curr=0.04, dpd=120,
                              forbearance=True)
    assert (stage, trigger) == (3, "90+ DPD credit-impaired")


# --- lifetime_pd edges and input handling ----------------------------------

def test_lifetime_pd_edges():
    assert lifetime_pd(np.array([0.5]), np.array([0]))[0] == 0.0
    assert lifetime_pd(np.array([0.0]), np.array([10]))[0] == 0.0
    # PD of 1 is clipped to 0.999 so survival maths stays finite.
    assert lifetime_pd(np.array([1.0]), np.array([1]))[0] == pytest.approx(0.999)
    # Out-of-range negative PD is clipped to 0, not propagated.
    assert lifetime_pd(np.array([-0.1]), np.array([5]))[0] == 0.0
    # Constant-hazard identity: 1 - (1-p)^t.
    assert lifetime_pd(np.array([0.05]), np.array([3]))[0] == pytest.approx(
        1 - 0.95 ** 3)


def test_assign_stage_does_not_mutate_input():
    df = pd.DataFrame([loan(pd_orig=0.01, pd_curr=0.04, dpd=45)])
    cols_before = list(df.columns)
    assign_stage(df)
    assert list(df.columns) == cols_before


def test_stage_and_trigger_domains():
    df = pd.DataFrame([
        loan(),
        loan(dpd=30),
        loan(dpd=90),
        loan(watchlist=True),
        loan(pd_orig=0.01, pd_curr=0.04),
    ])
    out = assign_stage(df)
    assert set(out["stage"]) == {1, 2, 3}
    assert set(out["stage_trigger"]) <= {
        "No SICR", "30 DPD backstop", "Quantitative SICR (lifetime PD)",
        "Qualitative (forbearance/watchlist)", "90+ DPD credit-impaired",
    }
    # Observed ratio is reported even when it does not drive the stage.
    assert out.loc[4, "sicr_ratio_observed"] == pytest.approx(4.0)
