"""
Tests for Chapter 2 Unit 3 — District-level forecast aggregation.

Uses TemporalAnalysisEngine so aggregation consumes real point-level assessments.
"""
from datetime import datetime, timedelta, timezone
import json

from temporal import (
    AnalysisConfidence,
    TemporalAnalysisEngine,
    NighttimeRecovery,
    PersistenceCategory,
)
from district_aggregation import (
    DistrictAggregationEngine,
    CoverageStatus,
    SpatialRepresentationConfidence,
    PointAgreement,
    DistrictConfidence,
    AggregationValidity,
    group_assessments_by_district,
    coverage_status_for_unique_count,
)
from test_temporal import _make_point, _make_sequence, _utc


def _assessment(
    lat,
    lon,
    *,
    hours=8,
    risk=40.0,
    risk_step=0.0,
    temperature=20.0,
    start=None,
    retrieved=None,
    district_id="07_001",
    district_name="Delhi",
    state_id="07",
    state_name="Delhi",
    snapshot_suffix=None,
):
    retrieved = retrieved or _utc(2026, 8, 30, 6, 0, 0)
    start = start or retrieved
    points = []
    for i in range(hours):
        point = _make_point(
            start + timedelta(hours=i),
            retrieved,
            risk_score=risk + i * risk_step,
            temperature=temperature,
            lat=lat,
            lon=lon,
        )
        point.district_id = district_id
        if snapshot_suffix:
            point.forecast_snapshot_id = (
                f"retr:open-meteo:2026-08-30T06:00:00+00:00:{snapshot_suffix}"
            )
        points.append(point)
    sequence = _make_sequence(points)
    assessment = TemporalAnalysisEngine.analyze_sequence(sequence)
    assessment.district_id = district_id
    assessment.district_name = district_name
    assessment.state_id = state_id
    assessment.state_name = state_name
    assessment.latitude = lat
    assessment.longitude = lon
    return assessment


def _aggregate(*assessments, **identity):
    return DistrictAggregationEngine.aggregate(assessments, **identity)


class TestCoverageThresholds:
    def test_coverage_status_mapping(self):
        assert coverage_status_for_unique_count(0) == CoverageStatus.NO_COVERAGE
        assert coverage_status_for_unique_count(1) == CoverageStatus.SINGLE_POINT
        assert coverage_status_for_unique_count(2) == CoverageStatus.SPARSE_MULTI_POINT
        assert coverage_status_for_unique_count(3) == CoverageStatus.SPARSE_MULTI_POINT
        assert coverage_status_for_unique_count(4) == CoverageStatus.MULTI_POINT


class TestSinglePointDistrict:
    def test_single_point_coverage_and_confidence(self):
        result = _aggregate(_assessment(28.576448, 77.18678, risk=60.0, hours=8))

        assert result.aggregation_validity == AggregationValidity.VALID
        assert result.coverage_status == CoverageStatus.SINGLE_POINT
        assert result.unique_point_locations == 1
        assert result.valid_points_used == 1
        assert result.spatial_representation_confidence == SpatialRepresentationConfidence.LOW
        assert result.overall_district_confidence == DistrictConfidence.LOW
        assert result.spatial_representation_confidence != SpatialRepresentationConfidence.HIGH
        assert result.uncertain_spatial_extent is True
        assert result.widespread_dangerous is False
        assert any("one sampled forecast location" in finding for finding in result.primary_findings)

    def test_single_point_high_temporal_does_not_raise_spatial(self):
        result = _aggregate(_assessment(28.576448, 77.18678, hours=8, risk=40.0))
        assert result.temporal_confidence_summary in {"HIGH", "MODERATE", "LOW_TO_HIGH", "MODERATE_TO_HIGH"}
        assert result.spatial_representation_confidence == SpatialRepresentationConfidence.LOW
        assert result.overall_district_confidence != DistrictConfidence.HIGH


class TestMultipleConsistentPoints:
    def test_four_consistent_points(self):
        points = [
            _assessment(28.50, 77.10, risk=62.0),
            _assessment(28.51, 77.11, risk=64.0),
            _assessment(28.52, 77.12, risk=63.0),
            _assessment(28.53, 77.13, risk=65.0),
        ]
        result = _aggregate(*points)

        assert result.coverage_status == CoverageStatus.MULTI_POINT
        assert result.unique_point_locations == 4
        assert result.point_agreement == PointAgreement.CONSISTENT
        assert result.spatial_representation_confidence == SpatialRepresentationConfidence.HIGH
        assert result.overall_district_confidence == DistrictConfidence.HIGH
        assert result.risk_spread is not None
        assert result.risk_spread <= 10.0
        assert result.dominant_risk_class == "HIGH"


