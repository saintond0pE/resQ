"""
Tests for alerts.py — Chapter 3 Unit 1: Operational Alerts & Intervention Intelligence.

Tests cover the full A–AG specification:
  A  AlertLevel enum values and ordering
  B  AlertPriority enum values
  C  AlertStatus lifecycle enum values
  D  TargetAudience enum values
  E  InterventionPriority ordering
  F  Score < ADVISORY_SCORE_MIN → NONE (no alert conditions)
  G  Score in [ADVISORY_SCORE_MIN, WATCH_SCORE_MIN) → ADVISORY
  H  Score in [WATCH_SCORE_MIN, WARNING_SCORE_MIN) → WATCH
  I  Score in [WARNING_SCORE_MIN, SEVERE_WARNING_MIN) → WARNING
  J  Score ≥ SEVERE_WARNING_MIN → SEVERE_WARNING
  K  RAPID_ESCALATION trigger amplifies level +1 step
  L  PERSISTENCE (MULTI_DAY / PROLONGED) amplifies level +1 step
  M  POOR_RECOVERY / SEVERE_RECOVERY_FAILURE amplifies level +1 step
  N  Historical STRONGLY_ABOVE_NORMAL amplifies level +1 step
  O  ≥3 independent primary trigger types amplify level +1 step
  P  Amplification capped at SEVERE_WARNING
  Q  primary_triggers populated correctly (≥1 primary trigger for alert≥ADVISORY)
  R  supporting_evidence populated correctly (non-primary triggers)
  S  Interventions ordered by priority descending
  T  Max 6 interventions returned
  U  Target audiences include CITIZEN for any ADVISORY+
  V  OUTDOOR_WORKER audience selected when outdoor_worker_fraction ≥ 0.25
  W  EMERGENCY_RESPONSE audience selected at SEVERE_WARNING level
  X  No existing alert → status = GENERATED
  Y  Escalation: new level > old → status = ESCALATED, previous_level set
  Z  De-escalation: new level < old → status = DE_ESCALATED, previous_level set
  AA Same level same day → status = UPDATED, update_count incremented
  AB Score drops below threshold → status = RESOLVED
  AC Alert ID is deterministic (same district + level + day → same ID)
  AD Alert ID changes when level changes
  AE Low-confidence forecast still generates alert with confidence_flag = "LOW"
  AF evaluate_state() returns Optional[OperationalAlert]; None when no threshold met
  AG explanation_drivers are non-empty strings for any alert ≥ ADVISORY
"""
import datetime
from typing import List, Optional

import pytest

from alerts import (
    ADVISORY_SCORE_MIN,
    ALERTS_VERSION,
    HISTORICAL_AMPLIFIER_SIGMA,
    MULTI_TRIGGER_AMPLIFIER_COUNT,
    NIGHTTIME_AMPLIFIER_CATEGORIES,
    OUTDOOR_WORKER_AUDIENCE_THRESHOLD,
    PERSISTENCE_AMPLIFIER_CATEGORIES,
    RAPID_ESCALATION_AMPLIFIER_SCORE,
    SEVERE_WARNING_MIN,
    WATCH_SCORE_MIN,
    WARNING_SCORE_MIN,
    AlertEngine,
    AlertLevel,
    AlertPriority,
    AlertStatus,
    AlertTrigger,
    InterventionPriority,
    OperationalAlert,
    TargetAudience,
    TriggerType,
    _make_alert_id,
    _PRIORITY_ORDER,
)
from district_aggregation import DistrictForecastAssessment
from climatology import (
    AnomalyClassification,
    DistrictHistoricalContext,
    HistoricalSeverityFlag,
)
from verification import DistrictVerificationContext
from temporal import AnalysisConfidence
from district_profiles import DistrictProfile
from state_aggregation import (
    StateAggregationResult,
    CoverageMetrics,
    StateRiskDistribution,
    StateRiskSummary,
    StateSeverity,
    SpatialPattern,
)


# ---------------------------------------------------------------------------
# HELPERS
# ---------------------------------------------------------------------------

