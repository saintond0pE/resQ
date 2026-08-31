"""
Tests for Chapter 2 Unit 2 — Forecast Temporal Analysis Engine.

Test design principles:
- Use assess_forecast_sequence (not _make_sequence helper with raw ForecastSequence)
  for tests that exercise interval/gap detection, so the real validation runs.
- Use _make_sequence helper only for tests that inject known issues explicitly or
  do not depend on automatic sequence validation.
- Test fixtures are sized so their rate-of-change genuinely matches the intended
  TrendDirection given the calibrated per-metric thresholds.
"""
from datetime import datetime, timedelta, timezone, date

from forecast import (
    ForecastPointRecord,
    ForecastSequence,
    ForecastIssue,
    ForecastIssueCode,
    parse_utc_datetime,
    assess_forecast_sequence,
)
from temporal import (
    TemporalAnalysisEngine,
    TrendDirection,
    EscalationStatus,
    NighttimeRecovery,
    PersistenceCategory,
    AnalysisConfidence,
    TrendAnalysis,
    PeakInfo,
    DangerousWindow,
    HeatEvent,
    NighttimeAnalysis,
    _to_ist_hour,
    _NIGHTTIME_IST_HOURS,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def _make_point(
    valid_at,
    retrieved_at,
    *,
    risk_score=None,
    utci=None,
    wbgt=None,
    heat_index=None,
    temperature=None,
    lat=28.576448,
    lon=77.18678,
):
    """Create a ForecastPointRecord with optional thermal/risk data."""
    weather = {"temperature": temperature} if temperature is not None else {}

    thermal = {}
    if utci is not None:
        thermal["utci"] = {"value": utci, "category": "HIGH" if utci >= 32 else "MODERATE"}
    if wbgt is not None:
        thermal["wbgt"] = {"value": wbgt, "category": "HIGH" if wbgt >= 29.4 else "MODERATE"}
    if heat_index is not None:
        thermal["heat_index"] = {
            "value": heat_index,
            "category": "HIGH" if heat_index >= 32.2 else "MODERATE",
        }

    risk = {}
    if risk_score is not None:
        risk["risk_score"] = risk_score
        risk["risk_class"] = "HIGH" if risk_score >= 50 else "MODERATE"
        risk["district_name"] = "Delhi"
        risk["state_id"] = "07"
        risk["state_name"] = "Delhi"

    return ForecastPointRecord(
        forecast_valid_at=valid_at,
        retrieved_at=retrieved_at,
        source="open-meteo",
        requested_latitude=28.6139,
        requested_longitude=77.2090,
        returned_latitude=lat,
        returned_longitude=lon,
        forecast_snapshot_id="retr:open-meteo:2026-08-30T10:00:00+00:00:28.576448:77.18678",
        forecast_horizon_hours=1.0,
        forecast_lineage_type="RETRIEVAL",
        weather=weather,
        thermal_result=thermal if thermal else None,
        risk_result=risk if risk else None,
        data_provenance={"weather": "MODEL_DERIVED"},
        district_id="07_001",
    )


def _make_sequence(points, issues=None):
    """
    Create a ForecastSequence directly from points.

    Use this helper when injecting known issues explicitly, or when the test
    does NOT need real interval/gap detection.  For tests that rely on
    automatic detection use assess_forecast_sequence() directly.
    """
    return ForecastSequence(
        points=points,
        issues=issues or [],
        expected_interval=timedelta(hours=1),
        usable_for_analysis=True,
    )


# ---------------------------------------------------------------------------
# Timezone helper tests
# ---------------------------------------------------------------------------

class TestTimezoneHelper:
    """Verify the IST conversion helper is correct."""

    def test_ist_offset_adds_5h30(self):
        # UTC 10:00 → IST 15:30
        utc_dt = _utc(2026, 8, 30, 10, 0, 0)
        assert _to_ist_hour(utc_dt) == 15

    def test_utc_1630_is_ist_2200(self):
        # IST nighttime starts at 22:00 IST = 16:30 UTC
        utc_dt = _utc(2026, 8, 30, 16, 30, 0)
        assert _to_ist_hour(utc_dt) == 22
        assert 22 in _NIGHTTIME_IST_HOURS

    def test_utc_0030_is_ist_0600(self):
        # IST nighttime ends at 06:00 IST = 00:30 UTC
        utc_dt = _utc(2026, 8, 31, 0, 30, 0)
        assert _to_ist_hour(utc_dt) == 6
        # IST 06:00 is NOT in nighttime window
        assert 6 not in _NIGHTTIME_IST_HOURS

    def test_utc_daytime_not_ist_night(self):
        # UTC 08:00 → IST 13:30 → NOT nighttime
        utc_dt = _utc(2026, 8, 30, 8, 0, 0)
        assert _to_ist_hour(utc_dt) not in _NIGHTTIME_IST_HOURS


# ---------------------------------------------------------------------------
# Trend analysis
# ---------------------------------------------------------------------------

class TestTrendAnalysis:
    def test_rising_risk_trend(self):
        """
        5 units/hour is below RAPID_CHANGE_THRESHOLD_RISK (10.0) → RISING.
        Points: 30, 35, 40, 45, 50 over 4 hours = 5.0 units/hour.
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=30 + i * 5)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.risk_trend is not None
        assert assessment.risk_trend.direction == TrendDirection.RISING
        assert assessment.risk_trend.start_value == 30.0
        assert assessment.risk_trend.end_value == 50.0
        assert assessment.risk_trend.rate_of_change > 0

    def test_falling_risk_trend(self):
        """
        -5 units/hour is above -RAPID_CHANGE_THRESHOLD_RISK → FALLING (not RAPIDLY_FALLING).
        Points: 60, 55, 50, 45, 40 over 4 hours = -5.0 units/hour.
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=60 - i * 5)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.risk_trend is not None
        assert assessment.risk_trend.direction == TrendDirection.FALLING
        assert assessment.risk_trend.rate_of_change < 0

    def test_stable_conditions(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.risk_trend is not None
        assert assessment.risk_trend.direction == TrendDirection.STABLE
        assert abs(assessment.risk_trend.rate_of_change) < 0.1

    def test_rapid_risk_escalation_trend(self):
        """
        15 units/hour exceeds RAPID_CHANGE_THRESHOLD_RISK (10.0) → RAPIDLY_RISING.
        Points: 20, 35, 50, 65, 80 over 4 hours = 15.0 units/hour.
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=20 + i * 15)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.risk_trend is not None
        assert assessment.risk_trend.direction == TrendDirection.RAPIDLY_RISING
        assert assessment.risk_trend.rate_of_change >= TemporalAnalysisEngine.RAPID_CHANGE_THRESHOLD_RISK

    def test_rapid_utci_trend_uses_thermal_threshold(self):
        """
        3.0 °C/hour exceeds RAPID_CHANGE_THRESHOLD_THERMAL (2.0) → RAPIDLY_RISING for UTCI.
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, utci=28 + i * 3)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.utci_trend is not None
        assert assessment.utci_trend.direction == TrendDirection.RAPIDLY_RISING
        assert assessment.utci_trend.rate_of_change >= TemporalAnalysisEngine.RAPID_CHANGE_THRESHOLD_THERMAL

    def test_gradual_utci_trend(self):
        """
        1.0 °C/hour is below RAPID_CHANGE_THRESHOLD_THERMAL → RISING (not RAPIDLY_RISING).
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, utci=28 + i * 1)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.utci_trend.direction == TrendDirection.RISING

    def test_insufficient_data_for_trend(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [_make_point(retrieved + timedelta(hours=1), retrieved, risk_score=40.0)]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.risk_trend is not None
        assert assessment.risk_trend.direction == TrendDirection.INSUFFICIENT_DATA

    def test_boundary_just_below_rapid_threshold(self):
        """Rate just below rapid threshold → RISING, not RAPIDLY_RISING."""
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        # rate = (30 + 4*9 - 30) / 4 = 9.0 units/hour < RAPID_CHANGE_THRESHOLD_RISK (10.0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=30 + i * 9)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.risk_trend.direction == TrendDirection.RISING

    def test_boundary_at_rapid_threshold(self):
        """Rate at or above rapid threshold → RAPIDLY_RISING."""
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        # rate = 10.1 units/hour > RAPID_CHANGE_THRESHOLD_RISK (10.0)
        points = [
            _make_point(
                retrieved + timedelta(hours=i),
                retrieved,
                risk_score=20 + i * 10.1,
            )
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.risk_trend.direction == TrendDirection.RAPIDLY_RISING


# ---------------------------------------------------------------------------
# Peak detection
# ---------------------------------------------------------------------------

class TestPeakDetection:
    def test_peak_detection_category(self):
        """
        Risk 70 is VERY_HIGH (≥70, <85). Test data generates peak at hour 4 = 70.
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=30 + i * 10)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.peak_risk is not None
        assert assessment.peak_risk.peak_value == 70.0
        assert assessment.peak_risk.peak_time == retrieved + timedelta(hours=4)
        assert assessment.peak_risk.category == "VERY_HIGH"

    def test_peak_category_high(self):
        """Risk score 65 → HIGH (≥50, <70)."""
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=25 + i * 10)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.peak_risk.peak_value == 65.0
        assert assessment.peak_risk.category == "HIGH"

    def test_correct_peak_timestamp(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        peak_time = retrieved + timedelta(hours=8)
        points = [
            _make_point(
                retrieved + timedelta(hours=i),
                retrieved,
                risk_score=50 - abs(i - 8) * 5,
            )
            for i in range(15)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.peak_risk is not None
        assert assessment.peak_risk.peak_time == peak_time

    def test_utci_peak_detection(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, utci=28 + i * 2)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.peak_utci is not None
        assert assessment.peak_utci.peak_value == 36.0
        assert assessment.peak_utci.category == "HIGH"

    def test_forecast_horizon_at_peak(self):
        """
        forecast_horizon_hours in PeakInfo must equal (peak_valid_at - retrieved_at).
        This must NOT be None — it was a stub in the original implementation.
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        # Peak is at hour 4 (valid_at = retrieved + 4h)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=30 + i * 10)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.peak_risk is not None
        assert assessment.peak_risk.forecast_horizon_hours is not None, (
            "forecast_horizon_hours must not be None (was a stub)"
        )
        # Peak is at retrieved + 4h → horizon = 4.0
        assert abs(assessment.peak_risk.forecast_horizon_hours - 4.0) < 0.01

    def test_forecast_horizon_for_early_valid_at(self):
        """
        Negative horizon is valid when valid_at is before retrieved_at (past hours
        in Open-Meteo series starting at 00:00 UTC).  Must not be None.
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        # valid_at BEFORE retrieved_at → negative horizon is expected and valid
        past_valid = _utc(2026, 8, 30, 6, 0, 0)
        points = [
            _make_point(past_valid + timedelta(hours=i), retrieved, risk_score=60.0 - i * 2)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        # Peak is at hour 0 (earliest valid_at) which is 4h BEFORE retrieved → -4h
        assert assessment.peak_risk is not None
        assert assessment.peak_risk.forecast_horizon_hours is not None
        assert assessment.peak_risk.forecast_horizon_hours < 0

    def test_forecast_horizon_is_retrieval_relative_not_model_run(self):
        """
        Verify the horizon is explicitly retrieval-relative by checking the
        to_dict output includes forecast_horizon_hours (not None or missing).
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0 + i * 5)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        d = assessment.to_dict()

        peak_dict = d["peak_analysis"]["peak_risk"]
        assert peak_dict is not None
        assert peak_dict["forecast_horizon_hours"] is not None


# ---------------------------------------------------------------------------
# Dangerous window detection
# ---------------------------------------------------------------------------

class TestDangerousWindowDetection:
    def test_dangerous_window_detection(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=60.0)
            for i in range(10)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert len(assessment.dangerous_windows) > 0
        assert assessment.dangerous_hours > 0
        assert assessment.dangerous_windows[0].condition == "HIGH_OR_ABOVE_RISK"

    def test_gap_breaks_continuity(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        # Hours 0-4: dangerous; hours 6-9: safe → gap at hour 5 breaks continuity
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=60.0)
            for i in range(5)
        ] + [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=20.0)
            for i in range(6, 10)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.dangerous_hours < 10  # Not all hours are dangerous

    def test_no_dangerous_conditions(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=20.0)
            for i in range(10)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert len(assessment.dangerous_windows) == 0
        assert assessment.dangerous_hours == 0


# ---------------------------------------------------------------------------
# Persistence analysis
# ---------------------------------------------------------------------------

class TestPersistenceAnalysis:
    def test_short_duration_persistence(self):
        """2 dangerous hours → SHORT_DURATION (consecutive < 3)."""
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=60.0)
            for i in range(2)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.persistence_category == PersistenceCategory.SHORT_DURATION

    def test_extended_persistence(self):
        """8 consecutive dangerous hours → EXTENDED (3 ≤ consecutive < 12)."""
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=60.0)
            for i in range(8)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.persistence_category == PersistenceCategory.EXTENDED

    def test_multi_day_persistence(self):
        """20 consecutive dangerous hours → MULTI_DAY (12 ≤ consecutive < 24)."""
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=60.0)
            for i in range(20)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.persistence_category == PersistenceCategory.MULTI_DAY


# ---------------------------------------------------------------------------
# Escalation detection
# ---------------------------------------------------------------------------

class TestEscalationDetection:
    def test_no_escalation(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(10)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.escalation_status == EscalationStatus.NO_ESCALATION

    def test_gradual_escalation(self):
        """30 + i*3 over 9h: start=30 (LOW), peak=57 (HIGH), time=9h → GRADUAL."""
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=30 + i * 3)
            for i in range(10)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.escalation_status in [
            EscalationStatus.GRADUAL_ESCALATION,
            EscalationStatus.RAPID_ESCALATION,
        ]

    def test_rapid_escalation(self):
        """
        20 + i*10 over 5h: start=20 (LOW), peak=70 (VERY_HIGH), time=5h.
        SEVERE requires EXTREME (≥85) within 6h; 70 is VERY_HIGH → RAPID.
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=20 + i * 10)
            for i in range(6)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.escalation_status == EscalationStatus.RAPID_ESCALATION

    def test_severe_escalation_requires_extreme(self):
        """
        SEVERE_ESCALATION requires reaching EXTREME (≥85) within SEVERE_ESCALATION_HOURS.
        20 + i*17 → hour 4 = 88 (EXTREME), time_to_peak = 4h ≤ 6h → SEVERE.
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(
                retrieved + timedelta(hours=i),
                retrieved,
                risk_score=min(100, 20 + i * 17),
            )
            for i in range(6)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.escalation_status == EscalationStatus.SEVERE_ESCALATION

    def test_time_to_peak_calculation(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=30 + i * 5)
            for i in range(10)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.time_to_peak_hours is not None
        assert assessment.time_to_peak_hours > 0


# ---------------------------------------------------------------------------
# Nighttime recovery — IST-aware
# ---------------------------------------------------------------------------

class TestNighttimeRecovery:
    def test_adequate_recovery(self):
        """
        24 hours starting at UTC 00:00.  IST hours: 5:30, 6:30 … 5:30 next day.
        IST nighttime (22:00–06:00) falls at UTC 16:30–00:30.
        UTC points at hours 17-24 (17,18,19,20,21,22,23) fall inside IST nighttime.
        Temperature 20°C < 22°C → ADEQUATE_RECOVERY.
        """
        retrieved = _utc(2026, 8, 30, 0, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, temperature=20.0)
            for i in range(24)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.nighttime_analysis.assessment == NighttimeRecovery.ADEQUATE_RECOVERY

    def test_poor_recovery(self):
        """
        28°C > 27°C → POOR_RECOVERY or SEVERE_RECOVERY_FAILURE for any hour
        that falls in IST nighttime.
        """
        retrieved = _utc(2026, 8, 30, 0, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, temperature=28.0)
            for i in range(24)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.nighttime_analysis.assessment in [
            NighttimeRecovery.POOR_RECOVERY,
            NighttimeRecovery.SEVERE_RECOVERY_FAILURE,
        ]

    def test_repeated_hot_nights(self):
        """48 hours of hot temps should cover at least 1 hot IST night."""
        retrieved = _utc(2026, 8, 30, 0, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, temperature=27.0)
            for i in range(48)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.nighttime_analysis.repeated_hot_nights >= 1

    def test_utc_daytime_only_yields_insufficient(self):
        """
        12 hours starting at UTC 10:00 → IST 15:30 to IST 03:30 next day.
        UTC 10:00–21:00 = IST 15:30–03:30.
        IST 22:00 = UTC 16:30 → points at UTC 17,18,19,20,21 ARE in IST nighttime.
        So this test verifies the IST window is used correctly.
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        # Only use hours 0-9 (UTC 10:00–19:00 = IST 15:30–00:30)
        # UTC 19 = IST 00:30 which is within IST nighttime (0 in _NIGHTTIME_IST_HOURS)
        # BUT UTC 10-16 is IST 15:30-21:30 — NOT nighttime.
        # UTC 17-19 → IST 22:30-00:30 → nighttime.  So some points ARE nighttime.
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, temperature=35.0)
            for i in range(10)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        # UTC 17 (IST 22:30), UTC 18 (IST 23:30), UTC 19 (IST 00:30) → nighttime
        # temp=35 > 27 → POOR or SEVERE
        # (UTC 10+7=17, 10+8=18, 10+9=19 → IST 22:30, 23:30, 00:30)
        assert assessment.nighttime_analysis.assessment in [
            NighttimeRecovery.POOR_RECOVERY,
            NighttimeRecovery.SEVERE_RECOVERY_FAILURE,
        ]

    def test_no_nighttime_data_gives_insufficient(self):
        """
        Daytime-only UTC window with no IST-nighttime hours → INSUFFICIENT_DATA.
        UTC 06:00–12:00 = IST 11:30–17:30: all daytime in IST.
        """
        retrieved = _utc(2026, 8, 30, 6, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, temperature=35.0)
            for i in range(7)   # UTC 06:00–12:00 → IST 11:30–17:30, no nighttime
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.nighttime_analysis.assessment == NighttimeRecovery.INSUFFICIENT_DATA

    def test_ist_nighttime_not_utc_nighttime(self):
        """
        Explicitly verify that IST nighttime is used, not UTC nighttime.
        UTC 02:00 = IST 07:30 → NOT nighttime in IST even though UTC hour 2 would be.
        UTC 18:00 = IST 23:30 → IS nighttime in IST.
        """
        # Point at UTC 02:00 (IST 07:30) — daytime in IST
        utc_02 = _utc(2026, 8, 30, 2, 0, 0)
        assert _to_ist_hour(utc_02) == 7
        assert 7 not in _NIGHTTIME_IST_HOURS  # UTC 02:00 is NOT IST nighttime

        # Point at UTC 18:00 (IST 23:30) — nighttime in IST
        utc_18 = _utc(2026, 8, 30, 18, 0, 0)
        assert _to_ist_hour(utc_18) == 23
        assert 23 in _NIGHTTIME_IST_HOURS    # UTC 18:00 IS IST nighttime


# ---------------------------------------------------------------------------
# Heat event detection
# ---------------------------------------------------------------------------

class TestHeatEventDetection:
    def test_heat_event_creation(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=70.0, temperature=38.0)
            for i in range(12)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert len(assessment.detected_events) > 0
        event = assessment.detected_events[0]
        assert event.start_time is not None
        assert event.end_time is not None
        assert event.duration_hours > 0

    def test_no_event_without_dangerous_conditions(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=20.0)
            for i in range(10)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert len(assessment.detected_events) == 0


# ---------------------------------------------------------------------------
# Data quality and sequence confidence
# ---------------------------------------------------------------------------

class TestDataQuality:
    def test_confidence_reduction_from_poor_sequence(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(5)
        ]
        issues = [
            ForecastIssue(ForecastIssueCode.FORECAST_GAP, "Gap detected"),
        ]
        sequence = _make_sequence(points, issues)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.analysis_confidence in [
            AnalysisConfidence.MODERATE,
            AnalysisConfidence.LOW,
        ]

    def test_missing_metric_handling(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, temperature=30.0)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment is not None
        assert assessment.analysis_confidence == AnalysisConfidence.LOW

    def test_irregular_interval_handling_via_assess_sequence(self):
        """
        Build the sequence through assess_forecast_sequence so that the real
        interval validation runs.  2-hour intervals trigger IRREGULAR_INTERVAL.
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i * 2), retrieved, risk_score=40.0)
            for i in range(5)
        ]
        sequence = assess_forecast_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        # Should handle irregular intervals
        assert assessment is not None
        assert assessment.sequence_quality != "GOOD"

    def test_irregular_interval_flag_present(self):
        """
        Verify that assess_forecast_sequence does flag IRREGULAR_INTERVAL for
        2-hour intervals when the expected interval is 1 hour.
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i * 2), retrieved, risk_score=40.0)
            for i in range(5)
        ]
        sequence = assess_forecast_sequence(points)
        issue_codes = {issue.code for issue in sequence.issues}
        assert ForecastIssueCode.IRREGULAR_INTERVAL in issue_codes


