# Data dictionary, staging and ECL assumptions

This document describes every column produced by
`src/ecl_engine/data_generation.py`, the columns added by staging
(`src/ecl_engine/staging.py`) and ECL measurement
(`src/ecl_engine/methods.py`, wired together in
`src/ecl_engine/pipeline.py`), and the assumptions a reviewer should
challenge. It is kept honest by `tests/test_data_dictionary.py`, which
fails if the generator, staging or measurement steps produce a column
that is not documented here, or if the documented segment parameters
drift away from the code.

> **Data honesty:** every record is synthetic, generated in this repo
> with a fixed seed (default 40,000 loans, reporting date 2025-06-30).
> No real customer, bank, bureau, AECB, SIMAH or employer data is used.
> Segment PD/LGD/EIR/CCF parameters are illustrative assumptions chosen
> to create realistic ordering (cards riskier than auto, SME lumpier
> than salaried personal loans), not estimates from any real portfolio.
> Amounts are in unspecified currency units; they are not claimed to be
> AED, SAR or INR amounts from any real book. Nothing here should be
> used for real provisioning.

## Column roles

Each column has exactly one role:

- **Key / segment** - identifiers and portfolio cuts for aggregation.
  Never a risk input by itself; segment enters only through the
  illustrative parameters below.
- **Exposure input** - balance, limit and conversion inputs to EAD.
- **Risk input** - PD, LGD, EIR and delinquency/qualitative flags that
  staging and ECL measurement are allowed to consume.
- **Derived (staging)** - computed by `assign_stage`; the audit trail
  for why a loan sits in its stage.
- **Derived (ECL)** - computed by the four measurement methods. These
  are outputs, never inputs to another method (the scenario-weighted
  method recomputes DCF per scenario rather than reading `ecl_dcf`).

## Segment parameters (illustrative)

From `SEGMENTS` in `data_generation.py`. `share` is the portfolio mix;
`pd` is the base 12-month PD at origination before borrower
heterogeneity; `lgd` and `eir` are distribution means; `ccf` is the
credit conversion factor on undrawn limits; `balance` is the centre of
the drawn-balance distribution.

| Segment | share | pd | lgd | eir | ccf | revolving | balance |
|---|---:|---:|---:|---:|---:|---|---:|
| Salaried personal | 0.34 | 0.018 | 0.62 | 0.11 | 0.00 | False | 18000 |
| Self-employed personal | 0.18 | 0.032 | 0.68 | 0.14 | 0.00 | False | 24000 |
| SME term | 0.16 | 0.028 | 0.45 | 0.09 | 0.35 | False | 120000 |
| Credit card | 0.22 | 0.045 | 0.78 | 0.24 | 0.55 | True | 6000 |
| Auto | 0.10 | 0.012 | 0.32 | 0.07 | 0.00 | False | 35000 |

## Generated columns