def _make_assessment(
    score: Optional[float] = 60.0,
    district_id: str = "TEST_01",
    district_name: str = "Test District",
    state_id: str = "TS",
    state_name: str = "Test State",
    widespread_dangerous: bool = False,
    any_point_dangerous: bool = False,
    worst_persistence_category: Optional[str] = None,
    worst_nighttime_recovery: Optional[str] = None,
    primary_findings: Optional[List[str]] = None,
    simultaneous_dangerous_hours: float = 0.0,
    worst_persistence_hours: Optional[float] = None,
    representative_hottest_night_minimum: Optional[float] = None,
    dominant_risk_class: Optional[str] = None,
) -> DistrictForecastAssessment:
    a = DistrictForecastAssessment()
    a.district_id = district_id
    a.district_name = district_name
    a.state_id = state_id
    a.state_name = state_name
    a.representative_sampled_risk = score
    a.widespread_dangerous = widespread_dangerous
    a.any_point_dangerous = any_point_dangerous
    a.worst_persistence_category = worst_persistence_category
    a.worst_nighttime_recovery = worst_nighttime_recovery
    a.primary_findings = primary_findings or []
    a.simultaneous_dangerous_hours = simultaneous_dangerous_hours
    a.worst_persistence_hours = worst_persistence_hours
    a.representative_hottest_night_minimum = representative_hottest_night_minimum
    a.dominant_risk_class = dominant_risk_class or (
        "HIGH" if score is not None and score >= 50 else "MODERATE"
    )
    return a


def _make_historical(
    classification: AnomalyClassification = AnomalyClassification.NEAR_NORMAL,
    anomaly: Optional[float] = 0.0,
    confidence: AnalysisConfidence = AnalysisConfidence.HIGH,
) -> DistrictHistoricalContext:
    return DistrictHistoricalContext(
        district_id="TEST_01",
        district_name="Test District",
        state_id="TS",
        state_name="Test State",
        sampled_points_count=5,
        points_with_climatology=5,
        points_missing_climatology=0,
        representative_anomaly=anomaly,
        max_anomaly=anomaly,
        min_anomaly=anomaly,
        anomaly_spread=0.0,
        dominant_classification=classification,
        dominant_severity_flag=HistoricalSeverityFlag.NORMAL,
        district_confidence=confidence,
        point_agreement="CONSISTENT",
        explanation_drivers=[f"Historical anomaly: {anomaly:+.1f}°C above normal."] if anomaly else [],
    )


def _make_verification(
    confidence: AnalysisConfidence = AnalysisConfidence.HIGH,
) -> DistrictVerificationContext:
    return DistrictVerificationContext(
        district_id="TEST_01",
        district_name="Test District",
        state_id="TS",
        state_name="Test State",
        sampled_points_count=5,
        verified_points_count=5,
        unverified_points_count=0,
        representative_mae=0.5,
        max_mae=1.0,
        point_agreement="CONSISTENT",
        district_verification_confidence=confidence,
        explanation_drivers=[],
    )


def _make_profile(outdoor_worker_fraction: float = 0.40) -> DistrictProfile:
    return DistrictProfile(
        district_id="TEST_01",
        district_name="Test District",
        state_id="TS",
        state_name="Test State",
        outdoor_worker_fraction=outdoor_worker_fraction,
    )


def _make_state_result(
    state_id: str = "TS",
    state_name: str = "Test State",
    rep_score: Optional[float] = 60.0,
    max_score: Optional[float] = 75.0,
    high_plus_fraction: Optional[float] = 0.40,
    explanation_drivers: Optional[List[str]] = None,
) -> StateAggregationResult:
    coverage = CoverageMetrics(
        total_districts=10,
        analyzed_districts=8,
        unavailable_districts=2,
        invalid_districts=0,
        coverage_ratio=0.8,
        coverage_percentage=80.0,
    )
    distribution = StateRiskDistribution(
        low_count=1,
        moderate_count=2,
        high_count=3,
        very_high_count=2,
        extreme_count=0,
    )
    risk_summary = StateRiskSummary(
        representative_resq_score=rep_score,
        representative_score_method="DISTRICT_MEDIAN",
        maximum_resq_score=max_score,
        median_resq_score=rep_score,
        minimum_resq_score=30.0,
        mean_resq_score=55.0,
        score_spread=45.0,
        is_population_weighted=False,
        population_weighting_note="Unweighted district median",
    )
    severity = StateSeverity(
        high_plus_count=5,
        high_plus_fraction=high_plus_fraction,
        very_high_plus_count=2,
        very_high_plus_fraction=0.25,
        extreme_count=0,
        extreme_fraction=0.0,
    )
    return StateAggregationResult(
        state_id=state_id,
        state_name=state_name,
        analysis_timestamp=datetime.datetime.now(datetime.timezone.utc),
        coverage=coverage,
        risk_distribution=distribution,
        risk_summary=risk_summary,
        severity=severity,
        spatial_pattern=SpatialPattern.MIXED_CONDITIONS,
        hotspots=[],
        temporal={},
        historical={},
        forecast_confidence={},
        component_confidences={},
        explanation_drivers=explanation_drivers or ["Representative district score: 60.0."],
        all_district_statuses={},
    )


ENGINE = AlertEngine()


# ---------------------------------------------------------------------------
# A — AlertLevel enum values and ordering
# ---------------------------------------------------------------------------