# ---------------------------------------------------------------------------
# Sequence confidence — short sequences
# ---------------------------------------------------------------------------

class TestSequenceConfidence:
    def test_empty_sequence_yields_insufficient(self):
        sequence = ForecastSequence(
            points=[],
            issues=[],
            expected_interval=timedelta(hours=1),
            usable_for_analysis=False,
        )
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        assert assessment.analysis_confidence == AnalysisConfidence.INSUFFICIENT

    def test_single_point_yields_low_confidence(self):
        """
        A single-point sequence has no temporal evidence for trends or peaks.
        Confidence must be LOW regardless of data quality.
        """
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [_make_point(retrieved + timedelta(hours=1), retrieved, risk_score=40.0)]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.analysis_confidence == AnalysisConfidence.LOW
        assert assessment.record_count == 1

    def test_two_points_yields_low_confidence(self):
        """2 points < MIN_TREND_POINTS (3) → LOW confidence."""
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(2)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.analysis_confidence == AnalysisConfidence.LOW

    def test_three_to_five_points_yield_moderate_or_high(self):
        """3–5 points with no issues and full metrics → MODERATE (below HIGH threshold)."""
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.analysis_confidence == AnalysisConfidence.MODERATE

    def test_six_plus_points_high_confidence(self):
        """≥ 6 points, full metrics, no issues → HIGH confidence."""
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(8)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.analysis_confidence == AnalysisConfidence.HIGH

    def test_gap_issue_caps_at_moderate(self):
        """Gap issue should cap confidence at MODERATE even with many points."""
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(10)
        ]
        issues = [ForecastIssue(ForecastIssueCode.FORECAST_GAP, "Gap detected")]
        sequence = _make_sequence(points, issues)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.analysis_confidence in [
            AnalysisConfidence.MODERATE,
            AnalysisConfidence.LOW,
        ]


