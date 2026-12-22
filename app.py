"""Streamlit dashboard: IFRS 9 ECL engine (synthetic portfolio).

Run: streamlit run app.py
Reads committed results/ artifacts; single-loan calculator uses the engine.
"""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).parent / "src"))
from ecl_engine.methods import single_loan_ecl  # noqa: E402

RESULTS = Path(__file__).parent / "results"

st.set_page_config(page_title="IFRS 9 ECL Engine", layout="wide")
st.title("IFRS 9 ECL Engine")
st.caption("Synthetic portfolio demonstration by Sharad Kolse. "
           "No real customer, bank or bureau data.")

methods = pd.read_csv(RESULTS / "methods_comparison.csv", index_col=0)
st.header("Four methods, one portfolio")
st.dataframe(methods, use_container_width=True)
st.bar_chart(methods["coverage_pct"])
st.info("Recommended: scenario-weighted DCF. Simplified PD x LGD x EAD "
        "overstates by ignoring discounting and amortisation; roll-rate is "
        "a useful challenger but is delinquency-driven and segment-blind.")

col1, col2 = st.columns(2)
with col1:
    st.header("Stage distribution")
    stage = pd.read_csv(RESULTS / "stage_distribution.csv")
    st.dataframe(stage, use_container_width=True)
    st.bar_chart(stage.set_index("stage")["coverage_pct"])
with col2:
    st.header("ECL by segment")
    segment = pd.read_csv(RESULTS / "ecl_by_segment.csv")
    st.dataframe(segment, use_container_width=True)
    st.bar_chart(segment.set_index("segment")["coverage_pct"])

st.header("Sensitivities")
st.dataframe(pd.read_csv(RESULTS / "sensitivities.csv", index_col=0),
             use_container_width=True)

st.header("Backtest calibration (simulated 12-month outcomes)")
cal = pd.read_csv(RESULTS / "backtest_calibration.csv")
st.line_chart(cal.set_index("pd_decile")[["predicted_pd", "realised_rate"]])

st.header("Single-loan ECL calculator")
c1, c2, c3 = st.columns(3)
pd12 = c1.slider("12-month PD %", 0.1, 40.0, 3.0) / 100
lgd = c2.slider("LGD %", 5, 95, 55) / 100
ead = c3.number_input("EAD", value=50000, step=5000)
stage_in = st.selectbox("Stage", [1, 2, 3], index=1)
months = st.slider("Remaining maturity (months)", 6, 72, 36)
result = single_loan_ecl(pd12, lgd, float(ead), int(stage_in), int(months))
st.dataframe(pd.DataFrame(result, index=["ECL"]).T, use_container_width=True)