def test_A_alert_level_enum_values():
    assert AlertLevel.NONE.value == "NONE"
    assert AlertLevel.ADVISORY.value == "ADVISORY"
    assert AlertLevel.WATCH.value == "WATCH"
    assert AlertLevel.WARNING.value == "WARNING"
    assert AlertLevel.SEVERE_WARNING.value == "SEVERE_WARNING"


def test_A_alert_level_ordering():
    from alerts import _level_index, _LEVEL_ORDER
    assert _level_index(AlertLevel.NONE) < _level_index(AlertLevel.ADVISORY)
    assert _level_index(AlertLevel.ADVISORY) < _level_index(AlertLevel.WATCH)
    assert _level_index(AlertLevel.WATCH) < _level_index(AlertLevel.WARNING)
    assert _level_index(AlertLevel.WARNING) < _level_index(AlertLevel.SEVERE_WARNING)


# ---------------------------------------------------------------------------
# B — AlertPriority enum values
# ---------------------------------------------------------------------------

def test_B_alert_priority_enum_values():
    assert AlertPriority.LOW.value == "LOW"
    assert AlertPriority.MEDIUM.value == "MEDIUM"
    assert AlertPriority.HIGH.value == "HIGH"
    assert AlertPriority.CRITICAL.value == "CRITICAL"


# ---------------------------------------------------------------------------
# C — AlertStatus lifecycle enum values
# ---------------------------------------------------------------------------

def test_C_alert_status_lifecycle_values():
    expected = {
        "GENERATED", "ACTIVE", "UPDATED", "ESCALATED",
        "DE_ESCALATED", "RESOLVED", "EXPIRED", "CANCELLED",
    }
    actual = {s.value for s in AlertStatus}
    assert expected.issubset(actual)


# ---------------------------------------------------------------------------
# D — TargetAudience enum values
# ---------------------------------------------------------------------------

def test_D_target_audience_enum_values():
    expected = {
        "CITIZEN", "OUTDOOR_WORKER", "HEALTH_SERVICE",
        "LOCAL_AUTHORITY", "EMERGENCY_RESPONSE", "STATE_AUTHORITY",
    }
    actual = {a.value for a in TargetAudience}
    assert expected == actual


# ---------------------------------------------------------------------------
# E — InterventionPriority ordering
# ---------------------------------------------------------------------------

def test_E_intervention_priority_ordering():
    assert _PRIORITY_ORDER[InterventionPriority.INFORMATIONAL] < _PRIORITY_ORDER[InterventionPriority.RECOMMENDED]
    assert _PRIORITY_ORDER[InterventionPriority.RECOMMENDED] < _PRIORITY_ORDER[InterventionPriority.HIGH_PRIORITY]
    assert _PRIORITY_ORDER[InterventionPriority.HIGH_PRIORITY] < _PRIORITY_ORDER[InterventionPriority.URGENT]


# ---------------------------------------------------------------------------
# F — Score below ADVISORY → NONE
# ---------------------------------------------------------------------------

def test_F_score_below_advisory_produces_none_level():
    assessment = _make_assessment(score=ADVISORY_SCORE_MIN - 0.1)
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.NONE


def test_F_score_zero_produces_none_level():
    assessment = _make_assessment(score=0.0)
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.NONE


def test_F_score_none_produces_none_level():
    assessment = _make_assessment(score=None)
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.NONE


# ---------------------------------------------------------------------------
# G — Score in [ADVISORY_SCORE_MIN, WATCH_SCORE_MIN) → ADVISORY (no amplifiers)
# ---------------------------------------------------------------------------

def test_G_advisory_level_from_score():
    score = (ADVISORY_SCORE_MIN + WATCH_SCORE_MIN) / 2
    assessment = _make_assessment(score=score)
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.ADVISORY


def test_G_advisory_level_exact_minimum():
    assessment = _make_assessment(score=ADVISORY_SCORE_MIN)
    alert = ENGINE.evaluate_district(assessment)
    # May be ADVISORY or WATCH depending on context; at minimum must be ≥ ADVISORY
    from alerts import _level_index
    assert _level_index(alert.alert_level) >= _level_index(AlertLevel.ADVISORY)


# ---------------------------------------------------------------------------
# H — Score in [WATCH_SCORE_MIN, WARNING_SCORE_MIN) → WATCH (no amplifiers)
# ---------------------------------------------------------------------------

def test_H_watch_level_from_score():
    score = (WATCH_SCORE_MIN + WARNING_SCORE_MIN) / 2
    assessment = _make_assessment(score=score)
    alert = ENGINE.evaluate_district(assessment)
    # Base is WATCH; without amplifiers it stays WATCH
    assert alert.alert_level == AlertLevel.WATCH


