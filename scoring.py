"""
scoring.py – Pure, transparent rules-based health scoring for ConvertKit creators.
No ML, no side effects: every function takes plain values and returns plain values.
"""

from __future__ import annotations

import pandas as pd

# ---------------------------------------------------------------------------
# Default weights (must sum to 100)
# ---------------------------------------------------------------------------
DEFAULT_WEIGHTS = {
    "engagement": 25,
    "usage": 25,
    "list_growth": 20,
    "support": 15,
    "billing": 15,
}

# Default tier thresholds
DEFAULT_HEALTHY_THRESHOLD = 75
DEFAULT_WATCH_THRESHOLD = 50


# ---------------------------------------------------------------------------
# Individual signal scorers  (each returns a float in [0, 1])
# ---------------------------------------------------------------------------

def score_engagement(logins_30d: float) -> float:
    """Engagement signal: logins in the last 30 days (max 20 for full score)."""
    return min(logins_30d / 20.0, 1.0)


def score_usage(broadcasts_sent_30d: float) -> float:
    """Usage signal: broadcasts sent in the last 30 days (max 8 for full score)."""
    return min(broadcasts_sent_30d / 8.0, 1.0)


def score_list_growth(subscriber_growth_pct_30d: float) -> float:
    """List growth signal: ≥5 % = perfect, below that interpolates down to –5 %."""
    if subscriber_growth_pct_30d >= 5.0:
        return 1.0
    return max(0.0, (subscriber_growth_pct_30d + 5.0) / 10.0)


def score_support(support_tickets_30d: int) -> float:
    """Support signal: fewer open tickets is better."""
    t = int(support_tickets_30d)
    if t == 0:
        return 1.0
    if t <= 2:
        return 0.66
    if t <= 4:
        return 0.33
    return 0.0


def score_billing(payment_failures_90d: int) -> float:
    """Billing signal: payment failures in the last 90 days."""
    f = int(payment_failures_90d)
    if f == 0:
        return 1.0
    if f == 1:
        return 0.47
    return 0.0


# ---------------------------------------------------------------------------
# Composite health score
# ---------------------------------------------------------------------------

def compute_health_score(
    logins_30d: float,
    broadcasts_sent_30d: float,
    subscriber_growth_pct_30d: float,
    support_tickets_30d: int,
    payment_failures_90d: int,
    weights: dict[str, float] | None = None,
) -> dict:
    """
    Returns a dict with keys:
      score (int 0-100), tier (str), main_issue (str), suggested_action (str),
      sub_scores (dict of signal -> float 0-1),
      weighted_points (dict of signal -> float, points earned out of weight),
      points_lost (dict of signal -> float).
    """
    if weights is None:
        weights = DEFAULT_WEIGHTS

    sub_scores = {
        "engagement": score_engagement(logins_30d),
        "usage": score_usage(broadcasts_sent_30d),
        "list_growth": score_list_growth(subscriber_growth_pct_30d),
        "support": score_support(support_tickets_30d),
        "billing": score_billing(payment_failures_90d),
    }

    total_weight = sum(weights.values())
    weighted_sum = sum(sub_scores[k] * weights[k] for k in sub_scores)
    score = round(weighted_sum * 100 / total_weight)

    return dict(score=score, sub_scores=sub_scores, weights=weights)


def assign_tier(score: int, healthy_threshold: int = DEFAULT_HEALTHY_THRESHOLD,
                watch_threshold: int = DEFAULT_WATCH_THRESHOLD) -> str:
    if score >= healthy_threshold:
        return "Healthy"
    if score >= watch_threshold:
        return "Watch"
    return "At risk"


PLAYBOOK = {
    "engagement": "Send a quick-win check-in email and offer a 15-minute onboarding refresh call.",
    "usage": "Share a ready-made broadcast template and a 2-week content calendar; book a strategy call.",
    "list_growth": "Review landing pages and forms; suggest a lead magnet or Creator Network recommendation swap.",
    "support": "Escalate to a senior support agent; resolve open issues first.",
    "billing": "Send a friendly card-update reminder; offer annual billing if cash flow is the issue.",
}


def get_main_issue_and_action(sub_scores: dict, weights: dict, tier: str) -> tuple[str, str]:
    """Return (main_issue_label, suggested_action) based on the weakest signal.
    All tiers receive a suggestion — Healthy creators get a proactive tip."""
    # Points lost = weight * (1 - signal_score)
    points_lost = {k: weights[k] * (1.0 - sub_scores[k]) for k in sub_scores}
    main_issue = max(points_lost, key=points_lost.get)
    return main_issue, PLAYBOOK[main_issue]


# ---------------------------------------------------------------------------
# DataFrame-level scoring
# ---------------------------------------------------------------------------

REQUIRED_COLUMNS = [
    "customer_id", "creator_name", "plan", "mrr_usd", "subscribers",
    "tenure_months", "logins_30d", "broadcasts_sent_30d",
    "subscriber_growth_pct_30d", "support_tickets_30d",
    "payment_failures_90d", "days_since_last_login", "churned_next_90d",
]


def score_dataframe(
    df: pd.DataFrame,
    weights: dict[str, float] | None = None,
    healthy_threshold: int = DEFAULT_HEALTHY_THRESHOLD,
    watch_threshold: int = DEFAULT_WATCH_THRESHOLD,
) -> pd.DataFrame:
    """Add score/tier/main_issue/suggested_action columns to a copy of df."""
    if weights is None:
        weights = DEFAULT_WEIGHTS

    rows = []
    for _, row in df.iterrows():
        result = compute_health_score(
            logins_30d=row["logins_30d"],
            broadcasts_sent_30d=row["broadcasts_sent_30d"],
            subscriber_growth_pct_30d=row["subscriber_growth_pct_30d"],
            support_tickets_30d=row["support_tickets_30d"],
            payment_failures_90d=row["payment_failures_90d"],
            weights=weights,
        )
        tier = assign_tier(result["score"], healthy_threshold, watch_threshold)
        main_issue, action = get_main_issue_and_action(result["sub_scores"], weights, tier)
        rows.append({
            "score": result["score"],
            "tier": tier,
            "main_issue": main_issue,
            "suggested_action": action,
            # sub-scores for detail view
            "ss_engagement": result["sub_scores"]["engagement"],
            "ss_usage": result["sub_scores"]["usage"],
            "ss_list_growth": result["sub_scores"]["list_growth"],
            "ss_support": result["sub_scores"]["support"],
            "ss_billing": result["sub_scores"]["billing"],
        })

    scored = pd.DataFrame(rows, index=df.index)
    return pd.concat([df, scored], axis=1)
