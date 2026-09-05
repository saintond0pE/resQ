"""
Unit tests for Chapter 2 Unit 6 — State-Level Spatial Intelligence & Coverage Aggregation.
"""
from datetime import datetime, timezone
import pytest

from spatial import District, SpatialRegistry
from state_aggregation import (
    DistrictAnalysisInput,
    DistrictAvailability,
    SpatialPattern,
    StateAggregationEngine,
    StateAggregationResult,
    adapter_from_district_forecast_assessment,
)
from district_aggregation import DistrictForecastAssessment, CoverageStatus, AggregationValidity


def _make_registry():
    r = SpatialRegistry()
    # Mock a state "ST_01" (e.g. State One) with 5 districts
    for i in range(1, 6):
        r.register_district(
            District(
                district_id=f"D_0{i}",
                district_name=f"District {i}",
                state_id="ST_01",
                state_name="State One",
            )
        )
    # Register one district in another state "ST_02"
    r.register_district(
        District(
            district_id="D_99",
            district_name="District 99",
            state_id="ST_02",
            state_name="State Two",
        )
    )
    return r


@pytest.fixture
def registry():
    return _make_registry()


@pytest.fixture
def engine(registry):
    return StateAggregationEngine(registry=registry)


# A, B, D: Single state, multiple districts, partial coverage
def test_single_state_partial_coverage(engine):
    inputs = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=45.0, district_name="District 1"),
        DistrictAnalysisInput(district_id="D_02", state_id="ST_01", resq_score=75.0, district_name="District 2"),
        DistrictAnalysisInput(district_id="D_03", state_id="ST_01", resq_score=60.0, district_name="District 3"),
    ]

    res = engine.aggregate("ST_01", inputs)
    assert res.state_id == "ST_01"
    assert res.state_name == "State One"
    assert res.coverage.total_districts == 5
    assert res.coverage.analyzed_districts == 3
    assert res.coverage.unavailable_districts == 2
    assert res.coverage.coverage_ratio == pytest.approx(0.6)
    assert res.coverage.coverage_percentage == pytest.approx(60.0)


# C: Zero analyzed districts
def test_zero_analyzed_districts(engine):
    res = engine.aggregate("ST_01", [])
    assert res.coverage.total_districts == 5
    assert res.coverage.analyzed_districts == 0
    assert res.coverage.unavailable_districts == 5
    assert res.coverage.coverage_ratio == 0.0
    assert res.risk_summary.representative_resq_score is None
    assert res.risk_summary.maximum_resq_score is None
    assert res.spatial_pattern == SpatialPattern.NO_DATA


# E: Complete district coverage
def test_complete_district_coverage(engine):
    inputs = [
        DistrictAnalysisInput(district_id=f"D_0{i}", state_id="ST_01", resq_score=30.0 + i * 5)
        for i in range(1, 6)
    ]
    res = engine.aggregate("ST_01", inputs)
    assert res.coverage.analyzed_districts == 5
    assert res.coverage.unavailable_districts == 0
    assert res.coverage.coverage_ratio == 1.0
    assert res.coverage.coverage_percentage == 100.0


# F, X: Missing districts not treated as zero risk
def test_missing_districts_not_counted_as_zero(engine):
    # Only 1 district analyzed with score 70.0
    inputs = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=70.0)
    ]
    res = engine.aggregate("ST_01", inputs)
    # The minimum and median score must be 70.0, NOT pulled down by the 4 missing districts to 0.0 or 14.0!
    assert res.risk_summary.minimum_resq_score == 70.0
    assert res.risk_summary.median_resq_score == 70.0
    assert res.risk_summary.mean_resq_score == 70.0
    assert res.risk_distribution.low_count == 0  # Missing districts must NOT become LOW risk!


# G, AB: Invalid district results
def test_invalid_and_malformed_district_results(engine):
    inputs = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=55.0),
        # Score is None and availability is INVALID
        DistrictAnalysisInput(district_id="D_02", state_id="ST_01", resq_score=None, availability=DistrictAvailability.INVALID),
        # Malformed dict without required keys
        {"random_key": "junk"},
    ]
    res = engine.aggregate("ST_01", inputs)
    assert res.coverage.analyzed_districts == 1
    assert res.coverage.invalid_districts == 1
    assert res.coverage.unavailable_districts == 3