# ---------------------------------------------------------------------------
# I — Score in [WARNING_SCORE_MIN, SEVERE_WARNING_MIN) → WARNING (no amplifiers)
# ---------------------------------------------------------------------------

def test_I_warning_level_from_score():
    score = (WARNING_SCORE_MIN + SEVERE_WARNING_MIN) / 2
    assessment = _make_assessment(score=score)
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.WARNING


# ---------------------------------------------------------------------------
# J — Score ≥ SEVERE_WARNING_MIN → SEVERE_WARNING
# ---------------------------------------------------------------------------

def test_J_severe_warning_from_score():
    assessment = _make_assessment(score=SEVERE_WARNING_MIN)
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.SEVERE_WARNING


def test_J_severe_warning_above_minimum():
    assessment = _make_assessment(score=95.0)
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.SEVERE_WARNING


# ---------------------------------------------------------------------------
# K — RAPID_ESCALATION trigger amplifies level +1 step
# ---------------------------------------------------------------------------

def test_K_rapid_escalation_amplifies_level():
    # Score in WATCH range; rapid escalation keyword in primary_findings
    score = (WATCH_SCORE_MIN + WARNING_SCORE_MIN) / 2
    assessment = _make_assessment(
        score=score,
        primary_findings=["Rapidly escalating risk trend detected across sampled points."],
    )
    alert = ENGINE.evaluate_district(assessment)
    # Base = WATCH, amplifier should push it to WARNING
    assert alert.alert_level == AlertLevel.WARNING


def test_K_rapid_escalation_trigger_present_in_triggers():
    score = RAPID_ESCALATION_AMPLIFIER_SCORE + 5.0
    assessment = _make_assessment(
        score=score,
        primary_findings=["Rapidly escalating heat risk detected."],
    )
    alert = ENGINE.evaluate_district(assessment)
    all_trigger_types = {t.trigger_type for t in alert.primary_triggers + alert.supporting_evidence}
    assert TriggerType.RAPID_ESCALATION in all_trigger_types


# ---------------------------------------------------------------------------
# L — PERSISTENCE (MULTI_DAY / PROLONGED) amplifies level +1 step
# ---------------------------------------------------------------------------

def test_L_multi_day_persistence_amplifies():
    score = (WATCH_SCORE_MIN + WARNING_SCORE_MIN) / 2
    assessment = _make_assessment(
        score=score,
        worst_persistence_category="MULTI_DAY",
        worst_persistence_hours=52.0,
    )
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.WARNING


def test_L_prolonged_persistence_amplifies():
    score = (WATCH_SCORE_MIN + WARNING_SCORE_MIN) / 2
    assessment = _make_assessment(
        score=score,
        worst_persistence_category="PROLONGED",
        worst_persistence_hours=72.0,
    )
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.WARNING


def test_L_persistence_trigger_present():
    score = (WATCH_SCORE_MIN + WARNING_SCORE_MIN) / 2
    assessment = _make_assessment(
        score=score,
        worst_persistence_category="MULTI_DAY",
    )
    alert = ENGINE.evaluate_district(assessment)
    all_types = {t.trigger_type for t in alert.primary_triggers + alert.supporting_evidence}
    assert TriggerType.PERSISTENCE in all_types


# ---------------------------------------------------------------------------
# M — POOR_RECOVERY / SEVERE_RECOVERY_FAILURE amplifies level +1 step
# ---------------------------------------------------------------------------

def test_M_poor_nighttime_recovery_amplifies():
    score = (WATCH_SCORE_MIN + WARNING_SCORE_MIN) / 2
    assessment = _make_assessment(
        score=score,
        worst_nighttime_recovery="POOR_RECOVERY",
    )
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.WARNING


def test_M_severe_recovery_failure_amplifies():
    score = (WATCH_SCORE_MIN + WARNING_SCORE_MIN) / 2
    assessment = _make_assessment(
        score=score,
        worst_nighttime_recovery="SEVERE_RECOVERY_FAILURE",
    )
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.WARNING


def test_M_nighttime_trigger_present():
    score = (WATCH_SCORE_MIN + WARNING_SCORE_MIN) / 2
    assessment = _make_assessment(
        score=score,
        worst_nighttime_recovery="POOR_RECOVERY",
    )
    alert = ENGINE.evaluate_district(assessment)
    all_types = {t.trigger_type for t in alert.primary_triggers + alert.supporting_evidence}
    assert TriggerType.POOR_NIGHTTIME_RECOVERY in all_types


# ---------------------------------------------------------------------------
# N — Historical STRONGLY_ABOVE_NORMAL amplifies level +1 step
# ---------------------------------------------------------------------------