| Column | Type | Role | Definition and generation | Range / values |
|---|---|---|---|---|
| `loan_id` | int | Key / segment | Sequential synthetic identifier. Not a real account or customer ID. | 1 to n |
| `segment` | string | Key / segment | Synthetic product segment, drawn with the shares above. It sets the PD/LGD/EIR/CCF/balance parameters; there is no borrower-level collateral, income or bureau information behind it. | The five segments in the table above |
| `vintage` | int | Key / segment | Origination year, drawn with probabilities 14/20/24/26/16% for 2021-2025. Used for vintage ECL and loss-curve cuts; origination risk does not vary by vintage in the generator (see assumptions). | 2021 to 2025 |
| `origination_date` | string (`YYYY-MM-DD`) | Key / segment | Random month/day (day capped at 28) in the vintage year, clipped at the reporting date. A real book would also carry disbursement and first-payment dates; only origination is simulated. | 2021-01-01 to 2025-06-30 |
| `months_on_book` | int | Key / segment | Whole months from origination to the 2025-06-30 reporting date, floored at 1. Day-of-month is ignored, so seasoning is approximate. | 1 to 53 in the default run |
| `remaining_maturity_months` | int | Risk input | Original term (24/36/48/60/72 months) minus months on book, clipped to 3-72. Credit cards instead get a behavioural life of 24-60 months, because revolving facilities have no contractual maturity; that behavioural-life assumption drives lifetime ECL for cards and should be challenged. | 3 to 71 in the default run |
| `drawn_balance` | float | Exposure input | Segment balance centre times a lognormal factor (sigma 0.55); term loans are then scaled down by amortisation progress. No repayment schedule, prepayment or arrears capitalisation is simulated, so this is a snapshot balance, not a cash-flow schedule. | Positive; about 632 to 1,337,508 in the default run (SME tail) |
| `undrawn_limit` | float | Exposure input | For segments with `ccf > 0`, 20-160% of drawn balance; otherwise 0. Limit setting is not modelled - there is no link between borrower risk and limit size, which a real CCF study would need. | 0, or positive for SME term and credit card |
| `ccf` | float | Exposure input | Fixed credit conversion factor per segment (SME 0.35, card 0.55, else 0). One constant per segment: no variation by utilisation, delinquency or time-to-default, which understates drawdown-before-default behaviour. | 0.00, 0.35 or 0.55 |
| `ead` | float | Exposure input | Exposure at default: `drawn_balance + ccf x undrawn_limit`, at the reporting date. Future amortisation/decay of EAD over the ECL horizon is applied inside the DCF method, not stored here. | At least `drawn_balance` |
| `eir` | float | Risk input | Effective interest rate: segment mean plus Gaussian noise (sd 0.015), clipped. Used only as the IFRS 9 discount rate; fees, funding costs and rate resets are not simulated. | 0.03 to 0.32 |
| `pd_orig_12m` | float | Risk input | 12-month PD at origination: segment base PD times lognormal borrower heterogeneity (median 1, sigma 0.55), clipped. This is the SICR comparator. In reality it would be the PD estimated at origination under the origination model vintage, not a re-estimate; the simulation cannot show model-change effects on SICR. | 0.001 to 0.35 |
| `pd_current_12m` | float | Risk input | Current 12-month PD: `pd_orig_12m` times a lognormal migration factor (median about 0.90), with an 8% deteriorated tail multiplied by 2-5x, clipped. Migration is independent of segment, vintage and macro conditions - there is no satellite model behind it. | 0.0005 to 0.85 |
| `lgd` | float | Risk input | Loss given default: beta-distributed around the segment mean (concentration 18), with +5pp mean shift for 90+ DPD loans. A static loan-level estimate: no collateral value, haircut, recovery timing (beyond the Stage 3 lag in the DCF method) or downturn adjustment. Auto/SME LGDs embed collateral only through the lower segment mean. | 0 to 1 (about 0.05 to 0.99 in the default run) |
| `dpd` | int | Risk input | Days past due at the reporting date, drawn from bands (1-29 / 30-59 / 60-89 / 90-239) with probability rising in `pd_current_12m`. It is a snapshot, not a payment history: cure, roll and probation behaviour cannot be derived from it. The DPD-PD correlation is imposed by construction, so backstop-vs-quantitative trigger overlap is partly an artefact. | 0 to 239 |
| `forbearance_flag` | bool | Risk input | Random 1.2% of loans with `dpd < 90`. A qualitative Stage 2 trigger. Real forbearance follows a governed modification process with probation; here it is an independent coin flip, uncorrelated with PD migration. | True / False (about 1.2% True) |
| `watchlist_flag` | bool | Risk input | Random 3% of loans with `pd_current_12m > 0.05`. A qualitative Stage 2 trigger, standing in for early-warning indicators that are not simulated individually. | True / False (about 0.7% True) |
| `revolving` | bool | Risk input | True only for credit card. Switches EAD decay in the DCF method from linear amortisation to slow exponential decay, and the roll-rate average-EAD factor from 0.65 to 0.90. | True / False |

## Staging columns (derived)

Staging rule (`assign_stage`, defaults `sicr_ratio=2.0`,
`sicr_abs_pp=0.01`):

