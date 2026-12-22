"""Four ECL measurement methods, implemented so they can be compared.

1. simplified   : PD x LGD x EAD, no discounting, no amortisation.
2. dcf          : marginal-PD discounted cash-flow ECL (monthly).
3. roll_rate    : DPD transition-matrix cumulative default probability.
4. scenario     : scenario-weighted version of the DCF method.

Stage determines horizon in every method: Stage 1 = 12-month ECL,
Stage 2 = lifetime ECL, Stage 3 = credit-impaired (PD = 100%).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .staging import lifetime_pd

SCENARIOS = {
    # weight, PD multiplier, LGD add-on (pp)
    "upside": dict(weight=0.20, pd_mult=0.80, lgd_add=-0.03),
    "base": dict(weight=0.50, pd_mult=1.00, lgd_add=0.00),
    "downside": dict(weight=0.30, pd_mult=1.45, lgd_add=0.06),
}


def ecl_simplified(df: pd.DataFrame, pd_mult: float = 1.0, lgd_add: float = 0.0) -> np.ndarray:
    years = df["remaining_maturity_months"].to_numpy() / 12.0
    pd12 = np.clip(df["pd_current_12m"].to_numpy() * pd_mult, 0, 0.999)
    lgd = np.clip(df["lgd"].to_numpy() + lgd_add, 0, 1)
    ead = df["ead"].to_numpy()
    stage = df["stage"].to_numpy()
    pd_horizon = np.where(stage == 1, pd12, lifetime_pd(pd12, years))
    pd_horizon = np.where(stage == 3, 1.0, pd_horizon)
    return pd_horizon * lgd * ead


def _monthly_hazard(pd12: np.ndarray, month_index: int) -> np.ndarray:
    """Conditional monthly default hazard with a mild term-structure shape.

    Hazard rises into year 2 (seasoning peak) then decays. Shape factors are
    illustrative; a production engine would estimate them from vintage data.
    """
    year = month_index // 12
    shape = [1.00, 1.15, 1.05, 0.92, 0.82, 0.75][min(year, 5)]
    annual = np.clip(pd12 * shape, 0, 0.95)
    return 1.0 - (1.0 - annual) ** (1.0 / 12.0)


def ecl_dcf(df: pd.DataFrame, pd_mult: float = 1.0, lgd_add: float = 0.0,
            discount_add: float = 0.0, recovery_lag_months: int = 12) -> np.ndarray:
    """Marginal PD x LGD x EAD(t), discounted at EIR, monthly buckets."""
    pd12 = np.clip(df["pd_current_12m"].to_numpy() * pd_mult, 0, 0.999)
    lgd = np.clip(df["lgd"].to_numpy() + lgd_add, 0, 1)
    ead0 = df["ead"].to_numpy()
    eir_m = (1.0 + df["eir"].to_numpy() + discount_add) ** (1.0 / 12.0) - 1.0
    stage = df["stage"].to_numpy()
    maturity = df["remaining_maturity_months"].to_numpy()
    revolving = df["revolving"].to_numpy(dtype=bool)

    horizon = np.where(stage == 1, np.minimum(12, maturity), maturity)
    survival = np.ones(len(df))
    ecl = np.zeros(len(df))
    max_months = int(horizon.max())
    for m in range(max_months):
        active = (m < horizon) & (stage < 3)
        if not active.any():
            break
        hazard = _monthly_hazard(pd12, m)
        marginal_pd = survival * hazard
        # EAD(t): term loans amortise linearly; revolving balances decay slowly.
        frac_term = np.clip(1.0 - (m + 0.5) / np.maximum(maturity, 1), 0, 1)
        frac_rev = np.exp(-0.012 * (m + 0.5))
        ead_t = ead0 * np.where(revolving, frac_rev, frac_term)
        discount = (1.0 + eir_m) ** (-(m + 0.5))
        ecl += np.where(active, marginal_pd * lgd * ead_t * discount, 0.0)
        survival = survival * np.where(active, 1.0 - hazard, 1.0)

    # Stage 3: already defaulted. ECL = LGD x EAD discounted over recovery lag.
    stage3 = stage == 3
    ecl = np.where(stage3,
                   lgd * ead0 * (1.0 + eir_m) ** (-recovery_lag_months),
                   ecl)
    return ecl


# --- Roll-rate / transition matrix -------------------------------------------
STATES = ["Current", "1-29 DPD", "30-59 DPD", "60-89 DPD", "90+ / Default", "Closed"]
# Illustrative monthly transition matrix (rows sum to 1). In production this
# is estimated from observed account-month transitions, by segment.
BASE_TRANSITION = np.array([
    [0.978, 0.015, 0.002, 0.0005, 0.0005, 0.004],
    [0.450, 0.330, 0.130, 0.040, 0.030, 0.020],
    [0.180, 0.220, 0.300, 0.180, 0.100, 0.020],
    [0.070, 0.100, 0.180, 0.320, 0.310, 0.020],
    [0.010, 0.010, 0.020, 0.030, 0.900, 0.030],
    [0.000, 0.000, 0.000, 0.000, 0.000, 1.000],
])


def dpd_state(dpd: np.ndarray) -> np.ndarray:
    return np.select([dpd == 0, dpd < 30, dpd < 60, dpd < 90],
                     [0, 1, 2, 3], default=4)


def cumulative_default_prob(months: int, transition: np.ndarray = BASE_TRANSITION) -> np.ndarray:
    """Probability of ever hitting 90+/Default within `months`, by start state.

    Default is made absorbing for the hitting-probability calculation.
    """
    p = transition.copy()
    p[4] = [0, 0, 0, 0, 1, 0]
    dist = np.eye(len(STATES))
    for _ in range(months):
        dist = dist @ p
    return dist[:, 4]


def ecl_roll_rate(df: pd.DataFrame, lgd_add: float = 0.0) -> np.ndarray:
    stage = df["stage"].to_numpy()
    maturity = df["remaining_maturity_months"].to_numpy()
    horizon = np.where(stage == 1, np.minimum(12, maturity), maturity)
    states = dpd_state(df["dpd"].to_numpy())
    # Pre-compute cumulative default prob for each distinct horizon.
    cum_by_horizon = {h: cumulative_default_prob(int(h)) for h in np.unique(horizon)}
    pd_horizon = np.array([cum_by_horizon[h][s] for h, s in zip(horizon, states)])
    pd_horizon = np.where(stage == 3, 1.0, pd_horizon)
    lgd = np.clip(df["lgd"].to_numpy() + lgd_add, 0, 1)
    # Average EAD over life approx 65% of current for amortising book,
    # discounted at a portfolio-average factor. Deliberately cruder than DCF:
    # that crudeness is part of the method comparison.
    avg_ead = df["ead"].to_numpy() * np.where(df["revolving"].to_numpy(dtype=bool), 0.9, 0.65)
    discount = (1.0 + df["eir"].to_numpy()) ** (-np.minimum(horizon, 36) / 24.0)
    return pd_horizon * lgd * avg_ead * discount


def ecl_scenario_weighted(df: pd.DataFrame, scenarios: dict = SCENARIOS,
                          pd_mult_extra: float = 1.0, lgd_add_extra: float = 0.0,
                          discount_add: float = 0.0) -> tuple[np.ndarray, dict]:
    """Probability-weighted ECL across macro scenarios (IFRS 9 requirement
    to reflect a range of possible outcomes, not a single forecast)."""
    total_weight = sum(s["weight"] for s in scenarios.values())
    assert abs(total_weight - 1.0) < 1e-9, "scenario weights must sum to 1"
    ecl = np.zeros(len(df))
    by_scenario = {}
    for name, s in scenarios.items():
        e = ecl_dcf(df, pd_mult=s["pd_mult"] * pd_mult_extra,
                    lgd_add=s["lgd_add"] + lgd_add_extra,
                    discount_add=discount_add)
        by_scenario[name] = e
        ecl += s["weight"] * e
    return ecl, by_scenario


def single_loan_ecl(pd_12m: float, lgd: float, ead: float, stage: int,
                    remaining_months: int = 36, eir: float = 0.10,
                    revolving: bool = False) -> dict:
    """Score one loan under all methods (used by the API and dashboard)."""
    df = pd.DataFrame([{
        "pd_current_12m": pd_12m, "lgd": lgd, "ead": ead, "stage": stage,
        "remaining_maturity_months": remaining_months, "eir": eir,
        "dpd": 95 if stage == 3 else 0,  # Stage 2 here = SICR, not delinquency
        "revolving": revolving,
    }])
    scenario, _ = ecl_scenario_weighted(df)
    return {
        "simplified": float(ecl_simplified(df)[0]),
        "dcf": float(ecl_dcf(df)[0]),
        "roll_rate": float(ecl_roll_rate(df)[0]),
        "scenario_weighted": float(scenario[0]),
    }