# ---------------------------------------------------------------------------
# Scientific integrity
# ---------------------------------------------------------------------------

class TestScientificIntegrity:
    def test_model_derived_provenance_preserved(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.source == "open-meteo"
        assert assessment.forecast_lineage_type == "RETRIEVAL"

    def test_no_station_observation_claims(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        warnings = "\n".join(assessment.warnings).lower()
        assert "station" not in warnings or "model" in warnings

    def test_nighttime_analysis_not_physiological(self):
        """Nighttime analysis explanation must not claim physiological recovery."""
        retrieved = _utc(2026, 8, 30, 0, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, temperature=28.0)
            for i in range(24)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        explanation = assessment.nighttime_analysis.explanation.lower()
        # Should mention environmental/cooling, NOT individual physiology
        assert "sleep" not in explanation
        assert "body" not in explanation
        assert "physiological" not in explanation

    def test_ist_timezone_note_in_output(self):
        """to_dict must document the IST timezone assumption."""
        retrieved = _utc(2026, 8, 30, 0, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        d = assessment.to_dict()

        assert "timezone_note" in d["nighttime_recovery"]
        assert "IST" in d["nighttime_recovery"]["timezone_note"]

    def test_forecast_lineage_not_model_run(self):
        """Lineage type must be 'RETRIEVAL', never 'MODEL_RUN'."""
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.forecast_lineage_type == "RETRIEVAL"
        assert "MODEL_RUN" not in assessment.forecast_lineage_type


# ---------------------------------------------------------------------------
# Point-level independence
# ---------------------------------------------------------------------------

class TestPointLevelIndependence:
    def test_multiple_points_analyzed_independently(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)

        points_a = [
            _make_point(
                retrieved + timedelta(hours=i),
                retrieved,
                risk_score=70.0,
                lat=28.576448,
                lon=77.18678,
            )
            for i in range(5)
        ]
        sequence_a = _make_sequence(points_a)
        assessment_a = TemporalAnalysisEngine.analyze_sequence(sequence_a)

        points_b = [
            _make_point(
                retrieved + timedelta(hours=i),
                retrieved,
                risk_score=20.0,
                lat=28.650000,
                lon=77.250000,
            )
            for i in range(5)
        ]
        sequence_b = _make_sequence(points_b)
        assessment_b = TemporalAnalysisEngine.analyze_sequence(sequence_b)

        assert assessment_a.peak_risk.peak_value != assessment_b.peak_risk.peak_value
        assert assessment_a.latitude != assessment_b.latitude


# ---------------------------------------------------------------------------
# Backward compatibility
# ---------------------------------------------------------------------------

class TestBackwardCompatibility:
    def test_compatibility_with_existing_forecast_sequences(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(
                retrieved + timedelta(hours=i),
                retrieved,
                risk_score=40.0,
                utci=30.0,
                wbgt=28.0,
            )
            for i in range(5)
        ]
        sequence = _make_sequence(points)

        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        assert sequence.points == points
        assert sequence.snapshot_id is not None


# ---------------------------------------------------------------------------
# Integration
# ---------------------------------------------------------------------------

class TestIntegration:
    def test_complete_temporal_analysis(self):
        """
        12 hourly points starting at UTC 06:00.
        IST hour range: 11:30–23:30.
        UTC 17 (IST 22:30) and UTC 18 (IST 23:30) fall inside IST nighttime,
        so nighttime analysis is NOT insufficient.
        """
        retrieved = _utc(2026, 8, 30, 6, 0, 0)   # start early enough for IST night coverage
        points = [
            _make_point(
                retrieved + timedelta(hours=i),
                retrieved,
                risk_score=30 + i * 8,
                utci=28 + i * 2,
                wbgt=26 + i * 1.5,
                temperature=32 + i * 1,
            )
            for i in range(12)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.risk_trend is not None
        assert assessment.peak_risk is not None
        assert assessment.peak_risk.forecast_horizon_hours is not None  # Not a stub
        assert assessment.escalation_status != EscalationStatus.INSUFFICIENT_DATA
        assert assessment.nighttime_analysis.assessment != NighttimeRecovery.INSUFFICIENT_DATA
        assert assessment.analysis_confidence != AnalysisConfidence.INSUFFICIENT
        assert len(assessment.primary_forecast_drivers) > 0
        assert assessment.temporal_summary is not None

    def test_serialization_to_dict(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        result_dict = assessment.to_dict()
        assert result_dict is not None
        assert "identity" in result_dict
        assert "trend_analysis" in result_dict
        assert "peak_analysis" in result_dict
        assert "persistence" in result_dict
        assert "escalation" in result_dict
        assert "nighttime_recovery" in result_dict
        assert "heat_events" in result_dict
        assert "quality" in result_dict
        assert "explainability" in result_dict


# ---------------------------------------------------------------------------
# Edge cases
# ---------------------------------------------------------------------------

class TestEdgeCases:
    def test_empty_sequence(self):
        sequence = ForecastSequence(
            points=[],
            issues=[],
            expected_interval=timedelta(hours=1),
            usable_for_analysis=False,
        )
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.analysis_confidence == AnalysisConfidence.INSUFFICIENT
        assert assessment.record_count == 0

    def test_single_point_sequence(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [_make_point(retrieved + timedelta(hours=1), retrieved, risk_score=40.0)]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.analysis_confidence == AnalysisConfidence.LOW
        assert assessment.record_count == 1

    def test_duplicate_timestamp_handling(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        valid_time = retrieved + timedelta(hours=1)
        points = [
            _make_point(valid_time, retrieved, risk_score=40.0),
            _make_point(valid_time, retrieved, risk_score=45.0),
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment is not None

    def test_all_missing_metrics(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved)  # No metrics
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)

        assert assessment.analysis_confidence == AnalysisConfidence.LOW
        assert assessment.risk_trend.direction == TrendDirection.INSUFFICIENT_DATA
