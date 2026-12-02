"""
app.py – ConvertKit Customer Health Dashboard
A Streamlit prototype for Customer Success teams to identify at-risk creators.
"""

import io
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from scoring import (
    DEFAULT_WEIGHTS,
    DEFAULT_HEALTHY_THRESHOLD,
    DEFAULT_WATCH_THRESHOLD,
    REQUIRED_COLUMNS,
    score_dataframe,
)

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="ConvertKit Customer Health Dashboard",
    page_icon="📊",
    layout="wide",
)

TIER_COLORS = {"Healthy": "#22c55e", "Watch": "#f59e0b", "At risk": "#ef4444"}
CS_STATUSES = ["Not contacted", "Contacted", "Saved", "Lost"]


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------
@st.cache_data
def load_default_data() -> pd.DataFrame:
    return pd.read_csv("convertkit_synthetic_customers.csv")


def validate_csv(df: pd.DataFrame) -> list[str]:
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    return missing


# ---------------------------------------------------------------------------
# Sidebar: controls
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Settings")

    # --- CSV upload ---
    st.subheader("Data source")
    uploaded_file = st.file_uploader("Upload your own CSV", type=["csv"])

    st.divider()

    # --- Weight sliders ---
    st.subheader("Signal weights")
    w_engagement = st.slider("Engagement", 0, 100, DEFAULT_WEIGHTS["engagement"], step=1)
    w_usage = st.slider("Usage", 0, 100, DEFAULT_WEIGHTS["usage"], step=1)
    w_list_growth = st.slider("List growth", 0, 100, DEFAULT_WEIGHTS["list_growth"], step=1)
    w_support = st.slider("Support", 0, 100, DEFAULT_WEIGHTS["support"], step=1)
    w_billing = st.slider("Billing", 0, 100, DEFAULT_WEIGHTS["billing"], step=1)

    total_w = w_engagement + w_usage + w_list_growth + w_support + w_billing
    if total_w == 0:
        st.error("Weights must sum to more than 0.")
        st.stop()

    # --- Tier thresholds ---
    st.divider()
    st.subheader("Tier thresholds")
    healthy_thresh = st.slider("Healthy ≥", 51, 99, DEFAULT_HEALTHY_THRESHOLD, step=1)
    watch_thresh = st.slider("Watch ≥", 1, healthy_thresh - 1, DEFAULT_WATCH_THRESHOLD, step=1)

    # --- Reset ---
    st.divider()
    if st.button("🔄 Reset to defaults"):
        st.rerun()

weights = {
    "engagement": w_engagement,
    "usage": w_usage,
    "list_growth": w_list_growth,
    "support": w_support,
    "billing": w_billing,
}


# ---------------------------------------------------------------------------
# Load & score data
# ---------------------------------------------------------------------------
if uploaded_file is not None:
    try:
        raw_df = pd.read_csv(uploaded_file)
        missing = validate_csv(raw_df)
        if missing:
            st.error(
                f"❌ Uploaded CSV is missing required columns: **{', '.join(missing)}**\n\n"
                "Please check the column names and try again. "
                "Required columns: " + ", ".join(REQUIRED_COLUMNS)
            )
            st.stop()
    except Exception as e:
        st.error(f"❌ Could not read CSV: {e}")
        st.stop()
else:
    raw_df = load_default_data()

df = score_dataframe(raw_df, weights=weights,
                     healthy_threshold=healthy_thresh,
                     watch_threshold=watch_thresh)


# ---------------------------------------------------------------------------
# Session state: CS status column (persists edits across filter changes)
# ---------------------------------------------------------------------------
if "cs_status" not in st.session_state:
    st.session_state["cs_status"] = {
        cid: "Not contacted" for cid in df["customer_id"].tolist()
    }
else:
    # Add any new customer IDs (e.g. after CSV swap)
    for cid in df["customer_id"].tolist():
        if cid not in st.session_state["cs_status"]:
            st.session_state["cs_status"][cid] = "Not contacted"


# ---------------------------------------------------------------------------
# Title & headline
# ---------------------------------------------------------------------------
st.title("📊 ConvertKit Customer Health Dashboard")

n_at_risk = (df["tier"] == "At risk").sum()
mrr_at_risk_watch = df[df["tier"].isin(["At risk", "Watch"])]["mrr_usd"].sum()

st.markdown(
    f"### {n_at_risk} creators are at risk — "
    f"**${mrr_at_risk_watch:,.0f}** in monthly revenue needs a call this week."
)

