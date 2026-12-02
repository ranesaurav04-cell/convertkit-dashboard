"""
Tests for scoring.py – covers every signal's edge cases and tier cutoffs.
Run with: pytest
"""

import pytest
from scoring import (
    score_engagement,
    score_usage,
    score_list_growth,
    score_support,
    score_billing,
    compute_health_score,
    assign_tier,
    get_main_issue_and_action,
    DEFAULT_WEIGHTS,
    DEFAULT_HEALTHY_THRESHOLD,
    DEFAULT_WATCH_THRESHOLD,
)


# ---------------------------------------------------------------------------
# score_engagement
# ---------------------------------------------------------------------------

class TestScoreEngagement:
    def test_zero_logins(self):
        assert score_engagement(0) == 0.0

    def test_max_logins_exact(self):
        assert score_engagement(20) == 1.0

    def test_above_max_capped(self):
        assert score_engagement(50) == 1.0

    def test_mid_value(self):
        assert score_engagement(10) == pytest.approx(0.5)

    def test_fractional_logins(self):
        assert score_engagement(5) == pytest.approx(0.25)


# ---------------------------------------------------------------------------
# score_usage
# ---------------------------------------------------------------------------

class TestScoreUsage:
    def test_zero_broadcasts(self):
        assert score_usage(0) == 0.0

    def test_max_broadcasts_exact(self):
        assert score_usage(8) == 1.0

    def test_above_max_capped(self):
        assert score_usage(100) == 1.0

    def test_mid_value(self):
        assert score_usage(4) == pytest.approx(0.5)

    def test_fractional(self):
        assert score_usage(2) == pytest.approx(0.25)


# ---------------------------------------------------------------------------
# score_list_growth
# ---------------------------------------------------------------------------

class TestScoreListGrowth:
    def test_at_or_above_5pct(self):
        assert score_list_growth(5.0) == 1.0

    def test_well_above_5pct(self):
        assert score_list_growth(20.0) == 1.0

    def test_zero_growth(self):
        # (0 + 5) / 10 = 0.5
        assert score_list_growth(0.0) == pytest.approx(0.5)

    def test_minus_5pct(self):
        # floor: (−5 + 5) / 10 = 0
        assert score_list_growth(-5.0) == pytest.approx(0.0)

    def test_below_minus_5pct_clamped(self):
        assert score_list_growth(-10.0) == 0.0

    def test_midpoint_between_0_and_5(self):
        # (2.5 + 5) / 10 = 0.75
        assert score_list_growth(2.5) == pytest.approx(0.75)


# ---------------------------------------------------------------------------
# score_support
# ---------------------------------------------------------------------------

class TestScoreSupport:
    def test_zero_tickets(self):
        assert score_support(0) == 1.0

    def test_one_ticket(self):
        assert score_support(1) == pytest.approx(0.66)

    def test_two_tickets(self):
        assert score_support(2) == pytest.approx(0.66)

    def test_three_tickets(self):
        assert score_support(3) == pytest.approx(0.33)

    def test_four_tickets(self):
        assert score_support(4) == pytest.approx(0.33)

    def test_five_tickets(self):
        assert score_support(5) == 0.0

    def test_many_tickets(self):
        assert score_support(100) == 0.0


# ---------------------------------------------------------------------------
# score_billing
# ---------------------------------------------------------------------------

class TestScoreBilling:
    def test_zero_failures(self):
        assert score_billing(0) == 1.0

    def test_one_failure(self):
        assert score_billing(1) == pytest.approx(0.47)

    def test_two_failures(self):
        assert score_billing(2) == 0.0

    def test_many_failures(self):
        assert score_billing(10) == 0.0


# ---------------------------------------------------------------------------
# compute_health_score
# ---------------------------------------------------------------------------

