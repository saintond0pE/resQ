"""Tests for Chapter 2 Unit 1 forecast intelligence data layer."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from chapter1_pipeline import Chapter1Pipeline
from database import Base, check_duplicate_exists, save_weather_record
from forecast import (
    FORECAST_LINEAGE_TYPE_RETRIEVAL,
    ForecastIssueCode,
    annotate_forecast_metadata,
    build_forecast_point,
    build_forecast_sequence,
    compute_forecast_horizon_hours,
    group_forecast_snapshots,
)
from models import (
    CanonicalWeatherRecord,
    Location,
    RequestedLocation,
    ReturnedLocation,
    WeatherData,
    WeatherMetadata,
    WeatherSource,
)
from spatial import SpatialAssociation, SpatialAssociationStatus


def _utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


def make_record(
    valid_at,
    retrieved_at,
    *,
    source=WeatherSource.OPEN_METEO,
    requested=(28.6139, 77.2090),
    returned=(28.576448, 77.18678),
    temperature=35.0,
):
    return CanonicalWeatherRecord(
        location=Location(latitude=requested[0], longitude=requested[1]),
        forecast_valid_at=valid_at,
        retrieved_at=retrieved_at,
        weather=WeatherData(
            temperature=temperature,
            relative_humidity=50.0,
            wind_speed=2.0,
            shortwave_radiation=600.0,
        ),
        metadata=WeatherMetadata(
            source=source,
            model_info="0.026",
            requested_location=RequestedLocation(latitude=requested[0], longitude=requested[1]),
            returned_location=ReturnedLocation(latitude=returned[0], longitude=returned[1]),
        ),
    )


def make_hourly_records(retrieved_at, hours, **kwargs):
    return [
        make_record(retrieved_at + timedelta(hours=offset), retrieved_at, **kwargs)
        for offset in hours
    ]


def issue_codes(sequence):
    return {issue.code for issue in sequence.issues}


class TestForecastSequenceBasics:
    def test_valid_sequence_creation(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        records = make_hourly_records(retrieved, range(5))
        sequence = build_forecast_sequence(records)
        assert len(sequence.chronological_points()) == 5
        assert sequence.usable_for_analysis is True
        assert sequence.source == "open-meteo"
        assert sequence.retrieved_at == retrieved
        assert ForecastIssueCode.DUPLICATE_VALID_TIMESTAMP not in issue_codes(sequence)

    def test_chronological_ordering(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        records = make_hourly_records(retrieved, [4, 0, 2, 1, 3])
        sequence = build_forecast_sequence(records)
        times = [p.forecast_valid_at for p in sequence.chronological_points()]
        assert times == sorted(times)
        assert ForecastIssueCode.NON_CHRONOLOGICAL_INPUT in issue_codes(sequence)

    def test_horizon_calculation(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        assert compute_forecast_horizon_hours(retrieved, retrieved + timedelta(hours=1)) == 1.0
        assert compute_forecast_horizon_hours(retrieved, retrieved + timedelta(hours=12)) == 12.0
        assert compute_forecast_horizon_hours(retrieved, retrieved + timedelta(hours=48)) == 48.0
        assert compute_forecast_horizon_hours(retrieved, retrieved + timedelta(hours=120)) == 120.0

        record = make_record(retrieved + timedelta(hours=48), retrieved)
        point = build_forecast_point(record)
        assert point.forecast_horizon_hours == 48.0

    def test_retrieval_and_valid_timestamps_preserved(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        valid = retrieved + timedelta(hours=6)
        point = build_forecast_point(make_record(valid, retrieved))
        assert point.retrieved_at == retrieved
        assert point.forecast_valid_at == valid
        assert point.requested_latitude == 28.6139
        assert point.returned_latitude == 28.576448

    def test_duplicate_valid_timestamps(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        valid = retrieved + timedelta(hours=1)
        sequence = build_forecast_sequence([
            make_record(valid, retrieved),
            make_record(valid, retrieved, temperature=36.0),
        ])
        assert ForecastIssueCode.DUPLICATE_VALID_TIMESTAMP in issue_codes(sequence)

    def test_missing_timestamp_detection(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        data = make_record(retrieved + timedelta(hours=1), retrieved).model_dump()
        data["forecast_valid_at"] = None
        sequence = build_forecast_sequence([data])
        assert ForecastIssueCode.MISSING_VALID_TIMESTAMP in issue_codes(sequence)
        assert sequence.usable_for_analysis is False

    def test_forecast_gap_detection_without_interpolation(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        records = make_hourly_records(retrieved, [0, 1, 3])
        sequence = build_forecast_sequence(records)
        assert ForecastIssueCode.FORECAST_GAP in issue_codes(sequence)
        assert ForecastIssueCode.IRREGULAR_INTERVAL in issue_codes(sequence)
        assert len(sequence.chronological_points()) == 3

    def test_invalid_timestamp_handling(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        data = make_record(retrieved + timedelta(hours=1), retrieved).model_dump()
        data["forecast_valid_at"] = "not-a-timestamp"
        sequence = build_forecast_sequence([data])
        assert ForecastIssueCode.INVALID_TIMESTAMP in issue_codes(sequence)
        assert sequence.usable_for_analysis is False

    def test_naive_timestamp_handling(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        data = make_record(retrieved + timedelta(hours=1), retrieved).model_dump()
        data["forecast_valid_at"] = datetime(2026, 8, 30, 11, 0, 0)
        sequence = build_forecast_sequence([data])
        assert ForecastIssueCode.NAIVE_TIMESTAMP in issue_codes(sequence)

    def test_missing_retrieval_timestamp(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        data = make_record(retrieved + timedelta(hours=1), retrieved).model_dump()
        data["retrieved_at"] = None
        sequence = build_forecast_sequence([data])
        assert ForecastIssueCode.MISSING_RETRIEVAL_TIMESTAMP in issue_codes(sequence)

    def test_mixed_source_flagged(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        sequence = build_forecast_sequence([
            make_record(retrieved + timedelta(hours=1), retrieved, source=WeatherSource.OPEN_METEO),
            make_record(retrieved + timedelta(hours=2), retrieved, source=WeatherSource.IMD),
        ])
        assert ForecastIssueCode.MIXED_SOURCE in issue_codes(sequence)
        assert sequence.usable_for_analysis is False

    def test_mixed_location_flagged(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        sequence = build_forecast_sequence([
            make_record(retrieved + timedelta(hours=1), retrieved, returned=(28.576448, 77.18678)),
            make_record(retrieved + timedelta(hours=2), retrieved, returned=(19.0760, 72.8777)),
        ])
        assert ForecastIssueCode.MIXED_LOCATION in issue_codes(sequence)
        assert sequence.usable_for_analysis is False

    def test_valid_before_retrieval_flagged_not_dropped(self):
        retrieved = _utc(2026, 8, 30, 16, 0, 0)
        records = [
            make_record(_utc(2026, 8, 30, 0, 0, 0), retrieved),
            make_record(_utc(2026, 8, 30, 16, 0, 0), retrieved),
            make_record(_utc(2026, 8, 30, 17, 0, 0), retrieved),
        ]
        sequence = build_forecast_sequence(records)
        assert ForecastIssueCode.VALID_BEFORE_RETRIEVAL in issue_codes(sequence)
        assert len(sequence.chronological_points()) == 3

    def test_invalid_horizon_flagged(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        far = retrieved + timedelta(hours=400)
        sequence = build_forecast_sequence([make_record(far, retrieved)])
        assert ForecastIssueCode.INVALID_HORIZON in issue_codes(sequence)


class TestForecastSnapshotsAndLineage:
    def test_multiple_retrieval_snapshots_same_valid_time(self):
        valid = _utc(2026, 8, 31, 12, 0, 0)
        first = make_record(valid, _utc(2026, 8, 30, 10, 0, 0), temperature=34.0)
        second = make_record(valid, _utc(2026, 8, 30, 16, 0, 0), temperature=35.5)
        snapshots = group_forecast_snapshots([first, second])
        assert len(snapshots) == 2
        ids = {snap.snapshot_id for snap in snapshots}
        assert len(ids) == 2
        assert all(snap.forecast_lineage_type == FORECAST_LINEAGE_TYPE_RETRIEVAL for snap in snapshots)

    def test_retrieval_lineage_is_not_model_run_identity(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        point = build_forecast_point(make_record(retrieved + timedelta(hours=3), retrieved))
        assert point.forecast_lineage_type == FORECAST_LINEAGE_TYPE_RETRIEVAL
        assert point.forecast_snapshot_id.startswith("retr:open-meteo:")
        assert "forecast_generated_at" not in point.to_dict()
        assert point.source_generationtime_ms == "0.026"

    def test_provenance_preserved_as_model_derived(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        point = build_forecast_point(make_record(retrieved + timedelta(hours=1), retrieved))
        assert point.data_provenance["weather"] == "MODEL_DERIVED"
        assert point.data_provenance["forecast_lineage"] == FORECAST_LINEAGE_TYPE_RETRIEVAL

    def test_annotate_does_not_invent_generation_time(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        data = make_record(retrieved + timedelta(hours=2), retrieved).model_dump()
        annotated = annotate_forecast_metadata(data)
        assert annotated["forecast_lineage_type"] == FORECAST_LINEAGE_TYPE_RETRIEVAL
        assert annotated["forecast_snapshot_id"].startswith("retr:")
        assert annotated["forecast_horizon_hours"] == 2.0
        assert "forecast_generated_at" not in annotated


class TestCompatibilityAndPoints:
    def test_compatibility_with_existing_weather_records(self):
        retrieved = _utc(2026, 5, 1, 0, 0, 0)
        record = make_record(_utc(2026, 5, 1, 10, 0, 0), retrieved)
        sequence = build_forecast_sequence([record])
        assert sequence.points[0].weather["temperature"] == 35.0

    def test_compatibility_with_thermal_and_risk_records(self):
        record = CanonicalWeatherRecord(
            location=Location(latitude=28.6139, longitude=77.2090),
            forecast_valid_at=_utc(2026, 5, 1, 10),
            retrieved_at=_utc(2026, 5, 1, 0),
            weather=WeatherData(
                temperature=41.0,
                relative_humidity=50.0,
                wind_speed=1.0,
                shortwave_radiation=800.0,
                dew_point=28.0,
            ),
            metadata=WeatherMetadata(
                source=WeatherSource.OPEN_METEO,
                requested_location=RequestedLocation(latitude=28.6139, longitude=77.2090),
                returned_location=ReturnedLocation(latitude=28.576448, longitude=77.18678),
            ),
        )
        spatial = SpatialAssociation(
            district_id="07_001",
            district_name="Delhi",
            state_id="07",
            state_name="Delhi",
            status=SpatialAssociationStatus.ASSIGNED,
        )
        chapter1 = Chapter1Pipeline().evaluate(record, spatial, persistence_hours=4)
        payload = record.model_dump()
        payload["thermal_result"] = chapter1.thermal.to_dict()
        payload["risk_result"] = chapter1.risk.to_dict()
        point = build_forecast_point(payload)
        assert point.thermal_result["overall_classification"] in {"HIGH", "VERY_HIGH", "EXTREME"}
        assert point.risk_result["risk_score"] > 0
        assert point.forecast_lineage_type == FORECAST_LINEAGE_TYPE_RETRIEVAL

    def test_multiple_points_inside_a_district_remain_separate_sequences(self):
        retrieved = _utc(2026, 8, 30, 10, 0, 0)
        point_a = make_hourly_records(retrieved, range(3), returned=(28.576448, 77.18678))
        point_b = make_hourly_records(retrieved, range(3), returned=(28.65, 77.25))
        snapshots = group_forecast_snapshots(point_a + point_b)
        assert len(snapshots) == 2
        locations = {(s.returned_latitude, s.returned_longitude) for s in snapshots}
        assert locations == {(28.576448, 77.18678), (28.65, 77.25)}


class TestDatabaseRetrievalLineage:
    def test_same_valid_time_different_retrievals_are_not_collapsed(self):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        session = sessionmaker(bind=engine)()

        valid = _utc(2026, 8, 31, 12, 0, 0)
        first = annotate_forecast_metadata(make_record(valid, _utc(2026, 8, 30, 10, 0, 0)).model_dump())
        second = annotate_forecast_metadata(make_record(valid, _utc(2026, 8, 30, 16, 0, 0)).model_dump())

        first_id = save_weather_record(first, session, skip_duplicates=True)
        second_id = save_weather_record(second, session, skip_duplicates=True)
        duplicate_of_first = save_weather_record(first, session, skip_duplicates=True)

        assert first_id is not None
        assert second_id is not None
        assert first_id != second_id
        assert duplicate_of_first is None
        assert check_duplicate_exists(
            first["location"]["latitude"],
            first["location"]["longitude"],
            first["forecast_valid_at"],
            first["metadata"]["source"],
            session,
            retrieved_at=first["retrieved_at"],
            forecast_snapshot_id=first["forecast_snapshot_id"],
        )
        session.close()