# H, I, J, K: Risk distribution and score summaries
def test_risk_distribution_and_scores(engine):
    inputs = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=15.0), # LOW
        DistrictAnalysisInput(district_id="D_02", state_id="ST_01", resq_score=40.0), # MODERATE
        DistrictAnalysisInput(district_id="D_03", state_id="ST_01", resq_score=60.0), # HIGH
        DistrictAnalysisInput(district_id="D_04", state_id="ST_01", resq_score=75.0), # VERY_HIGH
        DistrictAnalysisInput(district_id="D_05", state_id="ST_01", resq_score=90.0), # EXTREME
    ]
    res = engine.aggregate("ST_01", inputs)
    assert res.risk_distribution.low_count == 1
    assert res.risk_distribution.moderate_count == 1
    assert res.risk_distribution.high_count == 1
    assert res.risk_distribution.very_high_count == 1
    assert res.risk_distribution.extreme_count == 1

    assert res.risk_summary.minimum_resq_score == 15.0
    assert res.risk_summary.maximum_resq_score == 90.0
    assert res.risk_summary.median_resq_score == 60.0
    assert res.risk_summary.mean_resq_score == pytest.approx(56.0)
    assert res.risk_summary.score_spread == 75.0


# L, M, N: Population-weighted aggregation and edge cases
def test_population_weighting_and_fallbacks(engine):
    # Case 1: Valid population for all analyzed districts
    inputs_weighted = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=40.0, population=100000.0),
        DistrictAnalysisInput(district_id="D_02", state_id="ST_01", resq_score=80.0, population=300000.0),
    ]
    res1 = engine.aggregate("ST_01", inputs_weighted)
    assert res1.risk_summary.is_population_weighted is True
    # (40.0 * 100k + 80.0 * 300k) / 400k = (4m + 24m) / 400k = 70.0
    assert res1.risk_summary.representative_resq_score == pytest.approx(70.0)
    assert res1.risk_summary.representative_score_method == "POPULATION_WEIGHTED"

    # Case 2: Incomplete population data (fallback to unweighted median)
    inputs_missing_pop = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=40.0, population=100000.0),
        DistrictAnalysisInput(district_id="D_02", state_id="ST_01", resq_score=80.0, population=None),
    ]
    res2 = engine.aggregate("ST_01", inputs_missing_pop)
    assert res2.risk_summary.is_population_weighted is False
    assert res2.risk_summary.representative_resq_score == pytest.approx(60.0) # median of 40 and 80
    assert res2.risk_summary.representative_score_method == "DISTRICT_MEDIAN_UNWEIGHTED"

    # Case 3: Zero population edge case (treated as invalid population)
    inputs_zero_pop = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=40.0, population=0.0),
        DistrictAnalysisInput(district_id="D_02", state_id="ST_01", resq_score=80.0, population=100000.0),
    ]
    res3 = engine.aggregate("ST_01", inputs_zero_pop)
    assert res3.risk_summary.is_population_weighted is False
    assert res3.risk_summary.representative_score_method == "DISTRICT_MEDIAN_UNWEIGHTED"


# O, P, Q: Severity fractions (High+, Very High+, Extreme)
def test_severity_fractions(engine):
    inputs = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=40.0), # MODERATE
        DistrictAnalysisInput(district_id="D_02", state_id="ST_01", resq_score=55.0), # HIGH
        DistrictAnalysisInput(district_id="D_03", state_id="ST_01", resq_score=72.0), # VERY_HIGH
        DistrictAnalysisInput(district_id="D_04", state_id="ST_01", resq_score=88.0), # EXTREME
    ]
    res = engine.aggregate("ST_01", inputs)
    # High+ is 55, 72, 88 -> 3 / 4 = 0.75
    assert res.severity.high_plus_count == 3
    assert res.severity.high_plus_fraction == pytest.approx(0.75)
    # Very High+ is 72, 88 -> 2 / 4 = 0.50
    assert res.severity.very_high_plus_count == 2
    assert res.severity.very_high_plus_fraction == pytest.approx(0.50)
    # Extreme is 88 -> 1 / 4 = 0.25
    assert res.severity.extreme_count == 1
    assert res.severity.extreme_fraction == pytest.approx(0.25)


# R, S, AD: Hotspot ranking and tie-breaking (deterministic ordering)
def test_hotspot_ranking_and_tie_breaking(engine):
    inputs = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=70.0, district_name="Bravo"),
        DistrictAnalysisInput(district_id="D_02", state_id="ST_01", resq_score=90.0, district_name="Delta"),
        DistrictAnalysisInput(district_id="D_03", state_id="ST_01", resq_score=70.0, district_name="Alpha"),
        DistrictAnalysisInput(district_id="D_04", state_id="ST_01", resq_score=50.0, district_name="Charlie"),
    ]
    res = engine.aggregate("ST_01", inputs, top_hotspots_limit=3)
    # Top 1 must be Delta (90.0)
    assert res.hotspots[0].district_name == "Delta"
    # Tied 70.0 must be Alpha before Bravo (alphabetical secondary sort)
    assert res.hotspots[1].district_name == "Alpha"
    assert res.hotspots[2].district_name == "Bravo"
    assert len(res.hotspots) == 3


