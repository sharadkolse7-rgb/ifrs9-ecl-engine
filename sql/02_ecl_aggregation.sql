-- Simplified ECL aggregation in SQL (DuckDB-compatible).
-- Mirrors Method 1 in Python: Stage 1 = 12-month PD, Stage 2 = lifetime PD,
-- Stage 3 = PD 100%. The production DCF/scenario methods run in Python;
-- SQL here is the reconciliation / reporting layer a finance team would use.

CREATE OR REPLACE VIEW ecl_simplified AS
SELECT
    *,
    CASE stage
        WHEN 1 THEN pd_current_12m
        WHEN 3 THEN 1.0
        ELSE lifetime_pd_current
    END * lgd * ead AS ecl
FROM staged_loans;

-- Coverage by stage
SELECT
    stage,
    COUNT(*) AS loans,
    SUM(ead) AS ead,
    SUM(ecl) AS ecl,
    100.0 * SUM(ecl) / SUM(ead) AS coverage_pct
FROM ecl_simplified
GROUP BY stage
ORDER BY stage;

-- Coverage by segment and stage
SELECT
    segment,
    stage,
    COUNT(*) AS loans,
    SUM(ead) AS ead,
    SUM(ecl) AS ecl,
    100.0 * SUM(ecl) / SUM(ead) AS coverage_pct
FROM ecl_simplified
GROUP BY segment, stage
ORDER BY segment, stage;

-- Stage 2 trigger concentration (where is SICR coming from?)
SELECT
    CASE
        WHEN dpd >= 90 THEN '90+ DPD'
        WHEN dpd >= 30 THEN '30 DPD backstop'
        WHEN forbearance_flag OR watchlist_flag THEN 'Qualitative'
        WHEN stage = 2 THEN 'Quantitative SICR'
        ELSE 'Stage 1'
    END AS trigger_type,
    COUNT(*) AS loans,
    SUM(ead) AS ead
FROM staged_loans
GROUP BY trigger_type
ORDER BY ead DESC;
