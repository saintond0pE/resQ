"""
Unit tests for Chapter 2 Unit 5 — Forecast Verification & Uncertainty.
"""
from datetime import datetime, timedelta, timezone
import pytest

from forecast import ForecastPointRecord
from temporal import AnalysisConfidence
from verification import (
    DistrictVerificationContext,
    ForecastPointRecord,
    ForecastRevisionAnalyzer,
    ForecastRevisionSummary,
    ForecastUncertaintyEngine,
    ForecastVerificationRecord,
    LeadTimeBucket,
    MatchingStatus,
    PointVerificationContext,
    ReferenceDataType,
    ReferenceObservation,
    RevisionClassification,
    SampleSufficiency,
    VerificationMatcher,
    VerificationMetricsSummary,
    calculate_verification_metrics,
    classify_lead_time_bucket,
    classify_revision_magnitude,
)


def _utc(year, month, day, hour=12, minute=0):
    return datetime(year, month, day, hour, minute, tzinfo=timezone.utc)


def _make_forecast(valid_at, retrieved_at, temp=35.0, lat=28.6139, lon=77.2090, source="open-meteo", risk_cat="MODERATE", risk_score=45.0):
    return ForecastPointRecord(
        forecast_valid_at=valid_at,
        retrieved_at=retrieved_at,
        source=source,
        requested_latitude=lat,
        requested_longitude=lon,
        returned_latitude=lat,
        returned_longitude=lon,
        forecast_snapshot_id=f"retr:{source}:{retrieved_at.isoformat()}:{lat}:{lon}",
        forecast_horizon_hours=(valid_at - retrieved_at).total_seconds() / 3600.0 if valid_at and retrieved_at else None,
        weather={"temperature": temp, "air_temperature": temp, "relative_humidity": 50.0},
        risk_result={"risk_category": risk_cat, "human_heat_risk_score": risk_score},
        source_generationtime_ms="12.5", # API latency, NOT NWP run time
    )


# A. Exact matching
def test_exact_matching():
    valid = _utc(2026, 9, 2, 12)
    retrieved = _utc(2026, 9, 1, 12)
    f = _make_forecast(valid, retrieved, temp=38.0)
    ref = ReferenceObservation(
        metric="temperature",
        value=36.0,
        observed_at=valid,
        latitude=28.6139,
        longitude=77.2090,
        source=ReferenceDataType.STATION_OBSERVATION,
        source_name="Delhi Station 01",
    )

    rec = VerificationMatcher.match_forecast_to_reference(f, [ref], metric="temperature")
    assert rec.matching_status == MatchingStatus.EXACT
    assert rec.forecast_value == 38.0
    assert rec.reference_value == 36.0
    assert rec.signed_error == 2.0
    assert rec.absolute_error == 2.0
    assert rec.percentage_error is None  # Excluded for temperature °C
    assert rec.lead_time_bucket == LeadTimeBucket.LEAD_24_48H


# B. Temporal tolerance matching & C. Temporal mismatch
def test_temporal_tolerance_matching():
    valid = _utc(2026, 9, 2, 12, 0)
    retrieved = _utc(2026, 9, 2, 0, 0)
    f = _make_forecast(valid, retrieved, temp=35.0)

    # 15 minutes off (within 30m tolerance) -> TEMPORALLY_TOLERANT
    ref_near = ReferenceObservation("temperature", 34.0, _utc(2026, 9, 2, 12, 15), 28.6139, 77.2090)
    rec1 = VerificationMatcher.match_forecast_to_reference(f, [ref_near], metric="temperature")
    assert rec1.matching_status == MatchingStatus.TEMPORALLY_TOLERANT
    assert rec1.absolute_error == 1.0

    # 2 hours off (outside 30m tolerance) -> UNAVAILABLE
    ref_far = ReferenceObservation("temperature", 34.0, _utc(2026, 9, 2, 14, 0), 28.6139, 77.2090)
    rec2 = VerificationMatcher.match_forecast_to_reference(f, [ref_far], metric="temperature")
    assert rec2.matching_status == MatchingStatus.UNAVAILABLE


# D. Spatial matching & E. Spatial mismatch
def test_spatial_tolerance_and_mismatch():
    valid = _utc(2026, 9, 2, 12)
    retrieved = _utc(2026, 9, 2, 6)
    f = _make_forecast(valid, retrieved, lat=28.6139, lon=77.2090, temp=37.0)

    # 0.1 deg off (within 0.2 deg tolerance) -> SPATIALLY_TOLERANT
    ref_near = ReferenceObservation("temperature", 36.0, valid, 28.65, 77.2090)
    rec1 = VerificationMatcher.match_forecast_to_reference(f, [ref_near], metric="temperature")
    assert rec1.matching_status == MatchingStatus.SPATIALLY_TOLERANT

    # 0.5 deg off (outside 0.2 deg tolerance) -> UNAVAILABLE
    ref_far = ReferenceObservation("temperature", 36.0, valid, 29.5, 77.2090)
    rec2 = VerificationMatcher.match_forecast_to_reference(f, [ref_far], metric="temperature")
    assert rec2.matching_status == MatchingStatus.UNAVAILABLE


