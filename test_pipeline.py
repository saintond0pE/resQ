"""
Comprehensive Tests for Chapter 3 Unit 2: Automated Data Pipeline & Scheduling.

Covering minimum requirement test suite: A through AD.
All external weather calls are mocked to ensure deterministic offline testing.
"""
import time
from datetime import datetime, timedelta, timezone
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from api import app
from config import settings
from database import (
    get_db_session,
    get_latest_pipeline_run,
    get_latest_precomputed_state,
    init_db,
    save_latest_precomputed_state,
)
from models import (
    CanonicalWeatherRecord,
    FreshnessStatus,
    Location,
    PipelineRunResult,
    PipelineRunStatus,
    RequestedLocation,
    ReturnedLocation,
    WeatherData,
    WeatherMetadata,
    WeatherSource,
)
from pipeline import SourceHealthTracker, classify_freshness, resQPipeline
from scheduler import PipelineScheduler


def _make_mock_canonical_record(
    lat: float = 28.6139,
    lon: float = 77.2090,
    temp: float = 40.0,
    valid_at: datetime = None,
    retrieved_at: datetime = None,
) -> CanonicalWeatherRecord:
    now_utc = datetime.now(timezone.utc)
    valid_at = valid_at or now_utc
    retrieved_at = retrieved_at or now_utc

    return CanonicalWeatherRecord(
        location=Location(latitude=lat, longitude=lon),
        forecast_valid_at=valid_at,
        retrieved_at=retrieved_at,
        weather=WeatherData(
            temperature=temp,
            relative_humidity=50.0,
            wind_speed=3.0,
            shortwave_radiation=600.0,
            pressure=1010.0,
        ),
        metadata=WeatherMetadata(
            source=WeatherSource.OPEN_METEO,
            model_info="generationtime_ms: 12.3",
            requested_location=RequestedLocation(latitude=lat, longitude=lon),
            returned_location=ReturnedLocation(latitude=lat, longitude=lon),
        )
    )


@pytest.fixture(autouse=True)
def setup_test_db():
    init_db()


# ---------------------------------------------------------------------------
# TESTS A - AD
# ---------------------------------------------------------------------------

def test_A_successful_full_pipeline():
    pipeline = resQPipeline()
    mock_records = [_make_mock_canonical_record(temp=41.0)]

    with patch.object(pipeline.ingestion, "ingest_location", return_value=(mock_records, None)):
        result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        assert result.status == PipelineRunStatus.SUCCESS
        assert result.points_requested == 1
        assert result.points_processed == 1
        assert result.points_failed == 0
        assert result.districts_processed >= 1
        assert result.freshness == FreshnessStatus.FRESH
        assert result.duration_seconds >= 0.0


def test_B_partial_point_failure():
    pipeline = resQPipeline()
    mock_rec = _make_mock_canonical_record(28.6139, 77.2090)

    async def mock_ingest(lat, lon, forecast_hours=120):
        if lat == 28.6139:
            return ([mock_rec], None)
        raise RuntimeError("Weather API Timeout")

    with patch.object(pipeline.ingestion, "ingest_location", side_effect=mock_ingest):
        result = pipeline.run(
            locations=[(28.6139, 77.2090), (19.0760, 72.8777)],
            use_production_boundaries=False
        )

        assert result.status == PipelineRunStatus.PARTIAL_SUCCESS
        assert result.points_requested == 2
        assert result.points_processed == 1
        assert result.points_failed == 1
        assert len(result.errors) > 0


def test_C_total_source_failure():
    pipeline = resQPipeline()

    async def mock_ingest_fail(lat, lon, forecast_hours=120):
        raise RuntimeError("503 Service Unavailable")

    with patch.object(pipeline.ingestion, "ingest_location", side_effect=mock_ingest_fail):
        with patch.object(settings, "PIPELINE_RETRY_INITIAL_BACKOFF", 0.01):
            result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

            assert result.status == PipelineRunStatus.FAILED
            assert result.points_processed == 0
            assert result.points_failed == 1
            assert any("Critical failure" in e for e in result.errors)


