from pathlib import Path

import pandas as pd
import pytest

from ecl_engine.pipeline import run

ROOT = Path(__file__).resolve().parents[1]


def test_pipeline_summary(tmp_path, monkeypatch):
    summary = run(n=3000, seed=3, write=False)
    assert summary["loans"] == 3000
    assert len(summary["methods"]) == 4
    assert summary["recommended_method"] == "4 Scenario-weighted DCF"
    stages = {r["stage"] for r in summary["stage_distribution"]}
    assert stages == {1, 2, 3}
    assert summary["sensitivities"]["PD +20%"]["change_pct"] > 0
    assert summary["sensitivities"]["Discount rate +200bp"]["change_pct"] < 0


def test_sql_staging_matches_python():
    duckdb = pytest.importorskip("duckdb")
    from ecl_engine.data_generation import generate_portfolio
    from ecl_engine.staging import assign_stage

    loans = generate_portfolio(n=2000, seed=5)
    expected = assign_stage(loans)["stage"]
    con = duckdb.connect()
    con.register("loans", loans)
    con.execute((ROOT / "sql" / "01_staging.sql").read_text())
    got = con.execute("SELECT stage FROM staged_loans ORDER BY loan_id").df()["stage"]
    assert (got.to_numpy() == expected.to_numpy()).all()
    # Aggregation file runs end to end.
    for stmt in (ROOT / "sql" / "02_ecl_aggregation.sql").read_text().split(";"):
        if stmt.strip():
            con.execute(stmt)
