"""Tests for Chapter 2 Unit 2 temporal analysis engine."""
from datetime import datetime, timedelta, timezone

from forecast import (
    ForecastPointRecord,
    ForecastSequence,
    ForecastIssue,
    ForecastIssueCode,
    parse_utc_datetime,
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
)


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
    """Create a forecast point record with thermal/risk data."""
    weather = {"temperature": temperature} if temperature is not None else {}
    
    thermal = {}
    if utci is not None:
        thermal["utci"] = {"value": utci, "category": "HIGH" if utci >= 32 else "MODERATE"}
    if wbgt is not None:
        thermal["wbgt"] = {"value": wbgt, "category": "HIGH" if wbgt >= 29.4 else "MODERATE"}
    if heat_index is not None:
        thermal["heat_index"] = {"value": heat_index, "category": "HIGH" if heat_index >= 32.2 else "MODERATE"}
    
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
    """Create a forecast sequence from points."""
    return ForecastSequence(
        points=points,
        issues=issues or [],
        expected_interval=timedelta(hours=1),
        usable_for_analysis=True,
    )


class TestTrendAnalysis:
    def test_rising_risk_trend(self):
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
    
    def test_rapid_escalation(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=20 + i * 15)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        assert assessment.risk_trend is not None
        assert assessment.risk_trend.direction == TrendDirection.RAPIDLY_RISING
        assert assessment.risk_trend.rate_of_change >= TemporalAnalysisEngine.RAPID_CHANGE_THRESHOLD
    
    def test_insufficient_data_for_trend(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [_make_point(retrieved + timedelta(hours=1), retrieved, risk_score=40.0)]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        assert assessment.risk_trend is not None
        assert assessment.risk_trend.direction == TrendDirection.INSUFFICIENT_DATA


class TestPeakDetection:
    def test_peak_detection(self):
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
        assert assessment.peak_risk.category == "HIGH"
    
    def test_correct_peak_timestamp(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        peak_time = retrieved + timedelta(hours=8)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=50 - abs(i - 8) * 5)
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
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=60.0)
            for i in range(5)
        ] + [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=20.0)
            for i in range(6, 10)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        # Gap should break the window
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


class TestPersistenceAnalysis:
    def test_short_duration_persistence(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=60.0)
            for i in range(2)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        assert assessment.persistence_category == PersistenceCategory.SHORT_DURATION
    
    def test_extended_persistence(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=60.0)
            for i in range(8)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        assert assessment.persistence_category == PersistenceCategory.EXTENDED
    
    def test_multi_day_persistence(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=60.0)
            for i in range(20)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        assert assessment.persistence_category == PersistenceCategory.MULTI_DAY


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
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=30 + i * 3)
            for i in range(10)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        assert assessment.escalation_status in [EscalationStatus.GRADUAL_ESCALATION, EscalationStatus.RAPID_ESCALATION]
    
    def test_rapid_escalation(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=20 + i * 10)
            for i in range(6)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        assert assessment.escalation_status == EscalationStatus.RAPID_ESCALATION
    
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


class TestNighttimeRecovery:
    def test_adequate_recovery(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        # Nighttime hours with cool temperatures
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, temperature=20.0)
            for i in range(24)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        assert assessment.nighttime_analysis.assessment == NighttimeRecovery.ADEQUATE_RECOVERY
    
    def test_poor_recovery(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        # Hot nighttime temperatures
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, temperature=28.0)
            for i in range(24)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        assert assessment.nighttime_analysis.assessment in [NighttimeRecovery.POOR_RECOVERY, NighttimeRecovery.SEVERE_RECOVERY_FAILURE]
    
    def test_repeated_hot_nights(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        # Multiple hot nights
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, temperature=27.0)
            for i in range(48)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        assert assessment.nighttime_analysis.repeated_hot_nights >= 1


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


class TestDataQuality:
    def test_confidence_reduction_from_poor_sequence(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(5)
        ]
        # Add sequence issues
        issues = [
            ForecastIssue(ForecastIssueCode.FORECAST_GAP, "Gap detected"),
        ]
        sequence = _make_sequence(points, issues)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        assert assessment.analysis_confidence in [AnalysisConfidence.MODERATE, AnalysisConfidence.LOW]
    
    def test_missing_metric_handling(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, temperature=30.0)  # No risk data
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        # Should still produce assessment but with lower confidence
        assert assessment is not None
        assert assessment.analysis_confidence == AnalysisConfidence.LOW
    
    def test_irregular_interval_handling(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i * 2), retrieved, risk_score=40.0)  # 2-hour intervals
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        # Should handle irregular intervals
        assert assessment is not None
        assert assessment.sequence_quality != "GOOD"


class TestScientificIntegrity:
    def test_model_derived_provenance_preserved(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        
        # Provenance should be preserved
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
        
        # Should not claim station observation
        warnings = "\n".join(assessment.warnings).lower()
        # Model-derived is the correct provenance
        assert "station" not in warnings or "model" in warnings


class TestPointLevelIndependence:
    def test_multiple_points_analyzed_independently(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        
        # Point A: high risk
        points_a = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=70.0, lat=28.576448, lon=77.18678)
            for i in range(5)
        ]
        sequence_a = _make_sequence(points_a)
        assessment_a = TemporalAnalysisEngine.analyze_sequence(sequence_a)
        
        # Point B: low risk
        points_b = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=20.0, lat=28.650000, lon=77.250000)
            for i in range(5)
        ]
        sequence_b = _make_sequence(points_b)
        assessment_b = TemporalAnalysisEngine.analyze_sequence(sequence_b)
        
        # Each point should have independent assessment
        assert assessment_a.peak_risk.peak_value != assessment_b.peak_risk.peak_value
        assert assessment_a.latitude != assessment_b.latitude


class TestBackwardCompatibility:
    def test_compatibility_with_existing_forecast_sequences(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        points = [
            _make_point(retrieved + timedelta(hours=i), retrieved, risk_score=40.0, utci=30.0, wbgt=28.0)
            for i in range(5)
        ]
        sequence = _make_sequence(points)
        
        # Should not break existing sequence structure
        assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
        assert sequence.points == points
        assert sequence.snapshot_id is not None


class TestIntegration:
    def test_complete_temporal_analysis(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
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
        
        # All components should be present
        assert assessment.risk_trend is not None
        assert assessment.peak_risk is not None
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
        
        # Should serialize without errors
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


class TestEdgeCases:
    def test_empty_sequence(self):
        sequence = _make_sequence([])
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
        
        # Should handle duplicates gracefully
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