- **Stage 3** (credit-impaired): `dpd >= 90`. No other credit-impaired
  indicators (unlikely-to-pay, distressed restructuring, bankruptcy)
  are simulated.
- **Stage 2** (SICR since origination), any of: quantitative SICR -
  lifetime PD now at least 2.0x lifetime PD at origination over the
  same remaining horizon **and** at least 1pp higher in absolute terms
  (the absolute floor stops tiny PDs doubling into Stage 2); the
  30 DPD backstop; or a qualitative trigger (`forbearance_flag` or
  `watchlist_flag`).
- **Stage 1**: everything else.

| Column | Type | Role | Definition | Range / values |
|---|---|---|---|---|
| `lifetime_pd_orig` | float | Derived (staging) | Cumulative PD over the remaining maturity at origination PD: `1 - (1 - pd_orig_12m) ^ years`, i.e. constant annual conditional PD. The same remaining horizon is used for both sides of the SICR comparison, as IFRS 9 requires comparing like with like. | 0 to 1 |
| `lifetime_pd_current` | float | Derived (staging) | Same construction at `pd_current_12m`. Note this uses a flat term structure, while the DCF ECL method uses a seasoned hazard shape - staging and measurement PD curves are deliberately not identical, and the gap is a modelling choice to defend. | 0 to 1 |
| `sicr_ratio_observed` | float | Derived (staging) | `lifetime_pd_current / lifetime_pd_orig` (floored denominator). Values below 1 mean credit quality improved since origination; the median loan improves slightly because the migration factor is centred below 1. | Positive; about 0.14 to 24.0 in the default run |
| `stage` | int | Derived (staging) | 1, 2 or 3 per the rule above. Determines the ECL horizon in every method: Stage 1 = 12-month, Stage 2 = lifetime, Stage 3 = credit-impaired (PD 100%). Default run: about 84.7% / 13.7% / 1.6% of loans. | 1, 2, 3 |
| `stage_trigger` | string | Derived (staging) | Single attributed reason, by precedence: 90+ DPD, then 30 DPD backstop, then quantitative SICR, then qualitative, else `No SICR`. **Attribution is not incidence:** a loan meeting both the backstop and quantitative SICR is counted only under the backstop, so trigger counts understate how often each test fires. | `90+ DPD credit-impaired`, `30 DPD backstop`, `Quantitative SICR (lifetime PD)`, `Qualitative (forbearance/watchlist)`, `No SICR` |

Cure/probation is documented, not simulated: a loan leaving Stage 3 or
forbearance would normally serve a probation period (commonly 3-12
months of clean payments) in Stage 2 before returning to Stage 1. This
snapshot engine has no payment history, so it cannot apply probation;
stage is a point-in-time assessment only.

## ECL columns (derived)

Four methods are implemented so they can be compared before one is
recommended; the pipeline recommends the scenario-weighted DCF.
Scenario parameters (`SCENARIOS`): upside weight 0.20 (PD x0.80,
LGD -3pp), base 0.50 (x1.00, 0pp), downside 0.30 (PD x1.45, LGD +6pp).
Weights are asserted to sum to 1.