# F-J. Error metrics (Signed, Absolute, MAE, Bias, RMSE)
def test_aggregate_error_metrics():
    records = []
    # Errors: +2.0, -1.0, +3.0
    for f_val, r_val in [(37.0, 35.0), (34.0, 35.0), (38.0, 35.0)]:
        records.append(
            ForecastVerificationRecord(
                forecast_valid_at=_utc(2026, 9, 2, 12),
                forecast_retrieved_at=_utc(2026, 9, 1, 12),
                lead_time_hours=24.0,
                lead_time_bucket=LeadTimeBucket.LEAD_24_48H,
                latitude=28.6139,
                longitude=77.2090,
                metric="temperature",
                forecast_value=f_val,
                reference_value=r_val,
                signed_error=f_val - r_val,
                absolute_error=abs(f_val - r_val),
                matching_status=MatchingStatus.EXACT,
            )
        )

    summary = calculate_verification_metrics(records, metric="temperature", lead_time_bucket=LeadTimeBucket.LEAD_24_48H)
    assert summary.sample_count == 3
    assert summary.sample_sufficiency == SampleSufficiency.INSUFFICIENT_SAMPLES
    assert summary.mean_signed_error == pytest.approx((2.0 - 1.0 + 3.0) / 3.0) # Bias = 1.33
    assert summary.mean_absolute_error == pytest.approx((2.0 + 1.0 + 3.0) / 3.0) # MAE = 2.0
    assert summary.root_mean_squared_error == pytest.approx(((4.0 + 1.0 + 9.0) / 3.0) ** 0.5) # RMSE = 2.16


# K-L. Lead-time calculation & buckets
def test_lead_time_buckets():
    assert classify_lead_time_bucket(5.0) == LeadTimeBucket.LEAD_0_12H
    assert classify_lead_time_bucket(18.0) == LeadTimeBucket.LEAD_12_24H
    assert classify_lead_time_bucket(36.0) == LeadTimeBucket.LEAD_24_48H
    assert classify_lead_time_bucket(60.0) == LeadTimeBucket.LEAD_48_72H
    assert classify_lead_time_bucket(96.0) == LeadTimeBucket.LEAD_72H_PLUS
    assert classify_lead_time_bucket(None) == LeadTimeBucket.UNKNOWN


# M-N. Sample-size handling
def test_sample_size_sufficiency():
    empty_summary = calculate_verification_metrics([])
    assert empty_summary.sample_count == 0
    assert empty_summary.sample_sufficiency == SampleSufficiency.ZERO_SAMPLES

    sparse_records = [
        ForecastVerificationRecord(
            forecast_valid_at=_utc(2026, 9, 2, 12),
            forecast_retrieved_at=_utc(2026, 9, 1, 12),
            lead_time_hours=24.0,
            lead_time_bucket=LeadTimeBucket.LEAD_24_48H,
            latitude=28.6139,
            longitude=77.2090,
            metric="temperature",
            forecast_value=35.0,
            reference_value=34.0,
            signed_error=1.0,
            absolute_error=1.0,
            matching_status=MatchingStatus.EXACT,
        )
        for _ in range(3)
    ]
    sparse_summary = calculate_verification_metrics(sparse_records)
    assert sparse_summary.sample_sufficiency == SampleSufficiency.INSUFFICIENT_SAMPLES


# O-S. Forecast revision detection & risk-class transitions
def test_forecast_revision_and_risk_transition():
    valid = _utc(2026, 9, 3, 12)
    # Retrievals for the same valid timestamp across 3 snapshots
    f1 = _make_forecast(valid, _utc(2026, 9, 1, 6), temp=35.0, risk_cat="MODERATE", risk_score=40.0)
    f2 = _make_forecast(valid, _utc(2026, 9, 1, 18), temp=37.0, risk_cat="HIGH", risk_score=60.0)
    f3 = _make_forecast(valid, _utc(2026, 9, 2, 6), temp=38.5, risk_cat="HIGH", risk_score=68.0)

    rev = ForecastRevisionAnalyzer.analyze_revision([f1, f2, f3], metric="temperature")
    assert rev.snapshot_count == 3
    assert rev.earliest_value == 35.0
    assert rev.latest_value == 38.5
    assert rev.signed_revision == 3.5
    assert rev.absolute_revision == 3.5
    assert rev.classification == RevisionClassification.LARGE_REVISION
    assert rev.risk_class_transition == "MODERATE -> HIGH"
    assert rev.risk_score_change == 28.0
    assert rev.escalation_direction == "ESCALATION"