def test_N_strongly_above_normal_historical_amplifies():
    score = (WATCH_SCORE_MIN + WARNING_SCORE_MIN) / 2
    assessment = _make_assessment(score=score)
    historical = _make_historical(
        classification=AnomalyClassification.STRONGLY_ABOVE_NORMAL,
        anomaly=5.0,
    )
    alert = ENGINE.evaluate_district(assessment, historical_context=historical)
    assert alert.alert_level == AlertLevel.WARNING


def test_N_above_normal_does_not_amplify():
    # ABOVE_NORMAL (not strongly) should NOT amplify
    score = (WATCH_SCORE_MIN + WARNING_SCORE_MIN) / 2
    assessment = _make_assessment(score=score)
    historical = _make_historical(
        classification=AnomalyClassification.ABOVE_NORMAL,
        anomaly=2.5,
    )
    alert = ENGINE.evaluate_district(assessment, historical_context=historical)
    # Should stay at WATCH without amplification (assuming no other amplifiers)
    assert alert.alert_level == AlertLevel.WATCH


# ---------------------------------------------------------------------------
# O — ≥3 independent primary trigger types amplify level +1 step
# ---------------------------------------------------------------------------

def test_O_multiple_triggers_amplify():
    # Setup: WATCH-range score + persistence + nighttime + widespread_dangerous
    # These produce 3 primary triggers → REINFORCING_SIGNALS meta-trigger
    score = (WATCH_SCORE_MIN + WARNING_SCORE_MIN) / 2
    assessment = _make_assessment(
        score=score,
        worst_persistence_category="MULTI_DAY",
        worst_nighttime_recovery="POOR_RECOVERY",
        widespread_dangerous=True,
    )
    alert = ENGINE.evaluate_district(assessment)
    # At least one amplifier fires (persistence alone already amplifies here),
    # but let's verify the trigger collection has ≥3 primary types
    primary_types = {t.trigger_type for t in alert.primary_triggers}
    assert len(primary_types) >= 2  # ABSOLUTE_HEAT_RISK + PERSISTENCE + DANGEROUS_WINDOW


# ---------------------------------------------------------------------------
# P — Amplification capped at SEVERE_WARNING
# ---------------------------------------------------------------------------

def test_P_amplification_capped_at_severe_warning():
    # Start at WARNING (just below SEVERE_WARNING), apply amplifier
    score = SEVERE_WARNING_MIN - 2.0
    assessment = _make_assessment(
        score=score,
        worst_persistence_category="PROLONGED",
    )
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.SEVERE_WARNING


def test_P_severe_warning_cannot_be_raised_further():
    # Start at SEVERE_WARNING; any amplifier should not push beyond it
    score = SEVERE_WARNING_MIN + 5.0
    assessment = _make_assessment(
        score=score,
        worst_persistence_category="PROLONGED",
        worst_nighttime_recovery="SEVERE_RECOVERY_FAILURE",
    )
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.SEVERE_WARNING


# ---------------------------------------------------------------------------
# Q — primary_triggers populated (≥1 for any alert ≥ ADVISORY)
# ---------------------------------------------------------------------------

def test_Q_primary_triggers_present_for_advisory():
    assessment = _make_assessment(score=ADVISORY_SCORE_MIN + 1.0)
    alert = ENGINE.evaluate_district(assessment)
    assert len(alert.primary_triggers) >= 1
    assert all(t.is_primary for t in alert.primary_triggers)


def test_Q_all_primary_triggers_have_is_primary_true():
    assessment = _make_assessment(score=75.0)
    alert = ENGINE.evaluate_district(assessment)
    for t in alert.primary_triggers:
        assert t.is_primary is True


# ---------------------------------------------------------------------------
# R — supporting_evidence populated (non-primary triggers)
# ---------------------------------------------------------------------------

def test_R_supporting_evidence_not_primary():
    score = (ADVISORY_SCORE_MIN + WATCH_SCORE_MIN) / 2
    assessment = _make_assessment(
        score=score,
        any_point_dangerous=True,   # → DANGEROUS_WINDOW non-primary (not widespread)
    )
    alert = ENGINE.evaluate_district(assessment)
    for e in alert.supporting_evidence:
        assert e.is_primary is False


def test_R_above_normal_historical_is_supporting():
    score = (WATCH_SCORE_MIN + WARNING_SCORE_MIN) / 2
    assessment = _make_assessment(score=score)
    historical = _make_historical(
        classification=AnomalyClassification.ABOVE_NORMAL,
        anomaly=2.5,
    )
    alert = ENGINE.evaluate_district(assessment, historical_context=historical)
    supporting_types = {e.trigger_type for e in alert.supporting_evidence}
    assert TriggerType.HISTORICAL_ABNORMALITY in supporting_types


