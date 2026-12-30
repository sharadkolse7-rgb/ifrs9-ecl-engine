# PD term structure

How a 12-month PD becomes a lifetime PD in this engine, why two different
curves are used, how far apart they actually are, and what a production
engine should do instead. Code: `src/ecl_engine/term_structure.py`.
Tests: `tests/test_pd_term_structure.py` (including a guard that the
numbers in this document still match the code).

> **Data honesty:** the portfolio is synthetic and the shape factors below
> are illustrative assumptions, not estimates from observed defaults.
> Nothing here is calibrated to a real book.

## Definitions

For month `t` (starting at 1), with survival meaning "not yet defaulted":

- **Conditional (hazard) PD** — probability of default in month `t` given
  survival to the start of month `t`.
- **Marginal PD** — probability of default in month `t` seen from today:
  `survival(t-1) x hazard(t)`. This is the term ECL sums over, because
  each month's loss is weighted by the chance default happens that month.
- **Cumulative PD** — probability of default at any point up to month
  `t`: the running sum of marginal PDs, equal to `1 - survival(t)`.

Confusing marginal with conditional PD double-counts survival and
overstates lifetime ECL; the tests pin `sum(marginal) = cumulative` and
`cumulative + survival = 1` for every month.

## The two curves in this engine

### 1. Constant hazard — staging, simplified method, SQL

Conditional annual PD is the same every year:

```
lifetime PD(y years) = 1 - (1 - pd_12m) ** y
```

Used for the quantitative SICR test (`staging.lifetime_pd`), Method 1
(simplified PD x LGD x EAD) and `sql/01_staging.sql`. Its virtue is not
realism, it is auditability: a closed form that reconciles exactly
between Python and SQL, loan for loan.

### 2. Shaped hazard — DCF and scenario-weighted methods

Conditional annual PD in year `y` is `pd_12m x shape[y]`, capped at
0.95, converted to a monthly hazard `1 - (1 - annual) ** (1/12)`:

| Year | 1 | 2 | 3 | 4 | 5 | 6+ |
|---|---:|---:|---:|---:|---:|---:|
| Shape factor | 1.00 | 1.15 | 1.05 | 0.92 | 0.82 | 0.75 |

The shape says default risk seasons: it peaks in year 2, then decays as
survivors are selected. Years beyond 6 reuse 0.75, so conditional PD is
flat from year 6. Measurement needs this curve (or something like it)
because *timing* matters there: EAD amortises and losses are discounted
at EIR, so a default in month 13 costs more than the same default in
month 60. At `pd_12m = 3%` the largest single marginal PD is in month
13, not month 1 — the 15% hazard jump outweighs one year of survival
decay.

A third curve exists implicitly: the roll-rate method's cumulative
default probability from DPD transition-matrix powers. It is not a PD
term structure — it is state-dependent (a 60-89 DPD loan and a current
loan with the same PD get different curves) and backward-looking — so it
is kept as a challenger, not blended into the PD curve.

## How far apart are the two curves?

Cumulative PD at `pd_12m = 3%`:

| Horizon | Shaped | Constant | Difference |
|---|---:|---:|---:|
| 1 year | 3.00% | 3.00% | 0.00pp |
| 2 years | 6.35% | 5.91% | +0.44pp |
| 3 years | 9.30% | 8.73% | +0.56pp |
| 5 years | 13.97% | 14.13% | -0.16pp |
| 10 years | 23.22% | 26.26% | -3.04pp |

Both reproduce the input PD at 1 year by construction. The shaped curve
sits above constant at 2-3 years (seasoning peak), crosses near year 5,
and falls materially below by year 10 because the shape decays to 0.75
and stays there while constant hazard never decays. The same ordering
holds at PD levels from 1% to 30% (tested). Inside this book the gap is
bounded: remaining maturity is at most 71 months, so the 10-year
divergence is out of scope here but would matter for mortgage-length
books.

## Does using two curves change staging?

A validator would flag staging on one curve and measuring on another, so
the effect is quantified rather than waved away. On the default
40,000-loan synthetic portfolio (seed 42), replacing the constant-hazard
lifetime PD with the shaped curve on *both* sides of the SICR test
(origination and current) moves quantitative SICR from 3,393 to 3,385
loans: 12 loans flip the quantitative test (10 only under constant, 2
only under shaped) and 11 loans change final stage after DPD/qualitative
triggers. Mean lifetime PD at remaining maturity is 0.30pp higher under
the shaped curve. Small here — because both sides of the ratio move
together and horizons are short — but it is a real inconsistency, not a
rounding difference.

## Recommendation

- **In this repo:** keep both curves, now defined in one module with the
  difference measured. Switching staging to the shaped curve would break
  the exact Python/SQL reconciliation that the SQL layer exists to prove,
  for an 11-loan stage change on synthetic data.
- **In production:** use one estimated term structure for both SICR and
  ECL measurement. Estimate conditional PD by months-on-book, segment
  and vintage from observed defaults (with cure and prepayment as
  competing exits, which this engine does not model — survival here only
  exits by default), validate marginal PD against realised defaults by
  horizon, and let macro scenarios shift the whole curve through a
  satellite model rather than scaling `pd_12m` before the shape is
  applied. Note the current interaction: scenario multipliers scale
  `pd_12m` first, so the 0.95 annual cap binds sooner in the downside
  scenario for high-PD loans — at `pd_12m` above 0.95 the first-year
  cumulative PD is the cap, not the input PD. That cap is pinned by a
  test so it stays a stated choice, not a surprise.

## Limitations

- Shape factors are assumed, identical for every segment; cards and auto
  loans do not season the same way in reality.
- No competing risks (prepayment, closure, cure), no PD mean reversion
  or rating-migration dynamics, flat conditional PD from year 6.
- The curve is anchored on a single 12-month PD; it cannot express a
  borrower whose near-term and long-term risk move in opposite
  directions.
