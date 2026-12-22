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
NAVY, PANEL, PANEL2 = "#07111f", "#0e1b2e", "#12263f"
INK, MUTED, LINE = "#eef4ff", "#a9bcd6", "rgba(148,184,230,.18)"
CYAN, TEAL, GOLD, CORAL, VIOLET = "#22d3ee", "#2dd4bf", "#f5c451", "#fb7185", "#a78bfa"
PALETTE = [CYAN, TEAL, GOLD, CORAL, VIOLET]

st.set_page_config(page_title="IFRS 9 ECL Engine · Sharad Kolse",
                   page_icon="◈", layout="wide",
                   initial_sidebar_state="expanded")

st.markdown(f"""
<style>
  @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
  html, body, [class*="css"] {{ font-family:'Inter',system-ui,sans-serif; }}
  .stApp {{ background:
      radial-gradient(900px 480px at 85% -10%, rgba(45,212,191,.15), transparent 60%),
      radial-gradient(700px 420px at -10% 10%, rgba(34,211,238,.12), transparent 55%),
      {NAVY}; color:{INK}; }}
  .block-container {{ max-width:1240px; padding:1.6rem 1.4rem 3rem; }}
  header[data-testid="stHeader"] {{ background:transparent; }}
  section[data-testid="stSidebar"] {{ background:#0a1728; border-right:1px solid {LINE}; }}
  section[data-testid="stSidebar"] * {{ color:{INK}; }}
  h1,h2,h3 {{ color:{INK}; letter-spacing:-.02em; }}
  p, li, label {{ color:{MUTED}; font-size:1rem; line-height:1.55; }}
  .hero {{ background:linear-gradient(135deg, rgba(18,38,63,.96), rgba(10,23,40,.92));
      border:1px solid {LINE}; border-radius:22px; padding:30px 32px 26px;
      box-shadow:0 24px 60px rgba(0,0,0,.35); margin-bottom:18px; }}
  .eyebrow {{ color:{TEAL}; font-weight:700; letter-spacing:.16em; font-size:.78rem;
      text-transform:uppercase; margin-bottom:10px; }}
  .hero h1 {{ font-size:clamp(2rem,4.5vw,3.4rem); line-height:1.05; margin:0 0 12px; font-weight:800; }}
  .hero h1 span {{ color:{TEAL}; }}
  .hero p {{ font-size:1.08rem; max-width:860px; margin:0; }}
  .badges {{ display:flex; flex-wrap:wrap; gap:8px; margin-top:18px; }}
  .badge {{ border:1px solid rgba(45,212,191,.45); color:#99f6e4; background:rgba(45,212,191,.10);
      padding:6px 11px; border-radius:999px; font-size:.82rem; font-weight:600; }}
  .badge.gold {{ border-color:rgba(245,196,81,.5); color:#fde68a; background:rgba(245,196,81,.10); }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:14px; margin:18px 0 8px; }}
  .kpi {{ background:linear-gradient(160deg,{PANEL2},{PANEL}); border:1px solid {LINE};
      border-radius:18px; padding:20px; box-shadow:0 14px 34px rgba(0,0,0,.25); }}
  .kpi .label {{ color:{MUTED}; font-size:.82rem; font-weight:700; letter-spacing:.08em; text-transform:uppercase; }}
  .kpi .value {{ color:{INK}; font-size:2.15rem; font-weight:800; line-height:1.15; margin:6px 0 4px; }}
  .kpi .note {{ color:{MUTED}; font-size:.92rem; }}
  .kpi .value.cyan{{color:{CYAN}}} .kpi .value.teal{{color:{TEAL}}}
  .kpi .value.gold{{color:{GOLD}}} .kpi .value.coral{{color:{CORAL}}}
  .section {{ margin:26px 0 6px; }}
  .section h2 {{ font-size:1.55rem; margin:0 0 4px; }}
  .section p {{ margin:0; }}
  .callout {{ background:rgba(45,212,191,.08); border:1px solid rgba(45,212,191,.35);
      border-left:4px solid {TEAL}; border-radius:14px; padding:16px 18px; margin:14px 0; color:{INK}; }}
  .callout b {{ color:{TEAL}; }}
  .stTabs [data-baseweb="tab-list"] {{ gap:8px; flex-wrap:wrap; }}
  .stTabs [data-baseweb="tab"] {{ background:{PANEL}; border:1px solid {LINE}; border-radius:999px;
      padding:9px 16px; color:{MUTED}; font-weight:600; }}
  .stTabs [aria-selected="true"] {{ background:rgba(45,212,191,.16); color:{INK};
      border-color:rgba(45,212,191,.55); }}
  div[data-testid="stDataFrame"] {{ border:1px solid {LINE}; border-radius:14px; overflow:hidden; }}
  .stButton>button, .stFormSubmitButton>button {{ background:linear-gradient(90deg,{TEAL},{CYAN});
      color:#04202b; border:0; border-radius:12px; font-weight:800; padding:.7rem 1.4rem; }}
  .stButton>button:hover, .stFormSubmitButton>button:hover {{ filter:brightness(1.08); color:#04202b; }}
  div[data-baseweb="select"]>div, div[data-baseweb="input"]>div,
  div[data-testid="stNumberInput"] input {{ background:{PANEL}; border-color:{LINE}; color:{INK}; border-radius:10px; }}
  .footer {{ color:{MUTED}; border-top:1px solid {LINE}; margin-top:34px; padding-top:16px; font-size:.92rem; }}
  @media (max-width:640px) {{ .hero{{padding:22px}} .block-container{{padding:1rem .8rem 2.4rem}} }}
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
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(14,27,46,.55)",
        font=dict(family="Inter", color=INK, size=13),
        legend=dict(orientation="h", y=1.12, x=0, font=dict(color=MUTED)),
        hoverlabel=dict(bgcolor=PANEL2, font_color=INK, bordercolor=LINE),
    )
    fig.update_xaxes(gridcolor="rgba(148,184,230,.10)", zeroline=False,
                     tickfont=dict(color=MUTED))
    fig.update_yaxes(gridcolor="rgba(148,184,230,.12)", zeroline=False,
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
    st.markdown("### ◈ Risk Portfolio")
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
    colours = [TEAL if "Scenario" in n else c
               for n, c in zip(methods.index, [CORAL, CYAN, GOLD, TEAL])]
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
                    line=dict(color=CORAL, width=3), marker=dict(size=8))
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
        marker_color=[CORAL, CYAN, GOLD, TEAL],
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