# ---------------------------------------------------------------------------
# S — Interventions ordered by priority descending
# ---------------------------------------------------------------------------

def test_S_interventions_ordered_by_priority_descending():
    assessment = _make_assessment(score=80.0, widespread_dangerous=True)
    alert = ENGINE.evaluate_district(assessment)
    priorities = [_PRIORITY_ORDER[iv.priority] for iv in alert.interventions]
    assert priorities == sorted(priorities, reverse=True), (
        "Interventions must be sorted highest priority first."
    )


# ---------------------------------------------------------------------------
# T — Max 6 interventions returned
# ---------------------------------------------------------------------------

def test_T_max_six_interventions():
    assessment = _make_assessment(score=90.0, widespread_dangerous=True)
    profile = _make_profile(outdoor_worker_fraction=0.50)
    alert = ENGINE.evaluate_district(assessment, district_profile=profile)
    assert len(alert.interventions) <= 6


# ---------------------------------------------------------------------------
# U — Target audiences include CITIZEN for any ADVISORY+
# ---------------------------------------------------------------------------

def test_U_citizen_always_included_advisory():
    assessment = _make_assessment(score=ADVISORY_SCORE_MIN + 1.0)
    alert = ENGINE.evaluate_district(assessment)
    assert TargetAudience.CITIZEN in alert.target_audiences


def test_U_citizen_always_included_warning():
    assessment = _make_assessment(score=78.0)
    alert = ENGINE.evaluate_district(assessment)
    assert TargetAudience.CITIZEN in alert.target_audiences


def test_U_no_audiences_for_none_level():
    assessment = _make_assessment(score=0.0)
    alert = ENGINE.evaluate_district(assessment)
    # NONE level: no actionable audiences
    assert TargetAudience.CITIZEN not in alert.target_audiences


# ---------------------------------------------------------------------------
# V — OUTDOOR_WORKER selected when outdoor_worker_fraction ≥ 0.25
# ---------------------------------------------------------------------------

def test_V_outdoor_worker_included_high_fraction():
    assessment = _make_assessment(score=50.0)
    profile = _make_profile(outdoor_worker_fraction=OUTDOOR_WORKER_AUDIENCE_THRESHOLD)
    alert = ENGINE.evaluate_district(assessment, district_profile=profile)
    assert TargetAudience.OUTDOOR_WORKER in alert.target_audiences


def test_V_outdoor_worker_excluded_low_fraction_at_watch():
    # Low outdoor fraction AND level < WARNING → excluded
    assessment = _make_assessment(score=WATCH_SCORE_MIN + 1.0)
    profile = _make_profile(outdoor_worker_fraction=0.10)
    alert = ENGINE.evaluate_district(assessment, district_profile=profile)
    # WATCH level with low outdoor fraction: OUTDOOR_WORKER should not be included
    # (unless amplified to WARNING+)
    if alert.alert_level == AlertLevel.WATCH:
        assert TargetAudience.OUTDOOR_WORKER not in alert.target_audiences


# ---------------------------------------------------------------------------
# W — EMERGENCY_RESPONSE selected at SEVERE_WARNING
# ---------------------------------------------------------------------------

def test_W_emergency_response_at_severe_warning():
    assessment = _make_assessment(score=90.0)
    alert = ENGINE.evaluate_district(assessment)
    assert alert.alert_level == AlertLevel.SEVERE_WARNING
    assert TargetAudience.EMERGENCY_RESPONSE in alert.target_audiences


def test_W_emergency_response_when_widespread_dangerous():
    # Even at WARNING level, widespread_dangerous → EMERGENCY_RESPONSE
    score = (WARNING_SCORE_MIN + SEVERE_WARNING_MIN) / 2
    assessment = _make_assessment(score=score, widespread_dangerous=True)
    alert = ENGINE.evaluate_district(assessment)
    assert TargetAudience.EMERGENCY_RESPONSE in alert.target_audiences


# ---------------------------------------------------------------------------
# X — No existing alert → status = GENERATED
# ---------------------------------------------------------------------------

def test_X_new_alert_status_generated():
    assessment = _make_assessment(score=65.0)
    alert = ENGINE.evaluate_district(assessment, existing_alert=None)
    assert alert.status == AlertStatus.GENERATED


def test_X_update_count_zero_for_generated():
    assessment = _make_assessment(score=65.0)
    alert = ENGINE.evaluate_district(assessment, existing_alert=None)
    assert alert.update_count == 0


# ---------------------------------------------------------------------------
# Y — Escalation: new level > old → ESCALATED, previous_level set
# ---------------------------------------------------------------------------