# T-V. Uncertainty classification & confidence degradation
def test_uncertainty_confidence_degradation():
    valid = _utc(2026, 9, 3, 12)
    f1 = _make_forecast(valid, _utc(2026, 9, 1, 6), temp=34.0)
    f2 = _make_forecast(valid, _utc(2026, 9, 2, 6), temp=38.0) # Large revision +4°C

    rev = ForecastRevisionAnalyzer.analyze_revision([f1, f2], metric="temperature")
    summary = VerificationMetricsSummary(
        metric="temperature",
        lead_time_bucket=LeadTimeBucket.LEAD_24_48H,
        sample_count=25,
        sample_sufficiency=SampleSufficiency.SUFFICIENT_SAMPLES,
        mean_absolute_error=2.8, # High MAE
    )

    ctx = ForecastUncertaintyEngine.evaluate_point_uncertainty(
        revision_summary=rev,
        metrics_summary=summary,
        lead_time_hours=48.0,
    )
    # High MAE and large revision degrade confidence to LOW
    assert ctx.forecast_confidence == AnalysisConfidence.LOW
    assert len(ctx.explanation_drivers) >= 2
    assert any("large recent revision" in d for d in ctx.explanation_drivers)


# W-Z. Provenance & model-run identity limitation
def test_provenance_and_model_run_limitations():
    valid = _utc(2026, 9, 2, 12)
    retrieved = _utc(2026, 9, 1, 12)
    f = _make_forecast(valid, retrieved)
    ref = ReferenceObservation("temperature", 35.0, valid, 28.6139, 77.2090, source=ReferenceDataType.REANALYSIS_REFERENCE, source_name="ERA5-Land")

    rec = VerificationMatcher.match_forecast_to_reference(f, [ref])
    assert rec.provenance["forecast_provenance"] == "MODEL_DERIVED"
    assert rec.provenance["reference_source"] == "REANALYSIS_REFERENCE"
    # Verify generationtime_ms is present as latency metadata, NOT NWP model run time
    assert f.source_generationtime_ms == "12.5"


# AA. District-level verification compatibility
def test_district_verification_aggregation():
    valid = _utc(2026, 9, 2, 12)
    retrieved = _utc(2026, 9, 1, 12)

    f1 = _make_forecast(valid, retrieved, lat=28.6139, lon=77.2090, temp=37.0)
    f2 = _make_forecast(valid, retrieved, lat=28.7041, lon=77.1025, temp=36.0)
    f3 = _make_forecast(valid, retrieved, lat=28.5355, lon=77.3910, temp=38.0)

    ref1 = ReferenceObservation("temperature", 35.0, valid, 28.6139, 77.2090) # Err = 2.0
    ref2 = ReferenceObservation("temperature", 35.0, valid, 28.7041, 77.1025) # Err = 1.0
    ref3 = ReferenceObservation("temperature", 35.0, valid, 28.5355, 77.3910) # Err = 3.0

    rec1 = VerificationMatcher.match_forecast_to_reference(f1, [ref1])
    rec2 = VerificationMatcher.match_forecast_to_reference(f2, [ref2])
    rec3 = VerificationMatcher.match_forecast_to_reference(f3, [ref3])

    p1 = ForecastUncertaintyEngine.evaluate_point_uncertainty(verification_record=rec1, district_id="07_001")
    p2 = ForecastUncertaintyEngine.evaluate_point_uncertainty(verification_record=rec2, district_id="07_001")
    p3 = ForecastUncertaintyEngine.evaluate_point_uncertainty(verification_record=rec3, district_id="07_001")

    dist_ctx = ForecastUncertaintyEngine.aggregate_district_verification(
        [p1, p2, p3],
        district_id="07_001",
        district_name="Delhi",
    )

    assert dist_ctx.sampled_points_count == 3
    assert dist_ctx.verified_points_count == 3
    assert dist_ctx.unverified_points_count == 0
    assert dist_ctx.representative_mae == pytest.approx(2.0)
    assert dist_ctx.max_mae == pytest.approx(3.0)
    assert dist_ctx.district_verification_confidence in (AnalysisConfidence.MODERATE, AnalysisConfidence.HIGH)


# AG-AH. Missing values & metric mismatch
def test_missing_and_mismatched_metrics():
    valid = _utc(2026, 9, 2, 12)
    f = _make_forecast(valid, _utc(2026, 9, 1, 12))
    ref_humidity = ReferenceObservation("relative_humidity", 60.0, valid, 28.6139, 77.2090)

    # Request temperature verification against a relative_humidity reference
    rec = VerificationMatcher.match_forecast_to_reference(f, [ref_humidity], metric="temperature")
    assert rec.matching_status == MatchingStatus.UNAVAILABLE
    assert rec.forecast_value == 35.0
    assert rec.reference_value == 0.0