def test_D_validation_failure():
    pipeline = resQPipeline()

    async def mock_ingest_validation_err(lat, lon, forecast_hours=120):
        raise ValueError("Invalid weather variable range")

    with patch.object(pipeline.ingestion, "ingest_location", side_effect=mock_ingest_validation_err):
        result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        assert result.status == PipelineRunStatus.FAILED
        assert result.points_failed == 1


def test_E_transient_retry():
    pipeline = resQPipeline()
    attempts = [0]
    mock_rec = _make_mock_canonical_record()

    async def mock_ingest_transient(lat, lon, forecast_hours=120):
        attempts[0] += 1
        if attempts[0] < 2:
            raise RuntimeError("500 Internal Server Error")
        return ([mock_rec], None)

    with patch.object(pipeline.ingestion, "ingest_location", side_effect=mock_ingest_transient):
        with patch.object(settings, "PIPELINE_RETRY_INITIAL_BACKOFF", 0.01):
            result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

            assert result.status == PipelineRunStatus.SUCCESS
            assert attempts[0] == 2
            assert any("retry 1/3" in w for w in result.warnings)


def test_F_retry_exhaustion():
    pipeline = resQPipeline()

    async def mock_ingest_persistent_fail(lat, lon, forecast_hours=120):
        raise RuntimeError("504 Gateway Timeout")

    with patch.object(pipeline.ingestion, "ingest_location", side_effect=mock_ingest_persistent_fail):
        with patch.object(settings, "PIPELINE_RETRY_INITIAL_BACKOFF", 0.01):
            result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

            assert result.status == PipelineRunStatus.FAILED
            assert any("failed after 3 attempts" in e for e in result.errors)


def test_G_HTTP_429_handling():
    pipeline = resQPipeline()
    tracker = SourceHealthTracker()

    async def mock_429(lat, lon, forecast_hours=120):
        raise RuntimeError("429 Too Many Requests")

    with patch.object(pipeline.ingestion, "ingest_location", side_effect=mock_429):
        with patch.object(settings, "PIPELINE_RETRY_INITIAL_BACKOFF", 0.01):
            result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

            assert result.status == PipelineRunStatus.FAILED
            assert pipeline.get_source_health()["rate_limit_events"] > 0


def test_H_HTTP_5xx_handling():
    pipeline = resQPipeline()

    async def mock_502(lat, lon, forecast_hours=120):
        raise RuntimeError("502 Bad Gateway")

    with patch.object(pipeline.ingestion, "ingest_location", side_effect=mock_502):
        with patch.object(settings, "PIPELINE_RETRY_INITIAL_BACKOFF", 0.01):
            result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

            assert result.status == PipelineRunStatus.FAILED


def test_I_deterministic_failure():
    pipeline = resQPipeline()
    calls = [0]

    async def mock_400(lat, lon, forecast_hours=120):
        calls[0] += 1
        raise RuntimeError("400 Bad Request: Invalid coordinate")

    with patch.object(pipeline.ingestion, "ingest_location", side_effect=mock_400):
        result = pipeline.run(locations=[(99.0, 999.0)], use_production_boundaries=False)

        assert result.status == PipelineRunStatus.FAILED
        assert calls[0] == 1  # Should not retry deterministic failure


def test_J_duplicate_location_handling():
    pipeline = resQPipeline()
    mock_rec = _make_mock_canonical_record()
    calls = [0]

    async def mock_ingest(lat, lon, forecast_hours=120):
        calls[0] += 1
        return ([mock_rec], None)

    with patch.object(pipeline.ingestion, "ingest_location", side_effect=mock_ingest):
        result = pipeline.run(
            locations=[(28.6139, 77.2090), (28.6139, 77.2090), (28.6139, 77.2090)],
            use_production_boundaries=False
        )

        assert result.points_requested == 1
        assert calls[0] == 1
        assert any("Deduplicated" in w for w in result.warnings)


def test_K_duplicate_ingestion():
    pipeline = resQPipeline()
    mock_rec = _make_mock_canonical_record()

    with patch.object(pipeline.ingestion, "ingest_location", return_value=([mock_rec], None)):
        res1 = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)
        res2 = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        assert res1.status == PipelineRunStatus.SUCCESS
        assert res2.status == PipelineRunStatus.SUCCESS