# ---------------------------------------------------------------------------
# KPI row
# ---------------------------------------------------------------------------
total_creators = len(df)
total_mrr = df["mrr_usd"].sum()
n_watch_risk = df["tier"].isin(["At risk", "Watch"]).sum()
avg_score = df["score"].mean()

# Back-test: % of churned creators who were flagged Watch or At risk
churned = df[df["churned_next_90d"] == 1]
flagged_pct = (
    churned["tier"].isin(["Watch", "At risk"]).sum() / len(churned) * 100
    if len(churned) > 0
    else 0.0
)

col1, col2, col3, col4, col5, col6 = st.columns(6)
col1.metric("Total creators", f"{total_creators}")
col2.metric("Total MRR", f"${total_mrr:,.0f}")
col3.metric("Watch + At risk", f"{n_watch_risk}")
col4.metric("MRR at risk/watch", f"${mrr_at_risk_watch:,.0f}")
col5.metric("Avg health score", f"{avg_score:.1f}")
col6.metric("Churned flagged (back-test)", f"{flagged_pct:.0f}%")


# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------
chart_col1, chart_col2 = st.columns(2)

with chart_col1:
    tier_counts = df["tier"].value_counts().reindex(["Healthy", "Watch", "At risk"], fill_value=0)
    fig_tiers = go.Figure(go.Bar(
        x=tier_counts.index.tolist(),
        y=tier_counts.values.tolist(),
        marker_color=[TIER_COLORS[t] for t in tier_counts.index],
        text=tier_counts.values.tolist(),
        textposition="auto",
    ))
    fig_tiers.update_layout(
        title="Creators by health tier",
        xaxis_title="Tier",
        yaxis_title="# Creators",
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        margin=dict(t=50, b=30, l=30, r=30),
    )
    st.plotly_chart(fig_tiers, use_container_width=True)

with chart_col2:
    churn_by_tier = (
        df.groupby("tier")["churned_next_90d"]
        .mean()
        .reindex(["Healthy", "Watch", "At risk"])
        .fillna(0)
        * 100
    )
    fig_churn = go.Figure(go.Bar(
        x=churn_by_tier.index.tolist(),
        y=churn_by_tier.values.round(1).tolist(),
        marker_color=[TIER_COLORS[t] for t in churn_by_tier.index],
        text=[f"{v:.1f}%" for v in churn_by_tier.values],
        textposition="auto",
    ))
    fig_churn.update_layout(
        title="Churn rate by health tier (back-test)",
        xaxis_title="Tier",
        yaxis_title="Churn rate (%)",
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        showlegend=False,
        margin=dict(t=50, b=30, l=30, r=30),
    )
    st.plotly_chart(fig_churn, use_container_width=True)


# ---------------------------------------------------------------------------
# Filters
# ---------------------------------------------------------------------------
st.subheader("🔍 Filter creators")
f_col1, f_col2, f_col3 = st.columns(3)

with f_col1:
    tier_options = ["All"] + ["At risk", "Watch", "Healthy"]
    selected_tier = st.selectbox("Tier", tier_options)

with f_col2:
    plan_options = ["All"] + sorted(df["plan"].unique().tolist())
    selected_plan = st.selectbox("Plan", plan_options)

with f_col3:
    search_text = st.text_input("Search creator name", placeholder="e.g. Lucy")

filtered = df.copy()
if selected_tier != "All":
    filtered = filtered[filtered["tier"] == selected_tier]
if selected_plan != "All":
    filtered = filtered[filtered["plan"] == selected_plan]
if search_text:
    filtered = filtered[filtered["creator_name"].str.contains(search_text, case=False, na=False)]


# ---------------------------------------------------------------------------
# Sortable table with editable CS status
# ---------------------------------------------------------------------------
st.subheader(f"📋 Creator list ({len(filtered)} shown)")

# Build display table
table_data = filtered[[
    "customer_id", "creator_name", "plan", "mrr_usd", "score", "tier", "main_issue", "suggested_action"
]].copy()
table_data = table_data.rename(columns={
    "customer_id": "ID",
    "creator_name": "Creator",
    "plan": "Plan",
    "mrr_usd": "MRR ($)",
    "score": "Score",
    "tier": "Tier",
    "main_issue": "Main issue",
    "suggested_action": "Suggested action",
})
table_data["CS status"] = table_data["ID"].map(st.session_state["cs_status"])

# Sort by score ascending (worst first)
table_data = table_data.sort_values("Score")

