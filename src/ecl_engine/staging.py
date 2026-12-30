"""IFRS 9 staging: SICR assessment with quantitative and backstop triggers."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .term_structure import constant_hazard_lifetime_pd

# Staging uses the constant-hazard curve (closed form, reconciles to SQL).
# The DCF measurement methods use the shaped curve instead; see
# docs/pd_term_structure.md for the comparison and quantified difference.
lifetime_pd = constant_hazard_lifetime_pd


def assign_stage(df: pd.DataFrame, sicr_ratio: float = 2.0,
                 sicr_abs_pp: float = 0.01) -> pd.DataFrame:
    """Assign Stage 1/2/3.

    Stage 3: credit-impaired, 90+ DPD.
    Stage 2: significant increase in credit risk (SICR) since origination:
      - lifetime PD at reporting date at least `sicr_ratio` x lifetime PD
        expected at origination for the same remaining horizon, AND at
        least `sicr_abs_pp` absolute increase (avoids flagging tiny PDs), OR
      - 30 DPD backstop, OR forbearance / watchlist qualitative trigger.
    Stage 1: everything else.

    Cure/probation (documented, not simulated as history here): a loan
    leaving Stage 3 or forbearance normally serves a probation period
    (commonly 3-12 months of clean payments) in Stage 2 before returning
    to Stage 1. This snapshot engine has no payment history, so it cannot
    apply probation; the README states this limitation explicitly.
    """
    out = df.copy()
    years = out["remaining_maturity_months"].to_numpy() / 12.0
    lt_orig = lifetime_pd(out["pd_orig_12m"].to_numpy(), years)
    lt_curr = lifetime_pd(out["pd_current_12m"].to_numpy(), years)
    out["lifetime_pd_orig"] = lt_orig
    out["lifetime_pd_current"] = lt_curr
    out["sicr_ratio_observed"] = lt_curr / np.maximum(lt_orig, 1e-9)

    quant_sicr = (out["sicr_ratio_observed"] >= sicr_ratio) & ((lt_curr - lt_orig) >= sicr_abs_pp)
    backstop = out["dpd"] >= 30
    qualitative = out["forbearance_flag"] | out["watchlist_flag"]
    stage = np.where(quant_sicr | backstop | qualitative, 2, 1)
    stage = np.where(out["dpd"] >= 90, 3, stage)
    out["stage"] = stage.astype(int)
    out["stage_trigger"] = np.select(
        [out["dpd"] >= 90, backstop & (out["dpd"] < 90), quant_sicr, qualitative],
        ["90+ DPD credit-impaired", "30 DPD backstop",
         "Quantitative SICR (lifetime PD)", "Qualitative (forbearance/watchlist)"],
        default="No SICR",
    )
    return out