# T: Temporal aggregation
def test_temporal_aggregation(engine):
    inputs = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=60.0, is_rising_risk=True),
        DistrictAnalysisInput(district_id="D_02", state_id="ST_01", resq_score=70.0, is_rapidly_rising_risk=True, is_rising_risk=True),
        DistrictAnalysisInput(district_id="D_03", state_id="ST_01", resq_score=80.0, has_persistent_event=True, has_poor_nighttime_recovery=True),
    ]
    res = engine.aggregate("ST_01", inputs)
    assert res.temporal.rising_count == 2
    assert res.temporal.rapidly_rising_count == 1
    assert res.temporal.persistent_event_count == 1
    assert res.temporal.poor_nighttime_recovery_count == 1


# U: Historical anomaly aggregation
def test_historical_anomaly_aggregation(engine):
    inputs = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=60.0, historical_above_normal=True, historical_anomaly=3.5),
        DistrictAnalysisInput(district_id="D_02", state_id="ST_01", resq_score=70.0, historical_above_normal=True, historical_anomaly=5.0),
        DistrictAnalysisInput(district_id="D_03", state_id="ST_01", resq_score=50.0, historical_above_normal=False, historical_anomaly=0.5),
    ]
    res = engine.aggregate("ST_01", inputs)
    assert res.historical.above_normal_count == 2
    assert res.historical.historical_context_available_count == 3
    assert res.historical.above_normal_fraction == pytest.approx(2.0 / 3.0)
    assert res.historical.strongest_anomaly == 5.0
    assert res.historical.representative_anomaly == 3.5


# V, W: Forecast confidence aggregation & distinction between coverage and confidence
def test_forecast_confidence_and_coverage_distinction(engine):
    inputs = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=60.0, forecast_confidence="HIGH"),
        DistrictAnalysisInput(district_id="D_02", state_id="ST_01", resq_score=70.0, forecast_confidence="HIGH"),
    ]
    res = engine.aggregate("ST_01", inputs)
    assert res.forecast_confidence.high_confidence_count == 2
    assert res.forecast_confidence.low_confidence_count == 0

    # Coverage is 40% (2/5 districts)
    assert res.coverage.coverage_percentage == 40.0
    # Spatial coverage confidence is MODERATE due to partial coverage,
    # while forecast verification confidence is HIGH!
    assert res.component_confidences["spatial_coverage_confidence"] == "MODERATE"
    assert res.component_confidences["forecast_verification_confidence"] == "HIGH"


# Z: Duplicate district inputs
def test_duplicate_district_inputs(engine):
    # Same district D_01 provided twice (e.g. from successive updates)
    inputs = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=50.0),
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=65.0), # higher/updated score
    ]
    res = engine.aggregate("ST_01", inputs)
    assert res.coverage.analyzed_districts == 1
    assert res.risk_summary.maximum_resq_score == 65.0


# Y, AA: Cross-state mismatch handling
def test_cross_state_mismatch(engine):
    inputs = [
        DistrictAnalysisInput(district_id="D_01", state_id="ST_01", resq_score=60.0),
        # D_99 belongs to ST_02, submitted to ST_01
        DistrictAnalysisInput(district_id="D_99", state_id="ST_02", resq_score=85.0),
    ]
    res = engine.aggregate("ST_01", inputs)
    # D_99 must be classified as OUTSIDE_COVERAGE and excluded from ST_01 risk
    assert res.all_district_statuses["D_99"] == DistrictAvailability.OUTSIDE_COVERAGE.value
    assert res.coverage.analyzed_districts == 1
    assert res.risk_summary.maximum_resq_score == 60.0


# AC: Backward compatibility adapter
def test_adapter_from_district_forecast_assessment():
    fa = DistrictForecastAssessment(
        district_id="D_01",
        district_name="District 1",
        state_id="ST_01",
        state_name="State One",
        valid_points_used=3,
        representative_sampled_risk=62.5,
        maximum_sampled_risk=65.0,
        dominant_risk_class="HIGH",
        any_point_dangerous=True,
    )
    adapter_input = adapter_from_district_forecast_assessment(fa, population=500000.0)
    assert adapter_input.district_id == "D_01"
    assert adapter_input.state_id == "ST_01"
    assert adapter_input.resq_score == 62.5
    assert adapter_input.risk_category == "HIGH"
    assert adapter_input.population == 500000.0
    assert adapter_input.has_dangerous_window is True
    assert adapter_input.availability == DistrictAvailability.ANALYZED
