# IFRS 9 ECL Engine

**Live demo:** https://ifrs9-ecl-engine-sharad.streamlit.app/

End-to-end IFRS 9 expected credit loss (ECL) portfolio project by
**Sharad Kolse**: synthetic loan portfolio, SICR staging, four ECL
measurement methods compared head-to-head, macro scenario weighting,
sensitivities, backtesting, SQL reporting layer, Streamlit dashboard and
FastAPI service.

> **Data honesty:** every record is synthetic and generated in this repo.
> No real customer, bank, bureau, AECB or SIMAH data is used. Parameters
> are illustrative assumptions with realistic ordering, not calibrated
> estimates from a real book. This is a portfolio demonstration, not a
> provisioning system.

## Business problem

Under IFRS 9 a lender must hold provisions for expected, not incurred,
losses, and the provision jumps when a loan moves from Stage 1
(12-month ECL) to Stage 2 (lifetime ECL). Finance and risk teams must
answer, every reporting date:

1. Which loans have had a significant increase in credit risk (SICR)
   since origination, and why?
2. What is the ECL by stage, segment and vintage, and what coverage
   ratio does that imply?
3. How sensitive is the provision to PD, LGD, scenario weights and the
   SICR threshold itself?
4. Which measurement method is defensible to auditors and validators?

## Recruiter doubt answered

**Doubt:** "The CV mentions IFRS 9. Can this candidate actually build an
ECL engine, or only name the standard?"

**Proof in this repo:** loan-level staging with quantitative SICR
(lifetime PD ratio + absolute floor), 30/90 DPD backstops and qualitative
triggers; marginal-PD term structure with monthly discounting at EIR;
EAD with CCF and amortisation; four methods implemented and compared on
the same portfolio; probability-weighted macro scenarios; sensitivity
and backtest artifacts; SQL staging that reconciles exactly to Python;
tested code and a live-style dashboard.

## Architecture

```mermaid
flowchart LR
    A[Synthetic portfolio<br/>40,000 loans, 5 segments] --> B[Staging<br/>SICR + DPD backstops]
    B --> C1[Method 1<br/>Simplified PD x LGD x EAD]
    B --> C2[Method 2<br/>DCF marginal PD]
    B --> C3[Method 3<br/>Roll-rate transition matrix]
    B --> C4[Method 4<br/>Scenario-weighted DCF]
    C1 --> D[Comparison + sensitivities]
    C2 --> D
    C3 --> D
    C4 --> D
    D --> E[Results artifacts<br/>CSV / JSON / report]
    E --> F[Streamlit dashboard]
    B --> G[SQL reporting layer<br/>DuckDB]
    C4 --> H[FastAPI /ecl]
```

## Portfolio (synthetic, reporting date 2025-06-30)

40,000 loans, total EAD 1,345.9m (currency units). Segments: salaried
personal, self-employed personal, SME term, credit card, auto. Each loan
carries origination and current 12-month PD, LGD, drawn/undrawn balances
with CCF, EIR, DPD, remaining maturity, vintage and forbearance/watchlist
flags.

### Staging result

| Stage | Loans | EAD share | ECL share | Coverage |
|---|---:|---:|---:|---:|
| 1 | 33,885 | 84.6% | 39.2% | 1.15% |
| 2 | 5,468 | 14.0% | 30.7% | 5.46% |
| 3 | 647 | 1.4% | 30.1% | 51.80% |

Stage 2 triggers: quantitative SICR 2,620 loans, 30 DPD backstop 2,275,
qualitative (forbearance/watchlist) 573. SICR rule: lifetime PD at
reporting date at least 2.0x lifetime PD at origination for the same
remaining horizon, plus at least 1pp absolute increase. Cure/probation
after Stage 3 or forbearance is documented in the model card; this
snapshot has no payment history, so probation is not simulated.

## Four methods compared

