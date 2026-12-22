# IFRS 9 ECL report (synthetic portfolio)

Reporting date: 2025-06-30 | Loans: 40,000 | Total EAD: 1,345,851,924

## Methods compared

| Method | ECL | Coverage % | vs recommended % |
|---|---:|---:|---:|
| 1 Simplified PDxLGDxEAD | 45,353,346 | 3.37 | 35.78 |
| 2 DCF marginal PD | 30,552,279 | 2.27 | -8.53 |
| 3 Roll-rate transition | 36,706,777 | 2.727 | 9.9 |
| 4 Scenario-weighted DCF | 33,401,530 | 2.482 | 0.0 |

## Stage distribution

| stage | loans | ead | ecl | coverage_pct | ead_share_pct | ecl_share_pct |
|---|---|---|---|---|---|---|
| 1 | 33885 | 1,138,556,842.43 | 13,081,849.16 | 1.15 | 84.60 | 39.17 |
| 2 | 5468 | 187,874,528.88 | 10,259,913.55 | 5.46 | 13.96 | 30.72 |
| 3 | 647 | 19,420,552.80 | 10,059,767.62 | 51.80 | 1.44 | 30.12 |

## ECL by segment

| segment | loans | ead | ecl | coverage_pct | ead_share_pct | ecl_share_pct |
|---|---|---|---|---|---|---|
| Auto | 3990 | 111,314,900.39 | 770,301.80 | 0.69 | 8.27 | 2.31 |
| Credit card | 8912 | 93,988,676.49 | 7,317,435.78 | 7.79 | 6.98 | 21.91 |
| SME term | 6393 | 810,141,255.41 | 17,193,803.88 | 2.12 | 60.20 | 51.48 |
| Salaried personal | 13583 | 194,864,164.35 | 3,400,349.61 | 1.75 | 14.48 | 10.18 |
| Self-employed personal | 7122 | 135,542,927.47 | 4,719,639.27 | 3.48 | 10.07 | 14.13 |

## Sensitivities (on recommended method)

- PD +20%: ECL 37,828,433 (+13.25%)
- LGD +10pp: ECL 39,234,181 (+17.46%)
- Downside weight 30% to 50%: ECL 36,300,783 (+8.68%)
- Discount rate +200bp: ECL 32,958,294 (-1.33%)
- SICR threshold 2.0x to 1.5x: ECL 35,207,281 (+5.41%)

Backtest 12m: predicted 3.668%, realised 3.725%, Brier 0.03386.

Fully synthetic portfolio. No real customer, bank or bureau data.
