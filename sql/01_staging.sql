-- IFRS 9 staging in SQL (DuckDB-compatible).
-- Input table: loans (see results/portfolio_sample.csv for the schema).
-- SICR: lifetime PD at reporting date >= 2x lifetime PD at origination
-- for the same remaining horizon, plus >= 1pp absolute increase.
-- Backstops: 30 DPD -> Stage 2, 90 DPD -> Stage 3.

CREATE OR REPLACE VIEW staged_loans AS
SELECT
    *,
    1 - POWER(1 - pd_orig_12m, remaining_maturity_months / 12.0) AS lifetime_pd_orig,
    1 - POWER(1 - pd_current_12m, remaining_maturity_months / 12.0) AS lifetime_pd_current,
    CASE
        WHEN dpd >= 90 THEN 3
        WHEN dpd >= 30 THEN 2
        WHEN forbearance_flag OR watchlist_flag THEN 2
        WHEN (1 - POWER(1 - pd_current_12m, remaining_maturity_months / 12.0))
             >= 2.0 * (1 - POWER(1 - pd_orig_12m, remaining_maturity_months / 12.0))
         AND (1 - POWER(1 - pd_current_12m, remaining_maturity_months / 12.0))
             - (1 - POWER(1 - pd_orig_12m, remaining_maturity_months / 12.0)) >= 0.01
        THEN 2
        ELSE 1
    END AS stage
FROM loans;