| Method | ECL | Coverage | vs recommended |
|---|---:|---:|---:|
| 1. Simplified PD x LGD x EAD | 45.35m | 3.37% | +35.8% |
| 2. DCF marginal PD (base scenario) | 30.55m | 2.27% | -8.5% |
| 3. Roll-rate transition matrix | 36.71m | 2.73% | +9.9% |
| **4. Scenario-weighted DCF (recommended)** | **33.40m** | **2.48%** | - |

**Method 1, simplified.** Stage 1: PD12 x LGD x EAD. Stage 2: lifetime
PD x LGD x EAD. Stage 3: LGD x EAD. Fast and auditable, but ignores
discounting, amortisation and PD term structure, so it overstates
lifetime ECL by about a third here. Appropriate for immaterial portfolios,
sanity checks and reconciliation, not as the primary measure for a
material amortising book.

**Method 2, DCF marginal PD.** Monthly buckets:
ECL = sum over months of marginal PD(t) x LGD x EAD(t) discounted at EIR.
EAD(t) amortises for term loans and decays slowly for revolving cards;
Stage 3 uses LGD x EAD discounted over a 12-month recovery lag. This is
the technically correct core calculation. On its own it is a single
(base) scenario, which IFRS 9 does not allow as the final number.

**Method 3, roll-rate / transition matrix.** DPD states
(Current, 1-29, 30-59, 60-89, 90+/Default, Closed) with monthly
transition probabilities; cumulative default probability from matrix
powers over the stage horizon. Strong for collections-driven,
delinquency-managed portfolios and as a challenger, because it needs no
PD model. Weaknesses: segment-blind unless estimated per segment,
backward-looking, and sensitive to the assumed matrix. Here it lands
9.9% above the recommended method, driven by delinquent buckets.

**Method 4, scenario-weighted DCF (recommended for production).**
Method 2 run under upside (20% weight, PD x0.80, LGD -3pp), base (50%)
and downside (30%, PD x1.45, LGD +6pp), probability-weighted:
25.10m / 30.55m / 43.69m giving 33.40m. IFRS 9 requires an unbiased,
probability-weighted amount reflecting a range of possible outcomes;
this is the only method of the four that satisfies that, keeps loan-level
PD/LGD/EAD granularity, discounts correctly and can be governed
(scenario design and weights are explicit, challengeable choices).

**The call:** produce provisions with Method 4, keep Method 1 as a
reconciliation bound, and run Method 3 as a challenger for delinquent
segments. If roll-rate and DCF diverge materially, that divergence is
itself a model-risk signal to investigate, not average away.

## Sensitivities (on recommended method)

| Shock | ECL change |
|---|---:|
| PD +20% | +13.3% |
| LGD +10pp | +17.5% |
| Downside scenario weight 30% to 50% | +8.7% |
| Discount rate +200bp | -1.3% |
| SICR threshold 2.0x to 1.5x | +5.4% |

LGD is the biggest lever, then PD. Discounting matters least because
most ECL sits in shorter horizons and Stage 3. Tightening the SICR
threshold moves more loans to lifetime ECL and adds 5.4% - staging
policy is a provisioning decision, not just a classification rule.
Note: the discount sensitivity is illustrative; IFRS 9 requires
discounting at the original EIR, so this is not a policy lever.

## Segment and vintage view

Credit cards carry the highest coverage (7.79%) on only 7.0% of EAD,
while SME term contributes 51.5% of total ECL because of balance size,
at 2.12% coverage. Auto is lowest at 0.69% (collateralised, low LGD).
Coverage rises for recent vintages (2024: 2.82%) versus seasoned 2021
loans (1.81%), consistent with amortisation and survivorship. Full
tables in `results/`.

## Backtesting

Simulated next-12-month defaults from perturbed true PD: predicted
default rate 3.67%, realised 3.73%, Brier score 0.0339. Calibration by
PD decile is in `results/backtest_calibration.csv`; vintage cumulative
loss curves in `results/vintage_loss_curves.csv`. These demonstrate the
validation method on synthetic outcomes; they are not evidence about
any real portfolio.