def test_L_freshness_classification():
    now = datetime.now(timezone.utc)
    fresh = classify_freshness(now - timedelta(hours=1), now)
    aging = classify_freshness(now - timedelta(hours=4), now)
    stale = classify_freshness(now - timedelta(hours=14), now)
    unavail = classify_freshness(None, now)

    assert fresh == FreshnessStatus.FRESH
    assert aging == FreshnessStatus.AGING
    assert stale == FreshnessStatus.STALE
    assert unavail == FreshnessStatus.UNAVAILABLE


def test_M_stale_data_handling():
    pipeline = resQPipeline()
    stale_time = datetime.now(timezone.utc) - timedelta(hours=15)
    mock_rec = _make_mock_canonical_record(retrieved_at=stale_time)

    with patch.object(pipeline.ingestion, "ingest_location", return_value=([mock_rec], None)):
        result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        assert result.freshness == FreshnessStatus.STALE
        assert any("Alert generation suppressed" in w for w in result.warnings)


def test_N_scheduler_configuration():
    scheduler = PipelineScheduler(interval_seconds=300, enabled=False)
    assert not scheduler.is_running()

    status_dict = scheduler.get_status()
    assert status_dict["interval_seconds"] == 300
    assert status_dict["enabled"] is False

    scheduler.start()
    assert scheduler.is_running()

    scheduler.stop()
    assert not scheduler.is_running()


def test_O_manual_pipeline_execution():
    pipeline = resQPipeline()
    mock_rec = _make_mock_canonical_record()

    with patch.object(pipeline.ingestion, "ingest_location", return_value=([mock_rec], None)):
        scheduler = PipelineScheduler(pipeline=pipeline)
        result = scheduler.trigger_now()

        assert result.status == PipelineRunStatus.SUCCESS
        assert scheduler.get_status()["total_scheduled_runs"] == 1


def test_P_pipeline_run_status():
    assert PipelineRunStatus.STARTED == "STARTED"
    assert PipelineRunStatus.SUCCESS == "SUCCESS"
    assert PipelineRunStatus.PARTIAL_SUCCESS == "PARTIAL_SUCCESS"
    assert PipelineRunStatus.FAILED == "FAILED"


def test_Q_pipeline_timing():
    pipeline = resQPipeline()
    mock_rec = _make_mock_canonical_record()

    with patch.object(pipeline.ingestion, "ingest_location", return_value=([mock_rec], None)):
        result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        assert result.started_at is not None
        assert result.completed_at is not None
        assert result.duration_seconds >= 0.0


def test_R_pipeline_diagnostics():
    pipeline = resQPipeline()
    mock_rec = _make_mock_canonical_record()

    with patch.object(pipeline.ingestion, "ingest_location", return_value=([mock_rec], None)):
        result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        res_dict = result.dict()
        assert "run_id" in res_dict
        assert "points_requested" in res_dict
        assert "points_processed" in res_dict
        assert "districts_processed" in res_dict
        assert "source_health" in res_dict


def test_S_persistence():
    pipeline = resQPipeline()
    mock_rec = _make_mock_canonical_record()

    with patch.object(pipeline.ingestion, "ingest_location", return_value=([mock_rec], None)):
        result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        with get_db_session() as session:
            latest_run = get_latest_pipeline_run(session)
            assert latest_run is not None
            assert latest_run["run_id"] == result.run_id


def test_T_preservation_of_previous_valid_state():
    pipeline = resQPipeline()
    now = datetime.now(timezone.utc)

    # Pre-populate valid state in DB
    with get_db_session() as session:
        save_latest_precomputed_state(
            "district_assessments",
            "RUN-PREVIOUS-VALID",
            {"DL": {"district_id": "DL", "representative_sampled_risk": 75.0}},
            now,
            session
        )

    # Run failing pipeline
    async def mock_ingest_fail(lat, lon, forecast_hours=120):
        raise RuntimeError("Total API failure")

    with patch.object(pipeline.ingestion, "ingest_location", side_effect=mock_ingest_fail):
        result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        assert result.status == PipelineRunStatus.FAILED

        # Verify previous state preserved
        with get_db_session() as session:
            state = get_latest_precomputed_state("district_assessments", session)
            assert state is not None
            assert state["run_id"] == "RUN-PREVIOUS-VALID"
            assert state["data"]["DL"]["representative_sampled_risk"] == 75.0


