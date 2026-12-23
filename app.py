"""Premium Streamlit dashboard: IFRS 9 ECL Engine.

Synthetic portfolio demonstration by Sharad Kolse. Results are read from the
committed results/ artifacts; the single-loan calculator uses the engine.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
sys.path.insert(0, str(ROOT / "src"))
from ecl_engine.methods import single_loan_ecl  # noqa: E402

# ---------------------------------------------------------------- design ----
NAVY, PANEL, PANEL2 = "#ffffff", "#f5f5f7", "#ffffff"
INK, MUTED, LINE = "#1d1d1f", "#424245", "#d2d2d7"
# Apple chart palette: blue, light blue, greys only
CYAN, TEAL, GOLD, CORAL, VIOLET = "#0066cc", "#64b5f6", "#86868b", "#424245", "#86868b"
PALETTE = [CYAN, VIOLET, TEAL, CORAL, GOLD]

st.set_page_config(page_title="IFRS 9 ECL Engine · Sharad Kolse",
                   layout="wide",
                   initial_sidebar_state="expanded")

st.markdown("""
<style>
  html, body, [class*="css"] {
    font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display",
      Inter, "Helvetica Neue", Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
  }
  .stApp { background: #ffffff; color: #1d1d1f; }
  .block-container { max-width: 1100px; padding: 2.5rem 1.5rem 4rem; }
  header[data-testid="stHeader"] { background: rgba(255,255,255,.82); }
  section[data-testid="stSidebar"] { background: #f5f5f7; border-right: 1px solid #d2d2d7; }
  section[data-testid="stSidebar"] * { color: #1d1d1f; }
  h1, h2, h3 { color: #1d1d1f; letter-spacing: -.02em; font-weight: 700; }
  p, li, label { color: #424245; font-size: 1rem; line-height: 1.55; }
  a { color: #0066cc; }

  .hero { background: #ffffff; padding: 2.5rem 0 1.5rem; margin-bottom: 1rem; }
  .eyebrow { color: #424245; font-weight: 600; font-size: .95rem; margin-bottom: .75rem; }
  .hero h1 { font-size: clamp(2.4rem, 5vw, 3.8rem); line-height: 1.06; letter-spacing: -.03em; margin: 0 0 1rem; }
  .hero h1 { color: #1d1d1f; }
  .hero h1 span { color: #1d1d1f; }
  .hero p { color: #424245; }
  .hero p { font-size: 1.2rem; line-height: 1.5; max-width: 780px; margin: 0; }
  .badges { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 1.5rem; }
  .badge { background: #f5f5f7; color: #424245; padding: 6px 14px; border-radius: 980px; font-size: .85rem; }
  .badge.gold { background: #f5f5f7; color: #424245; }

  .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; margin: 1.5rem 0 .5rem; }
  .kpi { background: #f5f5f7; border-radius: 20px; padding: 24px; }
  .kpi .label { color: #424245; font-size: .9rem; font-weight: 600; }
  .kpi .value { color: #1d1d1f; font-size: 2.2rem; font-weight: 700; letter-spacing: -.02em; line-height: 1.12; margin: 6px 0 4px; }
  .kpi .note { color: #424245; font-size: .92rem; }
  .kpi .value.cyan, .kpi .value.teal, .kpi .value.gold, .kpi .value.coral { color: #1d1d1f; }

  .section { margin: 2.5rem 0 .5rem; }
  .section h2 { font-size: 1.8rem; margin: 0 0 6px; }
  .section p { margin: 0; max-width: 760px; }

  .callout { background: #f5f5f7; border-radius: 18px; padding: 20px 24px; margin: 1.25rem 0; color: #1d1d1f; line-height: 1.55; }
  .callout b { color: #1d1d1f; }

  .stTabs [data-baseweb="tab-list"] { gap: 4px; flex-wrap: wrap; background: #f5f5f7; border-radius: 980px; padding: 4px; width: fit-content; max-width: 100%; }
  .stTabs [data-baseweb="tab"] { background: transparent; border: 0; border-radius: 980px;
    padding: 8px 16px; color: #424245; font-weight: 500; }
  .stTabs [data-baseweb="tab"] p { color: #424245 !important; }
  .stTabs [aria-selected="true"] { background: #e8e8ed !important; color: #1d1d1f !important; box-shadow: 0 1px 4px rgba(0,0,0,.08); }
  .stTabs [aria-selected="true"] p { color: #1d1d1f !important; font-weight: 600; }

  div[data-testid="stDataFrame"] { border: 1px solid #d2d2d7; border-radius: 16px; overflow: hidden; }

  .stButton > button, .stFormSubmitButton > button {
    background: #0066cc; color: #ffffff; border: 0; border-radius: 980px;
    font-weight: 500; padding: .65rem 1.5rem;
  }
  .stButton > button:hover, .stFormSubmitButton > button:hover { background: #0077ed; color: #ffffff; }

  div[data-baseweb="select"] > div, div[data-baseweb="input"] > div,
  div[data-testid="stNumberInput"] input {
    background: #ffffff; border-color: #d2d2d7; color: #1d1d1f; border-radius: 12px;
  }
  .footer { color: #424245; border-top: 1px solid #d2d2d7; margin-top: 3rem; padding-top: 1.25rem; font-size: .9rem; }
  @media (max-width: 640px) { .block-container { padding: 1.5rem 1rem 3rem; } .hero { padding-top: 1.5rem; } }
</style>
""", unsafe_allow_html=True)


def kpis(cards: list[tuple[str, str, str, str]]) -> None:
    html = "".join(
        f'<div class="kpi"><div class="label">{label}</div>'
        f'<div class="value {cls}">{value}</div><div class="note">{note}</div></div>'
        for label, value, note, cls in cards)
    st.markdown(f'<div class="kpis">{html}</div>', unsafe_allow_html=True)


def section(title: str, sub: str) -> None:
    st.markdown(f'<div class="section"><h2>{title}</h2><p>{sub}</p></div>',
                unsafe_allow_html=True)


def chart(fig: go.Figure, height: int = 380) -> None:
    fig.update_layout(
        height=height, margin=dict(l=10, r=10, t=34, b=10),
        paper_bgcolor="#ffffff", plot_bgcolor="#ffffff",
        font=dict(family="-apple-system, BlinkMacSystemFont, Inter, sans-serif", color=INK, size=13),
        legend=dict(orientation="h", y=1.12, x=0, font=dict(color=MUTED)),
        hoverlabel=dict(bgcolor="#ffffff", font_color=INK, bordercolor=LINE),
    )
    fig.update_xaxes(gridcolor="#e8e8ed", zeroline=False,
                     tickfont=dict(color=MUTED))
    fig.update_yaxes(gridcolor="#e8e8ed", zeroline=False,
                     tickfont=dict(color=MUTED))
    st.plotly_chart(fig, use_container_width=True,
                    config={"displayModeBar": False, "responsive": True})


def money(value: float) -> str:
    return f"{value / 1e6:,.1f}m"


summary = json.loads((RESULTS / "summary.json").read_text())
methods = pd.read_csv(RESULTS / "methods_comparison.csv", index_col=0)
stage = pd.read_csv(RESULTS / "stage_distribution.csv")
segment = pd.read_csv(RESULTS / "ecl_by_segment.csv")
sensitivities = pd.read_csv(RESULTS / "sensitivities.csv", index_col=0)
scenarios = pd.read_csv(RESULTS / "scenarios.csv")
calibration = pd.read_csv(RESULTS / "backtest_calibration.csv")
recommended = summary["methods"][summary["recommended_method"]]

# ---------------------------------------------------------------- sidebar ---
with st.sidebar:
    st.markdown("### Risk Portfolio")
    st.markdown("**Sharad Kolse**  \nSenior Data Scientist · Credit Risk")
    st.divider()
    segment_filter = st.multiselect(
        "Segments", sorted(segment["segment"].unique()),
        default=sorted(segment["segment"].unique()))
    st.divider()
    st.markdown("**What this proves**")
    st.markdown("- Four ECL methods, one book, one call\n"
                "- SICR staging with DPD backstops\n"
                "- Scenario-weighted lifetime ECL\n"
                "- Sensitivity and backtest discipline")
    st.caption("Fully synthetic portfolio. No real customer, bank or bureau data.")

# ------------------------------------------------------------------- hero ---
st.markdown(f"""
<div class="hero">
  <div class="eyebrow">IFRS 9 · Expected credit loss · Provisioning</div>
  <h1>Four ECL methods.<br><span>One defensible provision.</span></h1>
  <p>Simplified PD × LGD × EAD, discounted marginal-PD cash flows, roll-rate
     transitions and scenario-weighted DCF — run on the same 40,000-loan book,
     compared honestly, with a clear recommendation and its limits.</p>
  <div class="badges">
    <span class="badge">Synthetic data — honestly labelled</span>
    <span class="badge gold">Reporting date {summary['reporting_date']}</span>
    <span class="badge">Stage 1 / 2 / 3 · SICR · DPD backstops</span>
    <span class="badge">By Sharad Kolse</span>
  </div>
</div>
""", unsafe_allow_html=True)

kpis([
    ("Total EAD", money(summary["total_ead"]), "40,000 synthetic loans", "cyan"),
    ("Recommended ECL", money(recommended["ecl"]),
     "Scenario-weighted DCF", "teal"),
    ("Coverage", f"{recommended['coverage_pct']:.2f}%", "ECL / EAD", "gold"),
    ("Stage 2 + 3 EAD", f"{stage.loc[stage['stage'] > 1, 'ead_share_pct'].sum():.1f}%",
     "Lifetime / impaired book", "coral"),
])

tabs = st.tabs(["Methods compared", "Stages & segments", "Sensitivities",
                "Backtest", "Single-loan calculator"])

# -------------------------------------------------------------- methods tab -
with tabs[0]:
    section("Four methods, one portfolio",
            "Same loans, same staging. The gap between methods is model risk "
            "made visible — not noise to average away.")
    names = [n.split(" ", 1)[1] if " " in n else n for n in methods.index]
    colours = [CYAN if "Scenario" in n else c
               for n, c in zip(methods.index, [CORAL, TEAL, GOLD, CYAN])]
    fig = go.Figure(go.Bar(
        x=names, y=methods["ecl"] / 1e6, marker_color=colours,
        text=[f"{v:,.1f}m" for v in methods["ecl"] / 1e6],
        textposition="outside"))
    fig.update_layout(yaxis_title="ECL (millions)")
    chart(fig)

    table = methods.reset_index().rename(columns={
        "index": "Method", "ecl": "ECL", "coverage_pct": "Coverage %",
        "vs_recommended_pct": "Vs recommended %"})
    st.dataframe(table, hide_index=True, use_container_width=True, column_config={
        "ECL": st.column_config.NumberColumn(format="%,.0f"),
        "Coverage %": st.column_config.NumberColumn(format="%.2f"),
        "Vs recommended %": st.column_config.NumberColumn(format="%+.1f"),
    })
    st.markdown(
        '<div class="callout"><b>The call:</b> produce provisions with '
        'scenario-weighted DCF — the only method that is probability-weighted '
        'across macro outcomes as IFRS 9 requires, discounts at EIR, and keeps '
        'loan-level PD/LGD/EAD granularity. Simplified is a reconciliation '
        'bound; roll-rate is the challenger for delinquent segments.</div>',
        unsafe_allow_html=True)

    section("Macro scenarios behind the recommendation",
            "Upside, base and downside, probability-weighted — not a single forecast.")
    fig = go.Figure(go.Bar(
        x=scenarios["scenario"].str.title(), y=scenarios["ecl"] / 1e6,
        marker_color=[TEAL, CYAN, CORAL],
        text=[f"{v:,.1f}m · {w:.0%}" for v, w in
              zip(scenarios["ecl"] / 1e6, scenarios["weight"])],
        textposition="outside"))
    fig.update_layout(yaxis_title="ECL (millions)")
    chart(fig, height=340)

# --------------------------------------------------------------- stages tab -
with tabs[1]:
    section("Stage distribution",
            "Stage 3 is only 1.4% of EAD but about 30% of ECL. That "
            "concentration is the provisioning story.")
    left, right = st.columns(2)
    with left:
        fig = go.Figure(go.Bar(
            x=[f"Stage {s}" for s in stage["stage"]],
            y=stage["ead_share_pct"], name="EAD share %", marker_color=CYAN,
            text=[f"{v:.1f}%" for v in stage["ead_share_pct"]],
            textposition="outside"))
        fig.add_bar(x=[f"Stage {s}" for s in stage["stage"]],
                    y=stage["ecl_share_pct"], name="ECL share %",
                    marker_color=CORAL,
                    text=[f"{v:.1f}%" for v in stage["ecl_share_pct"]],
                    textposition="outside")
        fig.update_layout(barmode="group", yaxis_title="Share %")
        chart(fig, height=360)
    with right:
        fig = go.Figure(go.Bar(
            x=[f"Stage {s}" for s in stage["stage"]],
            y=stage["coverage_pct"], marker_color=[TEAL, GOLD, CORAL],
            text=[f"{v:.2f}%" for v in stage["coverage_pct"]],
            textposition="outside"))
        fig.update_layout(yaxis_title="Coverage %")
        chart(fig, height=360)
    st.dataframe(stage, hide_index=True, use_container_width=True, column_config={
        "ead": st.column_config.NumberColumn("EAD", format="%,.0f"),
        "ecl": st.column_config.NumberColumn("ECL", format="%,.0f"),
        "coverage_pct": st.column_config.NumberColumn("Coverage %", format="%.2f"),
        "ead_share_pct": st.column_config.NumberColumn("EAD share %", format="%.1f"),
        "ecl_share_pct": st.column_config.NumberColumn("ECL share %", format="%.1f"),
    })

    section("ECL by segment",
            "Credit cards carry the highest coverage rate; SME term drives "
            "the largest ECL amount on balance size. Use the sidebar filter.")
    seg = segment[segment["segment"].isin(segment_filter)] \
        if segment_filter else segment.iloc[0:0]
    if seg.empty:
        st.info("Select at least one segment in the sidebar.")
    else:
        fig = go.Figure(go.Bar(
            x=seg["segment"], y=seg["coverage_pct"],
            marker_color=PALETTE[:len(seg)],
            text=[f"{v:.2f}%" for v in seg["coverage_pct"]],
            textposition="outside"))
        fig.update_layout(yaxis_title="Coverage %")
        chart(fig)
        st.dataframe(seg, hide_index=True, use_container_width=True, column_config={
            "ead": st.column_config.NumberColumn("EAD", format="%,.0f"),
            "ecl": st.column_config.NumberColumn("ECL", format="%,.0f"),
            "coverage_pct": st.column_config.NumberColumn("Coverage %", format="%.2f"),
            "ead_share_pct": st.column_config.NumberColumn("EAD share %", format="%.1f"),
            "ecl_share_pct": st.column_config.NumberColumn("ECL share %", format="%.1f"),
        })

# ---------------------------------------------------------- sensitivities ---
with tabs[2]:
    section("Sensitivities — what moves the provision?",
            "LGD and PD shocks dominate. Discounting barely matters. That "
            "ordering tells management where to spend validation effort.")
    sens = sensitivities.sort_values("change_pct")
    fig = go.Figure(go.Bar(
        x=sens["change_pct"], y=sens.index, orientation="h",
        marker_color=[CORAL if v > 0 else TEAL for v in sens["change_pct"]],
        text=[f"{v:+.1f}%" for v in sens["change_pct"]], textposition="outside"))
    fig.add_vline(x=0, line_color=MUTED)
    fig.update_layout(xaxis_title="Change in recommended ECL %")
    chart(fig, height=380)
    table = sensitivities.reset_index().rename(columns={
        "index": "Shock", "ecl": "ECL", "change_pct": "Change %"})
    st.dataframe(table, hide_index=True, use_container_width=True, column_config={
        "ECL": st.column_config.NumberColumn(format="%,.0f"),
        "Change %": st.column_config.NumberColumn(format="%+.1f"),
    })

# --------------------------------------------------------------- backtest ---
with tabs[3]:
    bt = summary["backtest_12m"]
    section("Backtest calibration — simulated 12-month outcomes",
            "Predicted PD vs realised default rate by decile. Honest label: "
            "outcomes are simulated from the same synthetic process.")
    kpis([
        ("Predicted default rate", f"{bt['predicted_default_rate']:.2%}",
         "Portfolio average", "cyan"),
        ("Realised default rate", f"{bt['realised_default_rate']:.2%}",
         "Simulated outcome", "teal"),
        ("Brier score", f"{bt['brier_score']:.4f}", "Lower is better", "gold"),
    ])
    fig = go.Figure()
    fig.add_scatter(x=calibration["pd_decile"],
                    y=calibration["predicted_pd"] * 100,
                    name="Predicted PD %", mode="lines+markers",
                    line=dict(color=CYAN, width=3), marker=dict(size=8))
    fig.add_scatter(x=calibration["pd_decile"],
                    y=calibration["realised_rate"] * 100,
                    name="Realised rate %", mode="lines+markers",
                    line=dict(color=CORAL, width=3, dash="dash"), marker=dict(size=8))
    fig.update_layout(xaxis_title="PD decile (1 = safest)", yaxis_title="%")
    chart(fig)
    st.dataframe(calibration, hide_index=True, use_container_width=True,
                 column_config={
                     "predicted_pd": st.column_config.NumberColumn(
                         "Predicted PD", format="%.2%"),
                     "realised_rate": st.column_config.NumberColumn(
                         "Realised rate", format="%.2%"),
                     "calibration_ratio": st.column_config.NumberColumn(
                         "Calibration ratio", format="%.2f"),
                 })

# ------------------------------------------------------------- calculator ---
with tabs[4]:
    section("Single-loan ECL calculator",
            "Same loan, four methods. Stage sets the horizon: Stage 1 is "
            "12-month ECL, Stage 2 lifetime, Stage 3 credit-impaired.")
    c1, c2, c3 = st.columns(3)
    pd12 = c1.slider("12-month PD %", 0.1, 40.0, 3.0, 0.1) / 100
    lgd = c2.slider("LGD %", 5, 95, 55) / 100
    ead = c3.number_input("EAD", value=50000, step=5000, min_value=0)
    c4, c5 = st.columns(2)
    stage_in = c4.selectbox("Stage", [1, 2, 3], index=1,
                            format_func=lambda s: f"Stage {s}")
    months = c5.slider("Remaining maturity (months)", 6, 72, 36)

    result = single_loan_ecl(pd12, lgd, float(ead), int(stage_in), int(months))
    labels = {"simplified": "Simplified", "dcf": "DCF base",
              "roll_rate": "Roll-rate",
              "scenario_weighted": "Scenario-weighted ★"}
    kpis([(labels[key], f"{value:,.0f}", "ECL for this loan",
           "teal" if key == "scenario_weighted" else "cyan")
          for key, value in result.items()])
    fig = go.Figure(go.Bar(
        x=[labels[k] for k in result], y=list(result.values()),
        marker_color=[CORAL, TEAL, GOLD, CYAN],
        text=[f"{v:,.0f}" for v in result.values()], textposition="outside"))
    fig.update_layout(yaxis_title="ECL")
    chart(fig, height=340)
    st.markdown(
        '<div class="callout"><b>Reading it:</b> simplified overstates because '
        'it ignores discounting and amortisation. Scenario-weighted DCF is '
        'the provision number; the others are bounds and challengers.</div>',
        unsafe_allow_html=True)

st.markdown(
    '<div class="footer">Built by <b>Sharad Kolse</b> · Senior Data Scientist, '
    'Credit Risk · Fully synthetic portfolio — no real customer, bank or '
    'bureau data. Portfolio demonstration, not a provisioning system.</div>',
    unsafe_allow_html=True)
