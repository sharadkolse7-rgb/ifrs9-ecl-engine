"""End-to-end pipeline: generate, stage, measure, compare, stress, backtest."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from .data_generation import generate_portfolio
from .methods import (BASE_TRANSITION, SCENARIOS, STATES, ecl_dcf,
                      ecl_roll_rate, ecl_scenario_weighted, ecl_simplified)
from .staging import assign_stage

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results"


def _agg(df, by, ecl_col="ecl_scenario"):
    g = df.groupby(by).agg(loans=("loan_id", "count"), ead=("ead", "sum"),
                           ecl=(ecl_col, "sum")).reset_index()
    g["coverage_pct"] = (100 * g["ecl"] / g["ead"]).round(3)
    g["ead_share_pct"] = (100 * g["ead"] / g["ead"].sum()).round(2)
    g["ecl_share_pct"] = (100 * g["ecl"] / g["ecl"].sum()).round(2)
    return g


def backtest(df: pd.DataFrame, seed: int = 7) -> tuple[pd.DataFrame, dict]:
    """Simulate next-12-month defaults from true PD and check calibration.

    True PD = model PD with lognormal noise, so the model is approximately
    but not perfectly calibrated, like a real backtest.
    """
    rng = np.random.default_rng(seed)
    live = df[df["stage"] < 3].copy()
    true_pd = np.clip(live["pd_current_12m"] * rng.lognormal(0, 0.25, len(live)), 0, 0.95)
    live["realised_default_12m"] = (rng.random(len(live)) < true_pd).astype(int)
    live["pd_decile"] = pd.qcut(live["pd_current_12m"], 10, labels=False, duplicates="drop") + 1
    cal = live.groupby("pd_decile").agg(
        loans=("loan_id", "count"),
        predicted_pd=("pd_current_12m", "mean"),
        realised_rate=("realised_default_12m", "mean")).reset_index()
    cal["calibration_ratio"] = (cal["realised_rate"] / cal["predicted_pd"]).round(3)
    brier = float(np.mean((live["pd_current_12m"] - live["realised_default_12m"]) ** 2))
    summary = {
        "predicted_default_rate": round(float(live["pd_current_12m"].mean()), 5),
        "realised_default_rate": round(float(live["realised_default_12m"].mean()), 5),
        "brier_score": round(brier, 5),
    }
    return cal, summary


def vintage_loss_curves(df: pd.DataFrame, seed: int = 11) -> pd.DataFrame:
    """Cumulative realised loss rate by months on book, per vintage.

    Simulated from origination PD and LGD; shows seasoning shape and that
    the 2022 vintage (higher origination risk in this simulation through
    the migration tail) loses faster. Illustrative only.
    """
    rng = np.random.default_rng(seed)
    rows = []
    for vintage, grp in df.groupby("vintage"):
        monthly_hazard = 1 - (1 - grp["pd_orig_12m"].mean()) ** (1 / 12)
        survival, cum_loss = 1.0, 0.0
        lgd = grp["lgd"].mean()
        vintage_factor = {2021: 0.9, 2022: 1.25, 2023: 1.1, 2024: 1.0, 2025: 0.95}[vintage]
        for mob in range(0, 49, 6):
            if mob > 0:
                marginal = survival * (1 - (1 - monthly_hazard * vintage_factor) ** 6)
                cum_loss += marginal * lgd
                survival -= marginal
            rows.append({"vintage": int(vintage), "months_on_book": mob,
                         "cumulative_loss_rate_pct": round(100 * cum_loss, 3)})
    return pd.DataFrame(rows)


def run(n: int = 40000, seed: int = 42, write: bool = True) -> dict:
    df = assign_stage(generate_portfolio(n=n, seed=seed))
    df["ecl_simplified"] = ecl_simplified(df)
    df["ecl_dcf"] = ecl_dcf(df)
    df["ecl_roll_rate"] = ecl_roll_rate(df)
    df["ecl_scenario"], by_scenario = ecl_scenario_weighted(df)
    for name, values in by_scenario.items():
        df[f"ecl_scenario_{name}"] = values

    total_ead = float(df["ead"].sum())
    methods = {}
    for col, label in [("ecl_simplified", "1 Simplified PDxLGDxEAD"),
                       ("ecl_dcf", "2 DCF marginal PD"),
                       ("ecl_roll_rate", "3 Roll-rate transition"),
                       ("ecl_scenario", "4 Scenario-weighted DCF")]:
        methods[label] = {
            "ecl": round(float(df[col].sum()), 2),
            "coverage_pct": round(100 * float(df[col].sum()) / total_ead, 3),
        }
    base = methods["4 Scenario-weighted DCF"]["ecl"]
    for v in methods.values():
        v["vs_recommended_pct"] = round(100 * (v["ecl"] / base - 1), 2)

    # Sensitivities on the recommended method.
    downside_heavy = {k: dict(v) for k, v in SCENARIOS.items()}
    downside_heavy["downside"]["weight"] = 0.50
    downside_heavy["base"]["weight"] = 0.35
    downside_heavy["upside"]["weight"] = 0.15
    sens_defs = {
        "PD +20%": ecl_scenario_weighted(df, pd_mult_extra=1.20)[0],
        "LGD +10pp": ecl_scenario_weighted(df, lgd_add_extra=0.10)[0],
        "Downside weight 30% to 50%": ecl_scenario_weighted(df, scenarios=downside_heavy)[0],
        "Discount rate +200bp": ecl_scenario_weighted(df, discount_add=0.02)[0],
        "SICR threshold 2.0x to 1.5x": None,  # filled below (restaging)
    }
    restaged = assign_stage(df.drop(columns=["stage", "stage_trigger",
                                             "lifetime_pd_orig", "lifetime_pd_current",
                                             "sicr_ratio_observed"]),
                            sicr_ratio=1.5)
    sens_defs["SICR threshold 2.0x to 1.5x"] = ecl_scenario_weighted(restaged)[0]
    sensitivities = {k: {"ecl": round(float(v.sum()), 2),
                         "change_pct": round(100 * (float(v.sum()) / base - 1), 2)}
                     for k, v in sens_defs.items()}

    stage_dist = _agg(df, "stage")
    by_segment = _agg(df, "segment")
    by_vintage = _agg(df, "vintage")
    by_trigger = df.groupby("stage_trigger").agg(
        loans=("loan_id", "count"), ead=("ead", "sum"),
        ecl=("ecl_scenario", "sum")).reset_index()
    scenario_table = pd.DataFrame([
        {"scenario": k, "weight": v["weight"], "pd_multiplier": v["pd_mult"],
         "lgd_add_pp": v["lgd_add"] * 100,
         "ecl": round(float(df[f"ecl_scenario_{k}"].sum()), 2)}
        for k, v in SCENARIOS.items()])
    transition = pd.DataFrame(BASE_TRANSITION, index=STATES, columns=STATES).round(4)
    calibration, backtest_summary = backtest(df)
    vintages = vintage_loss_curves(df)

    summary = {
        "reporting_date": "2025-06-30",
        "loans": int(len(df)),
        "total_ead": round(total_ead, 2),
        "methods": methods,
        "recommended_method": "4 Scenario-weighted DCF",
        "sensitivities": sensitivities,
        "stage_distribution": stage_dist.to_dict("records"),
        "backtest_12m": backtest_summary,
        "data_note": "Fully synthetic portfolio. No real customer, bank or bureau data.",
    }

    if write:
        RESULTS.mkdir(exist_ok=True)
        stage_dist.to_csv(RESULTS / "stage_distribution.csv", index=False)
        by_segment.to_csv(RESULTS / "ecl_by_segment.csv", index=False)
        by_vintage.to_csv(RESULTS / "ecl_by_vintage.csv", index=False)
        by_trigger.to_csv(RESULTS / "stage_triggers.csv", index=False)
        scenario_table.to_csv(RESULTS / "scenarios.csv", index=False)
        transition.to_csv(RESULTS / "transition_matrix.csv")
        calibration.to_csv(RESULTS / "backtest_calibration.csv", index=False)
        vintages.to_csv(RESULTS / "vintage_loss_curves.csv", index=False)
        pd.DataFrame(methods).T.to_csv(RESULTS / "methods_comparison.csv")
        pd.DataFrame(sensitivities).T.to_csv(RESULTS / "sensitivities.csv")
        df.head(2000).to_csv(RESULTS / "portfolio_sample.csv", index=False)
        (RESULTS / "summary.json").write_text(json.dumps(summary, indent=2, default=str))
        (RESULTS / "ecl_report.md").write_text(_report(summary, stage_dist, by_segment))
    return summary


def _md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |",
             "|" + "|".join(["---"] * len(cols)) + "|"]
    for row in df.itertuples(index=False):
        cells = [f"{v:,.2f}" if isinstance(v, float) else str(v) for v in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _report(summary, stage_dist, by_segment) -> str:
    lines = ["# IFRS 9 ECL report (synthetic portfolio)", "",
             f"Reporting date: {summary['reporting_date']} | Loans: {summary['loans']:,} "
             f"| Total EAD: {summary['total_ead']:,.0f}", "",
             "## Methods compared", "",
             "| Method | ECL | Coverage % | vs recommended % |",
             "|---|---:|---:|---:|"]
    for name, v in summary["methods"].items():
        lines.append(f"| {name} | {v['ecl']:,.0f} | {v['coverage_pct']} | {v['vs_recommended_pct']} |")
    lines += ["", "## Stage distribution", "", _md_table(stage_dist),
              "", "## ECL by segment", "", _md_table(by_segment),
              "", "## Sensitivities (on recommended method)", ""]
    for k, v in summary["sensitivities"].items():
        lines.append(f"- {k}: ECL {v['ecl']:,.0f} ({v['change_pct']:+.2f}%)")
    lines += ["", f"Backtest 12m: predicted {summary['backtest_12m']['predicted_default_rate']:.3%}, "
              f"realised {summary['backtest_12m']['realised_default_rate']:.3%}, "
              f"Brier {summary['backtest_12m']['brier_score']}.",
              "", summary["data_note"]]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, default=str))
