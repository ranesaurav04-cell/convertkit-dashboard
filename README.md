# ConvertKit Customer Health Dashboard

A Python Streamlit prototype that gives Customer Success (CS) teams a daily list of at-risk creators so they can reach out **before** customers cancel.

The dashboard uses a **transparent, rules-based health score** (0–100). No machine learning. Every number traces directly back to the five signals below.

---

## Health scoring model

| Signal | Weight | Formula |
|---|---|---|
| Engagement | 25 | `min(logins_30d / 20, 1)` |
| Usage | 25 | `min(broadcasts_sent_30d / 8, 1)` |
| List growth | 20 | `1 if growth ≥ 5%, else max(0, (growth + 5) / 10)` |
| Support | 15 | `0 tickets → 1 · 1–2 → 0.66 · 3–4 → 0.33 · 5+ → 0` |
| Billing | 15 | `0 failures → 1 · 1 → 0.47 · 2+ → 0` |

**Score = round(Σ signal × weight × 100 / Σ weights)**

| Tier | Score |
|---|---|
| 🟢 Healthy | ≥ 75 |
| 🟡 Watch | 50 – 74 |
| 🔴 At risk | < 50 |

---

## Project structure

```
convertkit-dashboard/
├── app.py                            # Streamlit dashboard
├── scoring.py                        # Pure scoring functions (no Streamlit)
├── tests/
│   └── test_scoring.py              # pytest test suite
├── convertkit_synthetic_customers.csv
├── requirements.txt
└── README.md
```

---

## Setup

**Python 3.9+ required.**

```bash
# 1. (Recommended) Create a virtual environment
python -m venv .venv
source .venv/bin/activate        # macOS / Linux
# .venv\Scripts\activate         # Windows

# 2. Install dependencies
pip install -r requirements.txt
```

---

## Run the tests

```bash
pytest
```

Expected output: all tests pass.

---

## Run the app

```bash
streamlit run app.py
```

The dashboard opens at **http://localhost:8501** in your browser.

---

## Using the dashboard

| Feature | Where |
|---|---|
| Change signal weights live | Sidebar → "Signal weights" sliders |
| Adjust tier thresholds | Sidebar → "Tier thresholds" sliders |
| Upload your own data | Sidebar → "Upload your own CSV" |
| Download the call list | Sidebar → "Download call list (CSV)" |
| Mark outreach status | Table → "CS status" column (editable) |
| View signal breakdown | "Creator detail" panel → pick a creator |
| Reset to defaults | Sidebar → "Reset to defaults" button |

### CSV upload format

Upload any CSV that has the same columns as the sample data:

```
customer_id, creator_name, plan, mrr_usd, subscribers, tenure_months,
logins_30d, broadcasts_sent_30d, subscriber_growth_pct_30d,
support_tickets_30d, payment_failures_90d, days_since_last_login, churned_next_90d
```

The app validates column presence and shows a friendly error for missing columns.

---

## Sanity check (default weights, provided CSV)

With the 250-row sample CSV and default settings you should see approximately:

- ~125 Healthy, ~90 Watch, ~35 At risk
- ~87% of churned creators flagged as Watch or At risk (back-test KPI)

---

## Important notes

- **The dashboard flags; humans decide.** Suggested actions are playbook suggestions, not instructions.
- `churned_next_90d` is used only for the back-test KPI and churn-by-tier chart. It is not used in scoring.
- `scoring.py` has no Streamlit imports — it can be unit-tested and reused independently.
