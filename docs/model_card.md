# Model card: IFRS 9 ECL engine (synthetic)

## Purpose
Demonstrate IFRS 9 staging and expected credit loss measurement end to end:
SICR assessment, Stage 1/2/3 allocation, four ECL methods compared,
macro scenario weighting, sensitivities and backtesting.

## Data
Fully synthetic, generated in `src/ecl_engine/data_generation.py`
(40,000 loans, reporting date 2025-06-30). Segments: salaried personal,
self-employed personal, SME term, credit card, auto. No real customer,
bank, bureau, AECB or SIMAH data. Segment PD/LGD/EIR/CCF parameters are
illustrative assumptions with realistic ordering, not calibrated estimates.

## Key assumptions
- SICR: lifetime PD ratio >= 2.0x vs origination for the same remaining
  horizon AND >= 1pp absolute increase; 30 DPD backstop; forbearance /
  watchlist qualitative triggers; 90+ DPD = Stage 3.
- PD term structure: annual conditional PD with seasoning shape
  (peak in year 2), converted to monthly hazard.
- EAD: drawn + CCF x undrawn; term loans amortise linearly, revolving
  balances decay slowly.
- Discounting at loan-level EIR (IFRS 9 requirement), mid-month.
- Scenarios: upside 20% (PD x0.80, LGD -3pp), base 50%,
  downside 30% (PD x1.45, LGD +6pp).
- Stage 3 recovery lag 12 months.

## Known limitations
- No payment history, so cure/probation periods after Stage 3 or
  forbearance are documented but not simulated.
- No post-model adjustments / management overlays, no collective
  assessment for low-default portfolios, no POCI assets.
- LGD is a static loan-level estimate; no collateral revaluation,
  recovery cash-flow timing beyond the Stage 3 lag, or downturn LGD model.
- Macro scenarios are multipliers, not a satellite model linking GDP /
  unemployment / rates to PD and LGD.
- Transition matrix is illustrative, not estimated from observed
  account-month transitions.
- Backtest outcomes are simulated from perturbed true PD; calibration
  results show the method, not real model performance.

## Validation performed
- Unit tests: staging rules, method monotonicity, scenario ordering,
  transition matrix, SQL staging parity with Python.
- Backtest: predicted vs realised 12-month default rate by PD decile,
  Brier score.
- Sensitivities: PD, LGD, scenario weights, discount rate, SICR threshold.