edited = st.data_editor(
    table_data,
    column_config={
        "ID": st.column_config.TextColumn(disabled=True, width="small"),
        "Creator": st.column_config.TextColumn(disabled=True),
        "Plan": st.column_config.TextColumn(disabled=True, width="small"),
        "MRR ($)": st.column_config.NumberColumn(disabled=True, format="$%d", width="small"),
        "Score": st.column_config.NumberColumn(disabled=True, width="small"),
        "Tier": st.column_config.TextColumn(disabled=True, width="small"),
        "Main issue": st.column_config.TextColumn(disabled=True),
        "Suggested action": st.column_config.TextColumn(disabled=True, width="large"),
        "CS status": st.column_config.SelectboxColumn(
            options=CS_STATUSES,
            required=True,
            width="medium",
        ),
    },
    hide_index=True,
    use_container_width=True,
    key="creator_table",
)

# Persist CS status edits
for _, row in edited.iterrows():
    st.session_state["cs_status"][row["ID"]] = row["CS status"]

# Download call list
call_list = df[df["tier"].isin(["At risk", "Watch"])].copy()
call_list["CS status"] = call_list["customer_id"].map(st.session_state["cs_status"])
call_csv = call_list[[
    "customer_id", "creator_name", "plan", "mrr_usd", "score", "tier",
    "main_issue", "suggested_action", "CS status"
]].to_csv(index=False)

st.sidebar.divider()
st.sidebar.download_button(
    label="⬇️ Download call list (CSV)",
    data=call_csv,
    file_name="call_list.csv",
    mime="text/csv",
)


# ---------------------------------------------------------------------------
# Customer detail panel
# ---------------------------------------------------------------------------
st.divider()
st.subheader("🔎 Creator detail")

creator_options = df["creator_name"].sort_values().tolist()
selected_creator = st.selectbox("Select a creator", creator_options)

creator_row = df[df["creator_name"] == selected_creator].iloc[0]

detail_col1, detail_col2 = st.columns([1.5, 1])

with detail_col1:
    st.markdown(f"**{creator_row['creator_name']}** — {creator_row['plan']} plan")
    st.markdown(
        f"Score: **{creator_row['score']}** &nbsp;|&nbsp; "
        f"Tier: **{creator_row['tier']}** &nbsp;|&nbsp; "
        f"MRR: **${creator_row['mrr_usd']:,.0f}**"
    )

    signal_labels = {
        "ss_engagement": "Engagement",
        "ss_usage": "Usage",
        "ss_list_growth": "List growth",
        "ss_support": "Support",
        "ss_billing": "Billing",
    }

    # Signal bars using plotly
    signal_names = list(signal_labels.values())
    signal_values = [float(creator_row[k]) * 100 for k in signal_labels]
    bar_colors = ["#22c55e" if v >= 75 else "#f59e0b" if v >= 50 else "#ef4444"
                  for v in signal_values]

    fig_signals = go.Figure(go.Bar(
        x=signal_values,
        y=signal_names,
        orientation="h",
        marker_color=bar_colors,
        text=[f"{v:.0f}%" for v in signal_values],
        textposition="auto",
    ))
    fig_signals.update_layout(
        title="Signal sub-scores",
        xaxis=dict(range=[0, 100], title="Score (%)"),
        plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=40, b=20, l=10, r=10),
        height=250,
    )
    st.plotly_chart(fig_signals, use_container_width=True)

    st.info(
        f"💡 **Suggested action ({creator_row['main_issue']}):** "
        f"{creator_row['suggested_action']}\n\n"
        "*A suggestion, not an instruction — the CS rep decides.*"
    )

with detail_col2:
    st.markdown("**Raw metrics**")
    metrics_map = {
        "Logins (30d)": creator_row["logins_30d"],
        "Broadcasts (30d)": creator_row["broadcasts_sent_30d"],
        "Subscriber growth (30d)": f"{creator_row['subscriber_growth_pct_30d']:.1f}%",
        "Support tickets (30d)": creator_row["support_tickets_30d"],
        "Payment failures (90d)": creator_row["payment_failures_90d"],
        "Days since last login": creator_row["days_since_last_login"],
        "Total subscribers": f"{creator_row['subscribers']:,}",
        "Tenure (months)": creator_row["tenure_months"],
    }
    for label, value in metrics_map.items():
        st.markdown(f"- **{label}:** {value}")


# ---------------------------------------------------------------------------
# Footer
# ---------------------------------------------------------------------------
st.divider()
st.caption("Sample data: fictional creators generated for this prototype.")