class TestComputeHealthScore:
    def test_perfect_creator_scores_100(self):
        result = compute_health_score(
            logins_30d=20,
            broadcasts_sent_30d=8,
            subscriber_growth_pct_30d=5.0,
            support_tickets_30d=0,
            payment_failures_90d=0,
        )
        assert result["score"] == 100

    def test_zero_activity_scores_low(self):
        result = compute_health_score(
            logins_30d=0,
            broadcasts_sent_30d=0,
            subscriber_growth_pct_30d=-10.0,
            support_tickets_30d=5,
            payment_failures_90d=2,
        )
        assert result["score"] == 0

    def test_custom_weights_respected(self):
        # Only engagement matters
        weights = {"engagement": 100, "usage": 0, "list_growth": 0, "support": 0, "billing": 0}
        result = compute_health_score(
            logins_30d=10,
            broadcasts_sent_30d=0,
            subscriber_growth_pct_30d=-10.0,
            support_tickets_30d=5,
            payment_failures_90d=2,
            weights=weights,
        )
        assert result["score"] == 50  # engagement = 10/20 = 0.5 → 50

    def test_sub_scores_present(self):
        result = compute_health_score(20, 8, 5.0, 0, 0)
        for key in ("engagement", "usage", "list_growth", "support", "billing"):
            assert key in result["sub_scores"]


# ---------------------------------------------------------------------------
# assign_tier
# ---------------------------------------------------------------------------

class TestAssignTier:
    def test_healthy_at_threshold(self):
        assert assign_tier(75) == "Healthy"

    def test_healthy_above_threshold(self):
        assert assign_tier(100) == "Healthy"

    def test_watch_at_lower_threshold(self):
        assert assign_tier(50) == "Watch"

    def test_watch_just_below_healthy(self):
        assert assign_tier(74) == "Watch"

    def test_at_risk_below_watch(self):
        assert assign_tier(49) == "At risk"

    def test_at_risk_zero(self):
        assert assign_tier(0) == "At risk"

    def test_custom_thresholds(self):
        assert assign_tier(60, healthy_threshold=70, watch_threshold=40) == "Watch"
        assert assign_tier(39, healthy_threshold=70, watch_threshold=40) == "At risk"
        assert assign_tier(70, healthy_threshold=70, watch_threshold=40) == "Healthy"


# ---------------------------------------------------------------------------
# get_main_issue_and_action
# ---------------------------------------------------------------------------

class TestGetMainIssueAndAction:
    def test_healthy_still_gets_a_suggestion(self):
        # Even a Healthy creator gets a proactive tip based on their weakest signal
        sub_scores = {"engagement": 1.0, "usage": 1.0, "list_growth": 0.5,
                      "support": 1.0, "billing": 1.0}
        issue, action = get_main_issue_and_action(sub_scores, DEFAULT_WEIGHTS, "Healthy")
        assert issue == "list_growth"
        assert action != ""

    def test_billing_dominates(self):
        # billing completely failed, all others perfect
        sub_scores = {"engagement": 1.0, "usage": 1.0, "list_growth": 1.0,
                      "support": 1.0, "billing": 0.0}
        issue, action = get_main_issue_and_action(sub_scores, DEFAULT_WEIGHTS, "At risk")
        assert issue == "billing"
        assert "card" in action.lower()

    def test_engagement_dominates(self):
        sub_scores = {"engagement": 0.0, "usage": 1.0, "list_growth": 1.0,
                      "support": 1.0, "billing": 1.0}
        issue, action = get_main_issue_and_action(sub_scores, DEFAULT_WEIGHTS, "Watch")
        assert issue == "engagement"
        assert "check-in" in action.lower()

    def test_support_dominates(self):
        sub_scores = {"engagement": 1.0, "usage": 1.0, "list_growth": 1.0,
                      "support": 0.0, "billing": 1.0}
        issue, action = get_main_issue_and_action(sub_scores, DEFAULT_WEIGHTS, "Watch")
        assert issue == "support"
        assert "escalate" in action.lower()