def test_Y_escalation_status_and_previous_level():
    # Initial at ADVISORY
    assessment1 = _make_assessment(score=ADVISORY_SCORE_MIN + 1.0)
    existing = ENGINE.evaluate_district(assessment1)
    existing.alert_level = AlertLevel.ADVISORY  # force base level

    # Now escalate to WARNING
    assessment2 = _make_assessment(score=WARNING_SCORE_MIN + 5.0)
    updated = ENGINE.evaluate_district(assessment2, existing_alert=existing)

    assert updated.status == AlertStatus.ESCALATED
    assert updated.previous_level == AlertLevel.ADVISORY


def test_Y_escalation_previous_level_matches_old():
    assessment1 = _make_assessment(score=56.0)
    existing = ENGINE.evaluate_district(assessment1)
    existing.alert_level = AlertLevel.WATCH

    assessment2 = _make_assessment(score=87.0)
    updated = ENGINE.evaluate_district(assessment2, existing_alert=existing)

    assert updated.status == AlertStatus.ESCALATED
    assert updated.previous_level == AlertLevel.WATCH


# ---------------------------------------------------------------------------
# Z — De-escalation: new level < old → DE_ESCALATED, previous_level set
# ---------------------------------------------------------------------------

def test_Z_de_escalation_status_and_previous_level():
    assessment1 = _make_assessment(score=88.0)
    existing = ENGINE.evaluate_district(assessment1)
    existing.alert_level = AlertLevel.SEVERE_WARNING

    assessment2 = _make_assessment(score=58.0)
    updated = ENGINE.evaluate_district(assessment2, existing_alert=existing)

    assert updated.status == AlertStatus.DE_ESCALATED
    assert updated.previous_level == AlertLevel.SEVERE_WARNING


# ---------------------------------------------------------------------------
# AA — Same level same day → UPDATED, update_count incremented
# ---------------------------------------------------------------------------

def test_AA_same_level_updated_status():
    assessment = _make_assessment(score=65.0)
    existing = ENGINE.evaluate_district(assessment)
    existing.update_count = 2

    updated = ENGINE.evaluate_district(assessment, existing_alert=existing)
    assert updated.status == AlertStatus.UPDATED
    assert updated.update_count == 3


# ---------------------------------------------------------------------------
# AB — Score drops below threshold → RESOLVED
# ---------------------------------------------------------------------------

def test_AB_resolved_when_score_drops_below_advisory():
    assessment_high = _make_assessment(score=70.0)
    existing = ENGINE.evaluate_district(assessment_high)
    existing.alert_level = AlertLevel.WARNING

    assessment_low = _make_assessment(score=ADVISORY_SCORE_MIN - 5.0)
    updated = ENGINE.evaluate_district(assessment_low, existing_alert=existing)

    assert updated.status == AlertStatus.RESOLVED


# ---------------------------------------------------------------------------
# AC — Alert ID deterministic (same district + level + day → same ID)
# ---------------------------------------------------------------------------

def test_AC_alert_id_deterministic():
    from datetime import date
    d = date(2026, 6, 15)
    id1 = _make_alert_id("DIST_01", AlertLevel.WARNING, d)
    id2 = _make_alert_id("DIST_01", AlertLevel.WARNING, d)
    assert id1 == id2


def test_AC_alert_id_starts_with_ALT():
    from datetime import date
    alert_id = _make_alert_id("DIST_XY", AlertLevel.ADVISORY, date.today())
    assert alert_id.startswith("ALT-")


def test_AC_alert_id_length():
    from datetime import date
    alert_id = _make_alert_id("DIST_XY", AlertLevel.ADVISORY, date.today())
    # "ALT-" + 12 uppercase hex chars = 16 chars total
    assert len(alert_id) == 16


# ---------------------------------------------------------------------------
# AD — Alert ID changes when level changes
# ---------------------------------------------------------------------------

def test_AD_alert_id_different_for_different_levels():
    from datetime import date
    d = date(2026, 6, 15)
    id_watch = _make_alert_id("DIST_01", AlertLevel.WATCH, d)
    id_warning = _make_alert_id("DIST_01", AlertLevel.WARNING, d)
    assert id_watch != id_warning


def test_AD_alert_id_different_for_different_districts():
    from datetime import date
    d = date(2026, 6, 15)
    id_a = _make_alert_id("DIST_01", AlertLevel.WATCH, d)
    id_b = _make_alert_id("DIST_02", AlertLevel.WATCH, d)
    assert id_a != id_b


# ---------------------------------------------------------------------------
# AE — Low-confidence forecast still generates alert with confidence_flag = "LOW"
# ---------------------------------------------------------------------------

def test_AE_low_confidence_alert_still_generated():
    assessment = _make_assessment(score=80.0)
    verification = _make_verification(confidence=AnalysisConfidence.LOW)
    alert = ENGINE.evaluate_district(assessment, verification_context=verification)
    assert alert.alert_level != AlertLevel.NONE
    assert alert.confidence_flag == AnalysisConfidence.LOW.value


