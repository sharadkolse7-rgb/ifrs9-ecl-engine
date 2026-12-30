"""PD term structure: the two lifetime-PD curves this engine uses.

A 12-month PD alone does not define lifetime ECL. Something must say how
default risk is spread over the remaining life, and this engine currently
answers that question two different ways:

1. Constant hazard (`constant_hazard_lifetime_pd`): the conditional annual
   PD is the same every year, so cumulative PD over ``y`` years is
   ``1 - (1 - pd_12m) ** y``. Used for the SICR staging test, the
   simplified ECL method and the SQL staging layer, which all need a
   closed form that reconciles exactly across Python and SQL.
2. Shaped hazard (`monthly_hazard`, `pd_term_structure`): the conditional
   annual PD is scaled by a seasoning shape (peak in year 2, decaying
   afterwards) and converted to a monthly hazard. Used by the DCF and
   scenario-weighted ECL methods, where the *timing* of default matters
   because EAD amortises and cash flows are discounted.

Definitions used throughout (month ``t``, starting at 1):

- conditional (hazard) PD: probability of default in month ``t`` given
  survival to the start of month ``t``;
- marginal PD: probability of default in month ``t`` seen from today,
  ``survival(t-1) x hazard(t)`` -- this is what ECL sums over;
- cumulative PD: probability of default at any point up to month ``t``,
  the running sum of marginal PDs, ``1 - survival(t)``.

The shape factors are illustrative assumptions for synthetic data, not
estimates from observed defaults. See ``docs/pd_term_structure.md`` for
the comparison of the two curves, the quantified effect of using
different curves for staging and measurement, and what a production
engine should do instead (one estimated curve for both).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# Conditional annual PD in year y (1-based) is pd_12m * SHAPE_FACTORS[y-1],
# capped at ANNUAL_PD_CAP. Years beyond the table reuse the last factor, so
# the conditional PD is flat from year 6 onwards.
SHAPE_FACTORS = (1.00, 1.15, 1.05, 0.92, 0.82, 0.75)
ANNUAL_PD_CAP = 0.95


def constant_hazard_lifetime_pd(pd_12m: np.ndarray,
                                years: np.ndarray) -> np.ndarray:
    """Cumulative PD over horizon assuming constant annual conditional PD."""
    pd_12m = np.clip(np.asarray(pd_12m, dtype=float), 0, 0.999)
    return 1.0 - (1.0 - pd_12m) ** np.asarray(years, dtype=float)


def shape_factor(month_index: int) -> float:
    """Seasoning shape factor for a 0-based month index."""
    if month_index < 0:
        raise ValueError("month_index must be >= 0")
    return SHAPE_FACTORS[min(month_index // 12, len(SHAPE_FACTORS) - 1)]


def monthly_hazard(pd_12m: np.ndarray, month_index: int) -> np.ndarray:
    """Conditional monthly default hazard with a mild term-structure shape.

    Hazard rises into year 2 (seasoning peak) then decays. Shape factors are
    illustrative; a production engine would estimate them from vintage data.

    The annualised hazard ``pd_12m * shape`` is capped at ``ANNUAL_PD_CAP``,
    so for very high PDs the implied first-year cumulative PD is below
    ``pd_12m`` itself (0.95 at most). Callers clip ``pd_12m`` to 0.999.
    """
    annual = np.clip(np.asarray(pd_12m, dtype=float) * shape_factor(month_index),
                     0, ANNUAL_PD_CAP)
    return 1.0 - (1.0 - annual) ** (1.0 / 12.0)


def pd_term_structure(pd_12m: float, months: int) -> pd.DataFrame:
    """Month-by-month shaped-hazard curve for one loan.

    Returns one row per month with the shape factor, conditional monthly
    hazard, survival at the start of the month, marginal PD, cumulative PD
    and survival at the end of the month. Marginal PDs sum to the final
    cumulative PD, and cumulative PD + survival = 1 in every row.
    """
    if not 0.0 <= pd_12m <= 1.0:
        raise ValueError("pd_12m must be between 0 and 1")
    if months < 0:
        raise ValueError("months must be >= 0")
    rows = []
    survival = 1.0
    cumulative = 0.0
    for m in range(months):
        hazard = float(monthly_hazard(np.array([pd_12m]), m)[0])
        marginal = survival * hazard
        cumulative += marginal
        rows.append({
            "month": m + 1,
            "shape_factor": shape_factor(m),
            "conditional_monthly_pd": hazard,
            "survival_start": survival,
            "marginal_pd": marginal,
            "cumulative_pd": cumulative,
            "survival_end": survival * (1.0 - hazard),
        })
        survival *= 1.0 - hazard
    return pd.DataFrame(rows, columns=[
        "month", "shape_factor", "conditional_monthly_pd", "survival_start",
        "marginal_pd", "cumulative_pd", "survival_end",
    ])


def cumulative_pd_shaped(pd_12m: np.ndarray,
                         months: np.ndarray) -> np.ndarray:
    """Shaped-hazard cumulative PD at each loan's horizon (vectorised).

    Equivalent to the final ``cumulative_pd`` of ``pd_term_structure`` for
    each loan, without building a DataFrame per loan.
    """
    pd_12m = np.clip(np.asarray(pd_12m, dtype=float), 0, 0.999)
    months = np.asarray(months, dtype=int)
    if (months < 0).any():
        raise ValueError("months must be >= 0")
    survival = np.ones(len(pd_12m))
    cumulative = np.zeros(len(pd_12m))
    for m in range(int(months.max()) if len(months) else 0):
        active = m < months
        hazard = monthly_hazard(pd_12m, m)
        cumulative += np.where(active, survival * hazard, 0.0)
        survival = np.where(active, survival * (1.0 - hazard), survival)
    return cumulative
