"""Guard the data dictionary against drifting away from the engine.

If a column is added to or removed from the synthetic portfolio, the
staging step or the ECL measurement step, this test fails until
docs/data_dictionary.md documents it. It also pins the documented
segment parameters and scenario weights to the code, so the assumptions
a reviewer reads are the assumptions that actually ran.
"""
from pathlib import Path

from ecl_engine.data_generation import SEGMENTS, generate_portfolio
from ecl_engine.methods import (SCENARIOS, ecl_dcf, ecl_roll_rate,
                                ecl_scenario_weighted, ecl_simplified)
from ecl_engine.staging import assign_stage

DOC = Path(__file__).resolve().parents[1] / "docs" / "data_dictionary.md"


def _measured_portfolio():
    """Small portfolio through generate -> stage -> measure, as pipeline.run does."""
    df = assign_stage(generate_portfolio(n=500, seed=0))
    df["ecl_simplified"] = ecl_simplified(df)
    df["ecl_dcf"] = ecl_dcf(df)
    df["ecl_roll_rate"] = ecl_roll_rate(df)
    df["ecl_scenario"], by_scenario = ecl_scenario_weighted(df)
    for name, values in by_scenario.items():
        df[f"ecl_scenario_{name}"] = values
    return df


def test_every_produced_column_is_documented():
    df = _measured_portfolio()
    text = DOC.read_text(encoding="utf-8")
    undocumented = [c for c in df.columns if f"`{c}`" not in text]
    assert not undocumented, f"Columns missing from data dictionary: {undocumented}"


def test_documented_segment_parameters_match_code():
    text = DOC.read_text(encoding="utf-8")
    for name, params in SEGMENTS.items():
        row = (f"| {name} | {params['share']:.2f} | {params['pd']:.3f} | "
               f"{params['lgd']:.2f} | {params['eir']:.2f} | "
               f"{params['ccf']:.2f} | {params['revolving']} | "
               f"{params['balance']} |")
        assert row in text, f"Segment parameters for {name} drifted from docs: {row}"


def test_documented_scenario_weights_match_code():
    text = DOC.read_text(encoding="utf-8")
    for name, scenario in SCENARIOS.items():
        assert f"{name} weight {scenario['weight']:.2f}" in text or \
            f"{name} {scenario['weight']:.2f}" in text, \
            f"Scenario {name} weight not documented as {scenario['weight']:.2f}"