## How to run

```bash
pip install -r requirements.txt
PYTHONPATH=src python scripts/run_pipeline.py   # regenerate results/
pytest -q
streamlit run app.py                            # dashboard
PYTHONPATH=src uvicorn api.main:app --reload    # API: GET /health, POST /ecl
```

Example API request:

```bash
curl -X POST localhost:8000/ecl -H 'Content-Type: application/json' \
  -d '{"pd_12m": 0.03, "lgd": 0.55, "ead": 50000, "stage": 2,
       "remaining_months": 36, "eir": 0.10}'
```

SQL: load `results/portfolio_sample.csv` as table `loans` in DuckDB,
then run `sql/01_staging.sql` and `sql/02_ecl_aggregation.sql`.
A test asserts SQL staging matches Python staging loan-for-loan.

## Interview defence (2 minutes)

"I built an IFRS 9 ECL engine on a synthetic 40,000-loan portfolio.
Staging uses quantitative SICR - lifetime PD doubling with a 1pp floor -
plus 30 and 90 DPD backstops. I implemented four measurement methods on
the same book. Simplified PD times LGD times EAD overstates by 36%
because it ignores discounting and amortisation. The DCF marginal-PD
method is the correct core, but a single scenario is not IFRS 9
compliant, so the recommended method probability-weights upside, base
and downside scenarios, giving 2.48% coverage. Roll-rate is my
challenger; it sits 10% higher, which tells me delinquency dynamics are
more pessimistic than the PD model. LGD is the biggest sensitivity,
plus 17% for 10 points. Limitations: synthetic data, no cure probation
history, scenario multipliers instead of a macro satellite model, and
no management overlays. In production I would estimate the transition
matrix and PD term structure from observed data, by segment, and govern
scenario weights through the provisioning committee."

Likely questions and short answers:

- **Why lifetime PD ratio for SICR, not 12-month PD?** IFRS 9 compares
  lifetime default risk at reporting date versus origination; 12-month
  PD is only a proxy when it does not distort the assessment.
- **Why the 1pp absolute floor?** A move from 0.1% to 0.25% lifetime PD
  is 2.5x but immaterial; the floor stops noise creating Stage 2 loans.
- **Stage 2 cliff effect?** Yes, ECL jumps on transfer to lifetime.
  Mitigants: well-calibrated SICR thresholds, scenario weighting, and
  monitoring transfer volumes; the sensitivity table quantifies it.
- **Why discount at EIR?** IFRS 9 requires the original effective
  interest rate, not a risk-free or funding rate.
- **How would AECB/SIMAH data change this?** Better current PD and
  delinquency inputs, bureau-based SICR triggers, and segment
  calibration. The engine structure does not change; inputs improve.
  I have not worked with AECB/SIMAH data directly and do not claim to.

## Limitations

See `docs/model_card.md`. In short: synthetic data and illustrative
parameters; no payment history so no cure/probation simulation; static
LGD; macro scenarios as multipliers, not a satellite model; illustrative
transition matrix; no post-model adjustments, POCI or collective
assessment. Nothing here should be used for real provisioning.

## Repo structure

```
src/ecl_engine/   data_generation, staging, term_structure, methods, pipeline
sql/              DuckDB staging + ECL aggregation (reconciles to Python)
app.py            Streamlit dashboard
api/main.py       FastAPI service
tests/            staging, methods, pipeline, SQL parity
results/          methods comparison, stage/segment/vintage, sensitivities,
                  scenarios, transition matrix, backtest, report
docs/model_card.md
docs/data_dictionary.md  every column, staging/ECL assumptions (test-guarded)
docs/pd_term_structure.md  marginal vs cumulative PD, constant vs shaped curve
```
