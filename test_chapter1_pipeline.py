"""
Deterministic integration test for the Chapter 1 analytical pipeline.
"""
from datetime import datetime, timezone

from chapter1_pipeline import Chapter1Pipeline
from models import (
    CanonicalWeatherRecord, Location, RequestedLocation, ReturnedLocation,
    WeatherData, WeatherMetadata, WeatherSource
)
from spatial import SpatialAssociation, SpatialAssociationStatus


def test_chapter1_pipeline_connects_weather_spatial_thermal_and_risk():
    record = CanonicalWeatherRecord(
        location=Location(latitude=28.6139, longitude=77.2090),
        forecast_valid_at=datetime(2026, 5, 1, 10, tzinfo=timezone.utc),
        retrieved_at=datetime(2026, 5, 1, 0, tzinfo=timezone.utc),
        weather=WeatherData(
            temperature=41.0,
            relative_humidity=50.0,
            wind_speed=1.0,
            shortwave_radiation=800.0,
            dew_point=28.0,
            wind_direction=180.0,
            pressure=1002.0,
            cloud_cover=15.0,
            precipitation=0.0,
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

    result = Chapter1Pipeline().evaluate(record, spatial, persistence_hours=4)
    output = result.to_dict()

    assert output["spatial_association"]["district_name"] == "Delhi"
    assert output["thermal"]["overall_classification"] in {"HIGH", "VERY_HIGH", "EXTREME"}
    assert output["risk"]["risk_score"] > 0
    assert output["risk"]["input_provenance"]["hazard_source"] == "unit_6_thermal_engine"
    assert output["decision_support"] is not None
    assert output["decision_support"]["risk_summary"]["risk_score"] == output["risk"]["risk_score"]
    assert "alert_level" in output["decision_support"]["alert"]
