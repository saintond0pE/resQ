"""
Tests for Chapter 2 Unit 4 — Historical Climatology & Anomaly Context.
"""
from datetime import datetime, timezone
import pytest

from climatology import (
    AnalysisConfidence,
    AnomalyClassification,
    BaselinePeriodType,
    ClimatologyAnalysisEngine,
    ClimatologyBaseline,
    ClimatologyMetric,
    DistrictHistoricalContext,
    HistoricalDataSource,
    HistoricalSeverityFlag,
    InMemoryClimatologyStore,
    PointHistoricalContext,
)


def _utc(year, month, day, hour=12, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


@pytest.fixture
def store():
    s = InMemoryClimatologyStore()
    # Baseline for Delhi (28.6139, 77.2090) in May (Month 5)
    s.add_baseline(
        ClimatologyBaseline(
            metric=ClimatologyMetric.AIR_TEMPERATURE,
            period_type=BaselinePeriodType.MONTH,
            period_key=5,
            mean=40.0,
            median=39.8,
            std_dev=2.0,
            p10=37.0,
            p25=38.5,
            p75=41.5,
            p90=42.5,
            p95=43.5,
            p99=44.5,
            historical_min=34.0,
            historical_max=45.0,
            sample_count=30,
            source=HistoricalDataSource.ERA5_LAND,
            source_period="1991-2020",
            latitude=28.6139,
            longitude=77.2090,
        )
    )
    # Day of year baseline for May 15 (Day 135)
    s.add_baseline(
        ClimatologyBaseline(
            metric=ClimatologyMetric.AIR_TEMPERATURE,
            period_type=BaselinePeriodType.DAY_OF_YEAR,
            period_key=135,
            mean=40.5,
            median=40.2,
            std_dev=1.8,
            p90=43.0,
            historical_max=44.8,
            sample_count=30,
            source=HistoricalDataSource.ERA5_LAND,
            source_period="1991-2020",
            latitude=28.6139,
            longitude=77.2090,
        )
    )
    return s


@pytest.fixture
def engine(store):
    return ClimatologyAnalysisEngine(store=store)


def test_baseline_month_and_doy_matching(engine, store):
    dt_may = _utc(2026, 5, 15)
    b_month = store.get_baseline(28.6139, 77.2090, dt_may, period_type=BaselinePeriodType.MONTH)
    assert b_month is not None
    assert b_month.mean == 40.0

    b_doy = store.get_baseline(28.6139, 77.2090, dt_may, period_type=BaselinePeriodType.DAY_OF_YEAR)
    assert b_doy is not None
    assert b_doy.period_key == 135
    assert b_doy.mean == 40.5


def test_anomaly_calculation_normal(engine):
    dt = _utc(2026, 5, 15)
    record = engine.calculate_point_anomaly(40.5, dt, 28.6139, 77.2090)
    assert record.absolute_anomaly == 0.5
    assert record.standardized_anomaly == pytest.approx(0.25)
    assert record.classification == AnomalyClassification.NEAR_NORMAL
    assert record.severity_flag == HistoricalSeverityFlag.NORMAL
    assert record.confidence == AnalysisConfidence.HIGH


def test_anomaly_calculation_moderately_above_normal(engine):
    dt = _utc(2026, 5, 15)
    record = engine.calculate_point_anomaly(43.0, dt, 28.6139, 77.2090)
    assert record.absolute_anomaly == 3.0
    assert record.standardized_anomaly == pytest.approx(1.5)
    assert record.classification == AnomalyClassification.ABOVE_NORMAL
    assert record.severity_flag == HistoricalSeverityFlag.UNUSUALLY_HOT


def test_anomaly_calculation_strongly_above_normal(engine):
    dt = _utc(2026, 5, 15)
    record = engine.calculate_point_anomaly(45.0, dt, 28.6139, 77.2090)
    assert record.absolute_anomaly == 5.0
    assert record.standardized_anomaly == pytest.approx(2.5)
    assert record.classification == AnomalyClassification.STRONGLY_ABOVE_NORMAL
    assert record.severity_flag == HistoricalSeverityFlag.NEAR_HISTORICAL_EXTREME


def test_anomaly_calculation_below_normal(engine):
    dt = _utc(2026, 5, 15)
    record = engine.calculate_point_anomaly(36.0, dt, 28.6139, 77.2090)
    assert record.absolute_anomaly == -4.0
    assert record.standardized_anomaly == pytest.approx(-2.0)
    assert record.classification == AnomalyClassification.STRONGLY_BELOW_NORMAL
    assert record.severity_flag == HistoricalSeverityFlag.NORMAL


def test_missing_climatology_graceful_handling(engine):
    # Location without baseline (e.g. Mumbai)
    dt = _utc(2026, 5, 15)
    record = engine.calculate_point_anomaly(35.0, dt, 19.0760, 72.8777)
    assert record.classification == AnomalyClassification.INSUFFICIENT_DATA
    assert record.severity_flag == HistoricalSeverityFlag.HISTORICAL_DATA_UNAVAILABLE
    assert record.confidence == AnalysisConfidence.INSUFFICIENT


def test_historical_extreme_exceeded(engine):
    dt = _utc(2026, 5, 15)
    record = engine.calculate_point_anomaly(46.0, dt, 28.6139, 77.2090)
    assert record.absolute_anomaly == 6.0
    assert record.severity_flag == HistoricalSeverityFlag.HISTORICAL_EXTREME_EXCEEDED


def test_distinction_between_dangerous_heat_and_unusualness(engine):
    dt_may = _utc(2026, 5, 15)
    rec_may = engine.calculate_point_anomaly(40.0, dt_may, 28.6139, 77.2090)
    assert rec_may.observed_or_forecast_value == 40.0
    assert rec_may.classification == AnomalyClassification.NEAR_NORMAL

    # 40°C is absolutely dangerous heat, but for Delhi in May (mean=40.0°C), it is NEAR_NORMAL historically.
    assert rec_may.classification == AnomalyClassification.NEAR_NORMAL


def test_point_context_evaluation(engine):
    dt = _utc(2026, 5, 15)
    context = engine.evaluate_point_context(
        valid_at=dt,
        latitude=28.6139,
        longitude=77.2090,
        temperature=44.8,
        apparent_temperature=46.0,
        district_id="07_001",
    )
    assert context.available is True
    assert len(context.anomalies) == 2
    assert "AIR_TEMPERATURE" in context.anomalies
    assert context.anomalies["AIR_TEMPERATURE"].absolute_anomaly == pytest.approx(4.8)
    assert len(context.explanation_drivers) >= 2
    assert any("4.8°C" in d for d in context.explanation_drivers)


def test_confidence_degradation_low_sample_count(store):
    store.add_baseline(
        ClimatologyBaseline(
            metric=ClimatologyMetric.AIR_TEMPERATURE,
            period_type=BaselinePeriodType.MONTH,
            period_key=6,
            mean=35.0,
            sample_count=5,  # low sample count < 10
            source=HistoricalDataSource.ERA5_LAND,
            latitude=13.0827,
            longitude=80.2707,
        )
    )
    eng = ClimatologyAnalysisEngine(store=store)
    dt = _utc(2026, 6, 1)
    record = eng.calculate_point_anomaly(38.0, dt, 13.0827, 80.2707)
    assert record.confidence == AnalysisConfidence.LOW


def test_district_aggregation_compatibility(engine):
    dt = _utc(2026, 5, 15)
    ctx1 = engine.evaluate_point_context(dt, 28.6139, 77.2090, temperature=44.0, district_id="07_001")
    ctx2 = engine.evaluate_point_context(dt, 28.7041, 77.1025, temperature=45.0, district_id="07_001")
    ctx3 = engine.evaluate_point_context(dt, 28.5355, 77.3910, temperature=43.0, district_id="07_001")

    dist_ctx = engine.aggregate_district_context(
        point_contexts=[ctx1, ctx2, ctx3],
        district_id="07_001",
        district_name="Delhi",
    )

    assert dist_ctx.sampled_points_count == 3
    assert dist_ctx.points_with_climatology == 3
    assert dist_ctx.points_missing_climatology == 0
    assert dist_ctx.representative_anomaly == pytest.approx(4.0)
    assert dist_ctx.max_anomaly == pytest.approx(5.0)
    assert dist_ctx.min_anomaly == pytest.approx(3.0)
    assert dist_ctx.anomaly_spread == pytest.approx(2.0)
    assert dist_ctx.point_agreement == "MODERATE_VARIATION"
    assert dist_ctx.district_confidence == AnalysisConfidence.MODERATE


def test_district_aggregation_with_missing_points(engine):
    dt = _utc(2026, 5, 15)
    ctx1 = engine.evaluate_point_context(dt, 28.6139, 77.2090, temperature=44.0, district_id="07_001")
    # Missing climatology point (e.g. unknown location)
    ctx_missing = engine.evaluate_point_context(dt, 19.0760, 72.8777, temperature=35.0, district_id="07_001")

    dist_ctx = engine.aggregate_district_context(
        point_contexts=[ctx1, ctx_missing],
        district_id="07_001",
        district_name="Delhi",
    )

    assert dist_ctx.sampled_points_count == 2
    assert dist_ctx.points_with_climatology == 1
    assert dist_ctx.points_missing_climatology == 1
    assert dist_ctx.representative_anomaly == pytest.approx(4.0)
    # Single valid point caps confidence to LOW
    assert dist_ctx.district_confidence == AnalysisConfidence.LOW


def test_provenance_preservation(engine):
    dt = _utc(2026, 5, 15)
    record = engine.calculate_point_anomaly(42.0, dt, 28.6139, 77.2090)
    assert record.provenance["climatology_source"] == "ERA5_LAND"
    assert record.provenance["climatology_period"] == "1991-2020"
    assert record.provenance["climatology_provenance"] == "MODEL_DERIVED"