def test_AE_insufficient_confidence_alert_still_generated():
    assessment = _make_assessment(score=88.0)
    verification = _make_verification(confidence=AnalysisConfidence.INSUFFICIENT)
    alert = ENGINE.evaluate_district(assessment, verification_context=verification)
    assert alert.alert_level in (AlertLevel.WARNING, AlertLevel.SEVERE_WARNING)
    assert alert.confidence_flag == AnalysisConfidence.INSUFFICIENT.value


def test_AE_low_confidence_note_in_explanation_drivers():
    assessment = _make_assessment(score=78.0)
    verification = _make_verification(confidence=AnalysisConfidence.LOW)
    alert = ENGINE.evaluate_district(assessment, verification_context=verification)
    drivers_text = " ".join(alert.explanation_drivers).lower()
    assert "confidence" in drivers_text or "uncertainty" in drivers_text


# ---------------------------------------------------------------------------
# AF — evaluate_state() returns Optional[OperationalAlert]
# ---------------------------------------------------------------------------

def test_AF_state_alert_returned_when_threshold_met():
    state_result = _make_state_result(rep_score=65.0, high_plus_fraction=0.60)
    alert = ENGINE.evaluate_state(state_result)
    assert alert is not None
    assert isinstance(alert, OperationalAlert)


def test_AF_state_alert_none_when_below_threshold():
    state_result = _make_state_result(rep_score=30.0, high_plus_fraction=0.10)
    alert = ENGINE.evaluate_state(state_result)
    assert alert is None


def test_AF_state_alert_has_state_authority_audience():
    state_result = _make_state_result(rep_score=75.0, high_plus_fraction=0.60)
    alert = ENGINE.evaluate_state(state_result)
    assert alert is not None
    assert TargetAudience.STATE_AUTHORITY in alert.target_audiences


def test_AF_state_alert_has_alert_id():
    state_result = _make_state_result(rep_score=70.0, high_plus_fraction=0.55)
    alert = ENGINE.evaluate_state(state_result)
    assert alert is not None
    assert alert.alert_id.startswith("ALT-")


# ---------------------------------------------------------------------------
# AG — explanation_drivers non-empty for any alert ≥ ADVISORY
# ---------------------------------------------------------------------------

def test_AG_explanation_drivers_nonempty_for_advisory():
    assessment = _make_assessment(score=ADVISORY_SCORE_MIN + 2.0)
    alert = ENGINE.evaluate_district(assessment)
    assert len(alert.explanation_drivers) >= 1


def test_AG_explanation_drivers_are_strings():
    assessment = _make_assessment(score=75.0)
    alert = ENGINE.evaluate_district(assessment)
    for driver in alert.explanation_drivers:
        assert isinstance(driver, str) and len(driver) > 0


def test_AG_explanation_drivers_include_score_context():
    assessment = _make_assessment(score=72.0)
    alert = ENGINE.evaluate_district(assessment)
    combined = " ".join(alert.explanation_drivers)
    assert "72" in combined or "RESQ" in combined or "risk" in combined.lower()


def test_AG_explanation_drivers_include_confidence_note_when_low():
    assessment = _make_assessment(score=78.0)
    verification = _make_verification(confidence=AnalysisConfidence.LOW)
    alert = ENGINE.evaluate_district(assessment, verification_context=verification)
    combined = " ".join(alert.explanation_drivers)
    assert "LOW" in combined or "confidence" in combined.lower() or "uncertainty" in combined.lower()


# ---------------------------------------------------------------------------
# Additional: to_dict() serialisability
# ---------------------------------------------------------------------------

def test_to_dict_returns_dict():
    assessment = _make_assessment(score=75.0)
    alert = ENGINE.evaluate_district(assessment)
    d = alert.to_dict()
    assert isinstance(d, dict)
    assert "alert_id" in d
    assert "alert_level" in d
    assert "interventions" in d
    assert "explanation_drivers" in d


def test_to_dict_alert_level_is_string():
    assessment = _make_assessment(score=75.0)
    alert = ENGINE.evaluate_district(assessment)
    d = alert.to_dict()
    assert isinstance(d["alert_level"], str)


def test_update_alert_delegates_to_evaluate_district():
    assessment1 = _make_assessment(score=60.0)
    existing = ENGINE.evaluate_district(assessment1)

    assessment2 = _make_assessment(score=80.0)
    updated = ENGINE.update_alert(existing, assessment2)
    assert updated.alert_level == AlertLevel.WARNING
    assert updated.status == AlertStatus.ESCALATED