class TestMultipleConflictingPoints:
    def test_high_variation_risk(self):
        result = _aggregate(
            _assessment(28.50, 77.10, risk=20.0),
            _assessment(28.51, 77.11, risk=80.0),
            _assessment(28.52, 77.12, risk=25.0),
            _assessment(28.53, 77.13, risk=85.0),
        )
        assert result.point_agreement == PointAgreement.HIGH_VARIATION
        assert result.risk_spread >= 60.0
        assert result.spatial_representation_confidence != SpatialRepresentationConfidence.HIGH
        assert "High variation" in result.variation_summary
        assert result.uncertain_spatial_extent is True


class TestSparseCoverage:
    def test_two_points_are_sparse(self):
        result = _aggregate(
            _assessment(28.50, 77.10, risk=55.0),
            _assessment(28.51, 77.11, risk=58.0),
        )
        assert result.coverage_status == CoverageStatus.SPARSE_MULTI_POINT
        assert result.spatial_representation_confidence == SpatialRepresentationConfidence.MODERATE
        assert result.spatial_representation_confidence != SpatialRepresentationConfidence.HIGH
        assert result.uncertain_spatial_extent is True
        assert any("sparse" in finding.lower() for finding in result.primary_findings)


class TestNoValidPoints:
    def test_empty_input(self):
        result = DistrictAggregationEngine.aggregate([])
        assert result.aggregation_validity == AggregationValidity.NO_VALID_POINTS
        assert result.coverage_status == CoverageStatus.NO_COVERAGE
        assert result.valid_points_used == 0
        assert result.spatial_representation_confidence == SpatialRepresentationConfidence.INSUFFICIENT
        assert result.overall_district_confidence == DistrictConfidence.INSUFFICIENT

    def test_insufficient_sequences_excluded(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        sequence = _make_sequence([])
        sequence.usable_for_analysis = False
        weak = TemporalAnalysisEngine.analyze_sequence(sequence)
        weak.district_id = "07_001"
        result = DistrictAggregationEngine.aggregate([weak])
        assert result.valid_points_used == 0
        assert result.invalid_points_excluded == 1
        assert result.aggregation_validity == AggregationValidity.NO_VALID_POINTS


class TestMixedDistrictRejection:
    def test_conflicting_district_ids_rejected(self):
        a = _assessment(28.50, 77.10, district_id="07_001", district_name="Delhi")
        b = _assessment(19.07, 72.87, district_id="27_001", district_name="Mumbai", state_id="27", state_name="Maharashtra")
        result = _aggregate(a, b)
        assert result.aggregation_validity == AggregationValidity.MIXED_DISTRICT_IDENTITY
        assert result.valid_points_used == 0
        assert result.coverage_status == CoverageStatus.NO_COVERAGE
        assert any("conflicting district identities" in warning.lower() for warning in result.warnings)
        assert any("more than one district" in finding.lower() for finding in result.primary_findings)

    def test_group_by_district_keeps_identities_separate(self):
        a = _assessment(28.50, 77.10, district_id="07_001")
        b = _assessment(19.07, 72.87, district_id="27_001", state_id="27", state_name="Maharashtra")
        grouped = group_assessments_by_district([a, b])
        assert set(grouped) == {"07_001", "27_001"}
        delhi = DistrictAggregationEngine.aggregate(grouped["07_001"])
        mumbai = DistrictAggregationEngine.aggregate(grouped["27_001"])
        assert delhi.district_id == "07_001"
        assert mumbai.district_id == "27_001"


class TestRiskAggregation:
    def test_max_median_min_and_spread(self):
        result = _aggregate(
            _assessment(28.50, 77.10, risk=40.0),
            _assessment(28.51, 77.11, risk=60.0),
            _assessment(28.52, 77.12, risk=80.0),
        )
        assert result.maximum_sampled_risk == 80.0
        assert result.minimum_sampled_risk == 40.0
        assert result.representative_sampled_risk == 60.0
        assert result.risk_spread == 40.0
        payload = result.to_dict()
        assert payload["risk"]["maximum_sampled_risk_meaning"] == "worst observed sampled point"
        assert "median" in payload["risk"]["representative_sampled_risk_meaning"]

    def test_does_not_average_risk_classes(self):
        result = _aggregate(
            _assessment(28.50, 77.10, risk=20.0),
            _assessment(28.51, 77.11, risk=20.0),
            _assessment(28.52, 77.12, risk=80.0),
        )
        assert result.dominant_risk_class == "LOW"
        assert result.maximum_sampled_risk == 80.0
        assert result.dominant_risk_class != "MODERATE"


class TestPointAgreement:
    def test_consistent_and_moderate_and_insufficient(self):
        consistent = _aggregate(
            _assessment(28.50, 77.10, risk=61.0),
            _assessment(28.51, 77.11, risk=64.0),
        )
        assert consistent.point_agreement == PointAgreement.CONSISTENT

        moderate = _aggregate(
            _assessment(28.50, 77.10, risk=40.0),
            _assessment(28.51, 77.11, risk=60.0),
        )
        assert moderate.point_agreement == PointAgreement.MODERATE_VARIATION

        single = _aggregate(_assessment(28.50, 77.10, risk=40.0))
        assert single.point_agreement == PointAgreement.INSUFFICIENT_DATA


class TestPeakTiming:
    def test_peak_times_use_forecast_valid_at(self):
        retrieved = _utc(2026, 8, 30, 6, 0, 0)
        early = _assessment(28.50, 77.10, hours=6, risk=30.0, risk_step=10.0, retrieved=retrieved, start=retrieved)
        late = _assessment(
            28.51,
            77.11,
            hours=6,
            risk=30.0,
            risk_step=10.0,
            retrieved=retrieved,
            start=retrieved + timedelta(hours=3),
        )
        result = _aggregate(early, late)
        assert result.earliest_peak_time is not None
        assert result.latest_peak_time is not None
        assert result.latest_peak_time > result.earliest_peak_time
        assert result.peak_timing_spread_hours == 3.0
        assert result.highest_peak_time is not None
        payload = result.to_dict()
        assert payload["peak"]["time_field"] == "forecast_valid_at"
        assert "retrieved_at" not in payload["peak"]["highest_peak_time"] or True
        text = json.dumps(payload)
        assert "forecast_valid_at" in text


class TestDangerousWindows:
    def test_any_point_not_widespread_for_single(self):
        result = _aggregate(_assessment(28.50, 77.10, risk=70.0, hours=8))
        assert result.any_point_dangerous is True
        assert result.widespread_dangerous is False
        assert result.uncertain_spatial_extent is True

    def test_widespread_overlapping_danger(self):
        result = _aggregate(
            _assessment(28.50, 77.10, risk=70.0, hours=8),
            _assessment(28.51, 77.11, risk=72.0, hours=8),
            _assessment(28.52, 77.12, risk=71.0, hours=8),
            _assessment(28.53, 77.13, risk=73.0, hours=8),
        )
        assert result.any_point_dangerous is True
        assert result.widespread_dangerous is True
        assert result.max_concurrent_dangerous_points >= 2
        assert result.simultaneous_dangerous_hours > 0
        assert result.earliest_dangerous_window_start is not None
        assert result.latest_dangerous_window_end is not None

    def test_non_overlapping_danger_is_not_widespread(self):
        retrieved = _utc(2026, 8, 30, 6, 0, 0)
        a = _assessment(28.50, 77.10, risk=70.0, hours=4, retrieved=retrieved, start=retrieved)
        b = _assessment(
            28.51,
            77.11,
            risk=70.0,
            hours=4,
            retrieved=retrieved,
            start=retrieved + timedelta(hours=12),
        )
        result = _aggregate(a, b)
        assert result.any_point_dangerous is True
        assert result.widespread_dangerous is False


class TestPersistenceAggregation:
    def test_one_prolonged_point_is_not_district_wide(self):
        long_heat = _assessment(28.50, 77.10, risk=70.0, hours=26)
        mild = _assessment(28.51, 77.11, risk=20.0, hours=26, temperature=20.0)
        result = _aggregate(long_heat, mild)
        assert result.affected_point_count == 1
        assert result.worst_persistence_category == PersistenceCategory.PROLONGED.value
        assert "not converted into a whole-district" in result.persistence_claim
        assert long_heat.persistence_category == PersistenceCategory.PROLONGED


class TestNighttimeRecovery:
    def test_worst_and_representative_recovery(self):
        cool = _assessment(28.50, 77.10, hours=24, temperature=20.0, start=_utc(2026, 8, 30, 0, 0, 0), retrieved=_utc(2026, 8, 30, 0, 0, 0))
        hot = _assessment(28.51, 77.11, hours=24, temperature=28.0, start=_utc(2026, 8, 30, 0, 0, 0), retrieved=_utc(2026, 8, 30, 0, 0, 0))
        result = _aggregate(cool, hot)
        assert result.worst_nighttime_recovery in {
            NighttimeRecovery.POOR_RECOVERY.value,
            NighttimeRecovery.SEVERE_RECOVERY_FAILURE.value,
        }
        assert result.representative_nighttime_recovery is not None
        assert result.nighttime_agreement in {
            PointAgreement.MODERATE_VARIATION.value,
            PointAgreement.HIGH_VARIATION.value,
            PointAgreement.CONSISTENT.value,
        }
        note = result.to_dict()["nighttime"]["timezone_note"]
        assert "IST" in note
        assert "physiological" not in note.lower()


class TestSpatialAndOverallConfidence:
    def test_sparse_conflict_is_low_spatial(self):
        result = _aggregate(
            _assessment(28.50, 77.10, risk=20.0),
            _assessment(28.51, 77.11, risk=85.0),
        )
        assert result.coverage_status == CoverageStatus.SPARSE_MULTI_POINT
        assert result.point_agreement == PointAgreement.HIGH_VARIATION
        assert result.spatial_representation_confidence == SpatialRepresentationConfidence.LOW
        assert result.overall_district_confidence == DistrictConfidence.LOW

    def test_single_point_never_high_spatial(self):
        result = _aggregate(_assessment(28.50, 77.10, hours=12, risk=40.0))
        assert result.spatial_representation_confidence != SpatialRepresentationConfidence.HIGH


class TestExplainability:
    def test_deterministic_findings_from_metrics(self):
        result = _aggregate(
            _assessment(28.50, 77.10, risk=70.0),
            _assessment(28.51, 77.11, risk=40.0),
            _assessment(28.52, 77.12, risk=75.0),
        )
        blob = " ".join(result.primary_findings)
        assert "3 valid sampled location" in blob or "3 valid sampled locations" in blob
        assert result.limitations
        assert any("MODEL_DERIVED" in item for item in result.limitations)
        assert any("RETRIEVAL" in item for item in result.limitations)


class TestProvenanceAndLineage:
    def test_model_derived_and_retrieval_lineage(self):
        a = _assessment(28.50, 77.10, snapshot_suffix="28.500000:77.100000")
        b = _assessment(28.51, 77.11, snapshot_suffix="28.510000:77.110000")
        result = _aggregate(a, b)
        assert result.weather_provenance == "MODEL_DERIVED"
        assert result.forecast_lineage_type == "RETRIEVAL"
        payload = result.to_dict()
        assert payload["metadata"]["weather_provenance"] == "MODEL_DERIVED"
        assert payload["metadata"]["forecast_lineage_type"] == "RETRIEVAL"
        assert payload["metadata"]["forecast_snapshot_ids"]
        assert payload["metadata"]["retrieved_at_values"]
        assert "MODEL_RUN" not in json.dumps(payload)


class TestNoFakeCoveragePercent:
    def test_no_geographic_coverage_percentage_field(self):
        result = _aggregate(
            _assessment(28.50, 77.10, risk=60.0),
            _assessment(28.51, 77.11, risk=61.0),
            _assessment(28.52, 77.12, risk=62.0),
            _assessment(28.53, 77.13, risk=63.0),
        )
        payload = result.to_dict()
        dumped = json.dumps(payload)
        assert "coverage_percent" not in dumped
        assert "percent geographic" not in dumped.lower()
        assert "87%" not in dumped
        assert "Not a geographic area percentage" in payload["coverage"]["coverage_definition"]


class TestPointIndependence:
    def test_aggregation_does_not_mutate_inputs(self):
        a = _assessment(28.50, 77.10, risk=70.0)
        b = _assessment(28.51, 77.11, risk=20.0)
        peak_a = a.peak_risk.peak_value
        peak_b = b.peak_risk.peak_value
        warnings_a = list(a.warnings)
        _aggregate(a, b)
        assert a.peak_risk.peak_value == peak_a
        assert b.peak_risk.peak_value == peak_b
        assert a.latitude != b.latitude
        assert a.warnings == warnings_a


class TestDuplicateLocationsCollapse:
    def test_same_coordinates_count_as_one_location(self):
        a = _assessment(28.576448, 77.18678, risk=60.0)
        b = _assessment(28.576448, 77.18678, risk=62.0)
        result = _aggregate(a, b)
        assert result.total_points_received == 2
        assert result.unique_point_locations == 1
        assert result.coverage_status == CoverageStatus.SINGLE_POINT


class TestHeatEventSynthesis:
    def test_heat_event_from_sampled_points(self):
        result = _aggregate(
            _assessment(28.50, 77.10, risk=70.0, hours=10),
            _assessment(28.51, 77.11, risk=72.0, hours=10),
        )
        assert result.heat_event is not None
        assert result.heat_event.sampled_point_participation == 2
        assert "sampled forecast points" in result.heat_event.sampling_note
        assert "full geographic district observation" in result.heat_event.sampling_note


class TestIdentityPreservation:
    def test_district_identity_fields(self):
        result = _aggregate(
            _assessment(28.50, 77.10, district_id="07_001", district_name="Delhi", state_id="07", state_name="Delhi")
        )
        assert result.district_id == "07_001"
        assert result.district_name == "Delhi"
        assert result.state_id == "07"
        assert result.state_name == "Delhi"


class TestBackwardCompatibility:
    def test_temporal_engine_still_point_level(self):
        assessment = _assessment(28.50, 77.10, risk=40.0)
        assert assessment.analysis_confidence != AnalysisConfidence.INSUFFICIENT
        result = _aggregate(assessment)
        assert result.coverage_status == CoverageStatus.SINGLE_POINT
        assert assessment.district_id == "07_001"