| Column | Type | Role | Definition |
|---|---|---|---|
| `ecl_simplified` | float | Derived (ECL) | PD x LGD x EAD with horizon PD (12-month for Stage 1, lifetime for Stage 2, 100% for Stage 3). No discounting and no amortisation, so it overstates lifetime ECL on an amortising book - that overstatement is part of the comparison, and a test pins the direction. |
| `ecl_dcf` | float | Derived (ECL) | Monthly marginal-PD x LGD x EAD(t), discounted at loan-level EIR mid-month. Hazard has a seasoning shape (year factors 1.00 / 1.15 / 1.05 / 0.92 / 0.82 / 0.75, peak in year 2 - illustrative, not estimated from vintage data). Term EAD amortises linearly, revolving EAD decays exponentially. Stage 3: LGD x EAD discounted over a 12-month recovery lag. |
| `ecl_roll_rate` | float | Derived (ECL) | Cumulative probability of ever hitting 90+/default from the loan's DPD state under an illustrative monthly transition matrix (Current / 1-29 / 30-59 / 60-89 / 90+ / Closed), times LGD times an average-EAD approximation (65% of current EAD term, 90% revolving) with a coarse discount factor. Deliberately cruder than DCF and blind to PD - it prices delinquency state only, which is why it diverges for current-but-deteriorated loans. The matrix is not estimated from observed transitions. |
| `ecl_scenario` | float | Derived (ECL) | Probability-weighted DCF ECL across the three macro scenarios - the recommended method, because IFRS 9 requires reflecting a range of possible outcomes, not a single forecast. Scenario shocks are PD/LGD multipliers, not a satellite model linking GDP, unemployment or rates to PD and LGD. |
| `ecl_scenario_upside` | float | Derived (ECL) | DCF ECL under the upside scenario alone (before weighting). |
| `ecl_scenario_base` | float | Derived (ECL) | DCF ECL under the base scenario alone; equals `ecl_dcf` by construction, which is a useful reconciliation check. |
| `ecl_scenario_downside` | float | Derived (ECL) | DCF ECL under the downside scenario alone (before weighting). |

## Assumptions and limitations a reviewer should challenge

1. **Snapshot, not history.** One reporting date, no payment history.
   Cure/probation, stage migration over time, and PD model
   re-estimation effects on SICR cannot be shown.
2. **SICR thresholds are policy choices, not IFRS 9 constants.** The
   2.0x ratio plus 1pp absolute floor, the 30 DPD backstop and the
   qualitative triggers are one defensible calibration; the pipeline
   sensitivities include restaging at 1.5x so the ECL cost of the
   choice is visible. A real policy would also consider remaining
   maturity and low-credit-risk exemptions, neither simulated.
3. **Trigger attribution masks overlap** (see `stage_trigger`): counts
   by trigger are a precedence waterfall, not independent hit rates.
4. **Flat staging PD curve vs seasoned measurement curve.**
   `lifetime_pd_*` assumes constant conditional PD; the DCF hazard
   peaks in year 2. Both shapes are illustrative.
5. **Static LGD.** No collateral revaluation, haircuts, recovery
   cash-flow timing beyond the Stage 3 lag, or downturn LGD. The +5pp
   shift at 90+ DPD is the only state dependence.
6. **Constant CCF per segment.** No drawdown-before-default dynamics;
   undrawn limits are independent of borrower risk.
7. **Behavioural life for cards (24-60 months)** is drawn at random per
   loan, not estimated from account behaviour; it is a first-order
   driver of card lifetime ECL.
8. **Scenario multipliers, not a satellite model.** Weights
   (20/50/30) and shocks are asserted, not derived from macro
   forecasts; staging is not re-run per scenario (scenarios shock
   measurement PD/LGD only, stage allocation stays at base).
9. **Illustrative transition matrix.** Roll-rate ECL demonstrates the
   method; rows are not estimated from account-month transitions and
   do not vary by segment.
10. **No overlays or special cases.** No post-model adjustments /
    management overlays, collective assessment for low-default
    portfolios, POCI assets, or write-off policy. Backtest outcomes in
    the pipeline are simulated from perturbed true PD, so calibration
    results demonstrate the method, not real model performance.

## Mapping to a real UAE/Saudi book (caveats)

In production, `pd_orig_12m` and `pd_current_12m` would come from
governed rating models fed by internal data plus AECB (UAE) or SIMAH
(Saudi) bureau attributes; `dpd`, `forbearance_flag` and
`watchlist_flag` from collections and early-warning systems with full
payment history (enabling cure/probation); `lgd` from workout/recovery
data with collateral valuations; `ccf` from limit-utilisation studies;
and scenario weights/shocks from the bank's macro forecasting process
under its IFRS 9 policy and local central-bank guidance. None of that
data is used or claimed here: this repo demonstrates staging logic,
measurement methods and their comparison on synthetic data only.