def test_U_alert_suppression_on_invalid_data():
    pipeline = resQPipeline()
    stale_time = datetime.now(timezone.utc) - timedelta(hours=20)
    mock_rec = _make_mock_canonical_record(temp=48.0, retrieved_at=stale_time)

    with patch.object(pipeline.ingestion, "ingest_location", return_value=([mock_rec], None)):
        result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        assert result.alerts_generated == 0
        assert any("Alert generation suppressed" in w for w in result.warnings)


def test_V_alert_generation_on_valid_data():
    pipeline = resQPipeline()
    now = datetime.now(timezone.utc)
    mock_rec = _make_mock_canonical_record(temp=46.0, retrieved_at=now)

    with patch.object(pipeline.ingestion, "ingest_location", return_value=([mock_rec], None)):
        result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        assert result.freshness == FreshnessStatus.FRESH
        # Delhi district high risk score yields an alert
        assert result.alerts_generated >= 1


def test_W_concurrent_run_protection():
    pipeline = resQPipeline()

    # Artificially acquire run lock
    resQPipeline._run_lock.acquire()
    try:
        with pytest.raises(RuntimeError, match="Pipeline execution already in progress"):
            pipeline.run(locations=[(28.6139, 77.2090)], raise_on_concurrent=True)

        res_no_raise = pipeline.run(locations=[(28.6139, 77.2090)], raise_on_concurrent=False)
        assert res_no_raise.status == PipelineRunStatus.FAILED
        assert "Pipeline execution already in progress" in res_no_raise.errors[0]
    finally:
        resQPipeline._run_lock.release()


def test_X_API_read_performance_architecture():
    client = TestClient(app)

    # Precompute state in DB
    now = datetime.now(timezone.utc)
    with get_db_session() as session:
        save_latest_precomputed_state(
            "district_assessments",
            "RUN-FAST-READ",
            {"DL": {"district_id": "DL", "district_name": "Delhi"}},
            now,
            session
        )

    t0 = time.time()
    response = client.get("/api/districts/latest")
    duration = time.time() - t0

    assert response.status_code == 200
    assert response.json()["run_id"] == "RUN-FAST-READ"
    assert duration < 0.1  # Fast read response under 100ms without weather API calls


def test_Y_provenance_preservation():
    pipeline = resQPipeline()
    mock_rec = _make_mock_canonical_record()

    with patch.object(pipeline.ingestion, "ingest_location", return_value=([mock_rec], None)):
        result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        assert result.source == "open-meteo"
        assert result.data_timestamp is not None


def test_Z_forecast_lineage_preservation():
    rec = _make_mock_canonical_record()
    assert rec.metadata.source == WeatherSource.OPEN_METEO
    assert rec.retrieved_at is not None
    assert rec.forecast_valid_at is not None


def test_AA_generationtime_ms_not_treated_as_model_run_id():
    rec = _make_mock_canonical_record()
    assert "generationtime_ms" in rec.metadata.model_info
    # Verification that generationtime_ms is not stored as snapshot id
    assert not hasattr(rec, "forecast_snapshot_id") or rec.forecast_snapshot_id != "generationtime_ms"


def test_AB_Chapter1_compatibility():
    pipeline = resQPipeline()
    mock_rec = _make_mock_canonical_record(temp=42.0)

    with patch.object(pipeline.ingestion, "ingest_location", return_value=([mock_rec], None)):
        result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        assert result.status == PipelineRunStatus.SUCCESS


def test_AC_Chapter2_compatibility():
    pipeline = resQPipeline()
    mock_rec = _make_mock_canonical_record(temp=42.0)

    with patch.object(pipeline.ingestion, "ingest_location", return_value=([mock_rec], None)):
        result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        assert result.districts_processed >= 1


def test_AD_Chapter3_Unit1_compatibility():
    pipeline = resQPipeline()
    now = datetime.now(timezone.utc)
    mock_rec = _make_mock_canonical_record(temp=45.0, retrieved_at=now)

    with patch.object(pipeline.ingestion, "ingest_location", return_value=([mock_rec], None)):
        result = pipeline.run(locations=[(28.6139, 77.2090)], use_production_boundaries=False)

        assert result.alerts_generated >= 1
