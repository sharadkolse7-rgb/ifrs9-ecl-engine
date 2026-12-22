"""Synthetic loan portfolio generation.

Every record is simulated. Segment parameters are illustrative assumptions
chosen to create realistic ordering (cards riskier than auto, SME lumpier
than salaried personal loans), not estimates from any real portfolio.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

REPORTING_DATE = pd.Timestamp("2025-06-30")

SEGMENTS = {
    # share, base 12m PD at origination, LGD mean, EIR mean, CCF, revolving
    "Salaried personal": dict(share=0.34, pd=0.018, lgd=0.62, eir=0.11, ccf=0.0, revolving=False, balance=18000),
    "Self-employed personal": dict(share=0.18, pd=0.032, lgd=0.68, eir=0.14, ccf=0.0, revolving=False, balance=24000),
    "SME term": dict(share=0.16, pd=0.028, lgd=0.45, eir=0.09, ccf=0.35, revolving=False, balance=120000),
    "Credit card": dict(share=0.22, pd=0.045, lgd=0.78, eir=0.24, ccf=0.55, revolving=True, balance=6000),
    "Auto": dict(share=0.10, pd=0.012, lgd=0.32, eir=0.07, ccf=0.0, revolving=False, balance=35000),
}


def _beta(rng, mean, concentration, size):
    mean = np.clip(mean, 0.02, 0.95)
    return rng.beta(mean * concentration, (1 - mean) * concentration, size)


def generate_portfolio(n: int = 40000, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    names = list(SEGMENTS)
    shares = np.array([SEGMENTS[s]["share"] for s in names])
    shares = shares / shares.sum()
    segment = rng.choice(names, size=n, p=shares)
    seg = pd.Series(segment).map(SEGMENTS)

    vintage_year = rng.choice([2021, 2022, 2023, 2024, 2025], size=n,
                               p=[0.14, 0.20, 0.24, 0.26, 0.16])
    origination = pd.to_datetime(pd.DataFrame({
        "year": vintage_year,
        "month": rng.integers(1, 13, n),
        "day": rng.integers(1, 29, n),
    }))
    origination = origination.clip(upper=REPORTING_DATE)
    months_on_book = ((REPORTING_DATE.year - origination.dt.year) * 12
                      + REPORTING_DATE.month - origination.dt.month).clip(lower=1)
    original_term = rng.choice([24, 36, 48, 60, 72], size=n, p=[0.15, 0.3, 0.3, 0.17, 0.08])
    remaining = np.clip(original_term - months_on_book, 3, 72)
    # Revolving cards have behavioural life, not contractual maturity.
    remaining = np.where(segment == "Credit card", rng.integers(24, 61, n), remaining)

    base_pd = np.array([s["pd"] for s in seg])
    # Borrower heterogeneity at origination (lognormal, median 1).
    borrower_risk = rng.lognormal(mean=0.0, sigma=0.55, size=n)
    pd_orig_12m = np.clip(base_pd * borrower_risk, 0.001, 0.35)

    # Credit migration since origination: most stable, a tail deteriorates.
    migration = rng.lognormal(mean=-0.10, sigma=0.45, size=n)
    deteriorated = rng.random(n) < 0.08
    migration = np.where(deteriorated, migration * rng.uniform(2.0, 5.0, n), migration)
    pd_current_12m = np.clip(pd_orig_12m * migration, 0.0005, 0.85)

    # DPD correlated with current PD: worse borrowers miss payments.
    dpd_latent = rng.normal(0, 1, n) + 2.2 * np.log10(pd_current_12m / 0.02 + 1)
    dpd = np.zeros(n, dtype=int)
    dpd = np.where(dpd_latent > 1.85, rng.integers(1, 30, n), dpd)
    dpd = np.where(dpd_latent > 2.50, rng.integers(30, 60, n), dpd)
    dpd = np.where(dpd_latent > 2.90, rng.integers(60, 90, n), dpd)
    dpd = np.where(dpd_latent > 3.30, rng.integers(90, 240, n), dpd)

    lgd_mean = np.array([s["lgd"] for s in seg])
    lgd = _beta(rng, lgd_mean + np.where(dpd >= 90, 0.05, 0.0), 18, n)
    eir = np.clip(np.array([s["eir"] for s in seg]) + rng.normal(0, 0.015, n), 0.03, 0.32)

    drawn = np.array([s["balance"] for s in seg]) * rng.lognormal(0, 0.55, n)
    # Amortisation: older term loans have lower drawn balances.
    amort = np.clip(remaining / original_term, 0.15, 1.0)
    drawn = np.where(segment == "Credit card", drawn, drawn * (0.35 + 0.65 * amort))
    ccf = np.array([s["ccf"] for s in seg], dtype=float)
    undrawn = np.where(ccf > 0, drawn * rng.uniform(0.2, 1.6, n), 0.0)
    ead = drawn + ccf * undrawn

    forbearance = (rng.random(n) < 0.012) & (dpd < 90)
    watchlist = (rng.random(n) < 0.03) & (pd_current_12m > 0.05)

    df = pd.DataFrame({
        "loan_id": np.arange(1, n + 1),
        "segment": segment,
        "vintage": vintage_year,
        "origination_date": origination.dt.date.astype(str),
        "months_on_book": months_on_book.astype(int),
        "remaining_maturity_months": remaining.astype(int),
        "drawn_balance": drawn.round(2),
        "undrawn_limit": undrawn.round(2),
        "ccf": ccf,
        "ead": ead.round(2),
        "eir": eir.round(4),
        "pd_orig_12m": pd_orig_12m.round(5),
        "pd_current_12m": pd_current_12m.round(5),
        "lgd": lgd.round(4),
        "dpd": dpd,
        "forbearance_flag": forbearance,
        "watchlist_flag": watchlist,
        "revolving": np.array([s["revolving"] for s in seg]),
    })
    return df
