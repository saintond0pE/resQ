"""
Focused unit tests for weather parser, normalization, and error handling.
"""
import pytest
from datetime import datetime, timezone
from weather_parser import WeatherParser
from models import (
    RawWeatherResponse, WeatherSource, RequestedLocation,
    CanonicalWeatherRecord
)


class TestWeatherParser:
    """Test suite for WeatherParser."""
    
    @pytest.fixture
    def parser(self):
        """Create a WeatherParser instance."""
        return WeatherParser()
    
    @pytest.fixture
    def valid_raw_response(self):
        """Create a valid raw response for testing."""
        return RawWeatherResponse(
            source=WeatherSource.OPEN_METEO,
            requested_location=RequestedLocation(latitude=28.6139, longitude=77.2090),
            response_data={
                "latitude": 28.576448,
                "longitude": 77.18678,
                "generationtime_ms": "0.188",
                "hourly": {
                    "time": ["2024-08-27T00:00:00Z", "2024-08-27T01:00:00Z"],
                    "temperature_2m": [30.5, 31.0],
                    "relative_humidity_2m": [65.0, 63.0],
                    "wind_speed_10m": [3.5, 4.0],
                    "shortwave_radiation": [200.0, 150.0],
                    "dew_point_2m": [23.0, 23.5],
                    "wind_direction_10m": [180, 190],
                    "wind_gusts_10m": [5.0, 6.0],
                    "direct_radiation": [150.0, 100.0],
                    "diffuse_radiation": [50.0, 50.0],
                    "pressure_msl": [1013.0, 1013.5],
                    "cloud_cover": [20.0, 25.0],
                    "precipitation": [0.0, 0.0]
                },
                "daily": {
                    "time": ["2024-08-27"],
                    "temperature_2m_max": [35.0],
                    "temperature_2m_min": [28.0]
                }
            },
            retrieved_at=datetime.now(timezone.utc),
            response_time_ms=500.0
        )
    
    def test_parse_valid_response(self, parser, valid_raw_response):
        """Test parsing a valid Open-Meteo response."""
        records = parser.parse_hourly_records(valid_raw_response)
        
        assert len(records) == 2
        assert all(isinstance(record, CanonicalWeatherRecord) for record in records)
    
    def test_mvp_variable_mapping(self, parser, valid_raw_response):
        """Test that MVP variables map correctly."""
        records = parser.parse_hourly_records(valid_raw_response)
        
        first_record = records[0]
        
        # Check MVP fields are present and have correct values
        assert first_record.weather.temperature == 30.5
        assert first_record.weather.relative_humidity == 65.0
        assert first_record.weather.wind_speed == 3.5
        assert first_record.weather.shortwave_radiation == 200.0
    
    def test_wind_speed_units_m_s(self, parser, valid_raw_response):
        """Test that wind speed is represented in m/s."""
        records = parser.parse_hourly_records(valid_raw_response)
        
        # Open-Meteo returns in m/s when requested with wind_speed_unit=ms
        # Our client explicitly requests m/s
        for record in records:
            if record.weather.wind_speed is not None:
                # Wind speed should be in reasonable m/s range (0-50 m/s)
                assert 0 <= record.weather.wind_speed <= 50
    
    def test_temperature_units_celsius(self, parser, valid_raw_response):
        """Test that temperature is in °C."""
        records = parser.parse_hourly_records(valid_raw_response)
        
        for record in records:
            if record.weather.temperature is not None:
                # Temperature should be in reasonable °C range (-50 to 60)
                assert -50 <= record.weather.temperature <= 60
    
    def test_humidity_units_percent(self, parser, valid_raw_response):
        """Test that humidity is in %."""
        records = parser.parse_hourly_records(valid_raw_response)
        
        for record in records:
            if record.weather.relative_humidity is not None:
                # Humidity should be in % (0-100)
                assert 0 <= record.weather.relative_humidity <= 100
    
    def test_radiation_units_w_m2(self, parser, valid_raw_response):
        """Test that radiation is in W/m²."""
        records = parser.parse_hourly_records(valid_raw_response)
        
        for record in records:
            if record.weather.shortwave_radiation is not None:
                # Radiation should be in reasonable W/m² range (0-1400)
                assert 0 <= record.weather.shortwave_radiation <= 1400
    
    def test_forecast_timestamps_utc(self, parser, valid_raw_response):
        """Test that forecast timestamps are in UTC ISO-8601."""
        records = parser.parse_hourly_records(valid_raw_response)
        
        for record in records:
            assert record.forecast_valid_at.tzinfo == timezone.utc
            assert record.retrieved_at.tzinfo == timezone.utc
    
    def test_retrieved_at_distinct_from_forecast_valid_at(self, parser, valid_raw_response):
        """Test that retrieved_at is distinct from forecast_valid_at."""
        records = parser.parse_hourly_records(valid_raw_response)
        
        for record in records:
            # Retrieved time should be after or equal to forecast valid time
            # (for historical data) or before (for forecasts)
            # They should not be identical
            assert record.retrieved_at != record.forecast_valid_at
    
    def test_requested_vs_returned_coordinates(self, parser, valid_raw_response):
        """Test that requested and returned coordinates are preserved."""
        records = parser.parse_hourly_records(valid_raw_response)
        
        first_record = records[0]
        
        # Requested coordinates
        assert first_record.metadata.requested_location.latitude == 28.6139
        assert first_record.metadata.requested_location.longitude == 77.2090
        
        # Returned coordinates (may differ from requested)
        assert first_record.metadata.returned_location.latitude == 28.576448
        assert first_record.metadata.returned_location.longitude == 77.18678
        
        # They should be distinguishable
        assert (first_record.metadata.requested_location.latitude != 
                first_record.metadata.returned_location.latitude or
                first_record.metadata.requested_location.longitude !=
                first_record.metadata.returned_location.longitude)
    
    def test_missing_mvp_field_handling(self, parser):
        """Test that empty MVP field array raises validation error."""
        # Create response with empty temperature array
        invalid_response = RawWeatherResponse(
            source=WeatherSource.OPEN_METEO,
            requested_location=RequestedLocation(latitude=28.6139, longitude=77.2090),
            response_data={
                "latitude": 28.576448,
                "longitude": 77.18678,
                "generationtime_ms": "0.188",
                "hourly": {
                    "time": ["2024-08-27T00:00:00Z"],
                    "temperature_2m": [],  # Empty array - invalid
                    "relative_humidity_2m": [65.0],
                    "wind_speed_10m": [3.5],
                    "shortwave_radiation": [200.0]
                }
            },
            retrieved_at=datetime.now(timezone.utc),
            response_time_ms=500.0
        )
        
        # Should raise validation error for empty array
        with pytest.raises(ValueError, match="Invalid or empty array"):
            parser.parse_hourly_records(invalid_response)
    
    def test_invalid_response_structure(self, parser):
        """Test that invalid response structure raises error."""
        invalid_response = RawWeatherResponse(
            source=WeatherSource.OPEN_METEO,
            requested_location=RequestedLocation(latitude=28.6139, longitude=77.2090),
            response_data={
                "latitude": 28.576448,
                "longitude": 77.18678,
                # Missing 'hourly' key
            },
            retrieved_at=datetime.now(timezone.utc),
            response_time_ms=500.0
        )
        
        with pytest.raises(ValueError, match="Missing 'hourly'"):
            parser.parse_hourly_records(invalid_response)
    
    def test_missing_required_hourly_field(self, parser):
        """Test that missing required hourly field raises error."""
        invalid_response = RawWeatherResponse(
            source=WeatherSource.OPEN_METEO,
            requested_location=RequestedLocation(latitude=28.6139, longitude=77.2090),
            response_data={
                "latitude": 28.576448,
                "longitude": 77.18678,
                "hourly": {
                    "time": ["2024-08-27T00:00:00Z"],
                    # Missing temperature_2m
                    "relative_humidity_2m": [65.0],
                    "wind_speed_10m": [3.5],
                    "shortwave_radiation": [200.0]
                }
            },
            retrieved_at=datetime.now(timezone.utc),
            response_time_ms=500.0
        )
        
        with pytest.raises(ValueError, match="Missing required hourly field"):
            parser.parse_hourly_records(invalid_response)
    
    def test_mvp_completeness_check(self, parser, valid_raw_response):
        """Test MVP completeness check."""
        records = parser.parse_hourly_records(valid_raw_response)
        
        for record in records:
            assert parser.check_mvp_completeness(record) is True
    
    def test_mvp_incompleteness_check(self, parser):
        """Test MVP incompleteness detection."""
        incomplete_response = RawWeatherResponse(
            source=WeatherSource.OPEN_METEO,
            requested_location=RequestedLocation(latitude=28.6139, longitude=77.2090),
            response_data={
                "latitude": 28.576448,
                "longitude": 77.18678,
                "generationtime_ms": "0.188",
                "hourly": {
                    "time": ["2024-08-27T00:00:00Z"],
                    "temperature_2m": [30.5],
                    "relative_humidity_2m": [65.0],
                    "wind_speed_10m": [None],  # Missing wind speed
                    "shortwave_radiation": [200.0]
                }
            },
            retrieved_at=datetime.now(timezone.utc),
            response_time_ms=500.0
        )
        
        records = parser.parse_hourly_records(incomplete_response)
        
        assert parser.check_mvp_completeness(records[0]) is False
    
    def test_no_fake_data_for_missing_fields(self, parser):
        """Test that missing fields don't become fake values."""
        incomplete_response = RawWeatherResponse(
            source=WeatherSource.OPEN_METEO,
            requested_location=RequestedLocation(latitude=28.6139, longitude=77.2090),
            response_data={
                "latitude": 28.576448,
                "longitude": 77.18678,
                "generationtime_ms": "0.188",
                "hourly": {
                    "time": ["2024-08-27T00:00:00Z"],
                    "temperature_2m": [30.5],
                    "relative_humidity_2m": [65.0],
                    "wind_speed_10m": [3.5],
                    "shortwave_radiation": [200.0]
                    # Missing optional fields like dew_point
                }
            },
            retrieved_at=datetime.now(timezone.utc),
            response_time_ms=500.0
        )
        
        records = parser.parse_hourly_records(incomplete_response)
        
        # Optional fields should be None, not fake values
        assert records[0].weather.dew_point is None
        assert records[0].weather.wind_direction is None
        assert records[0].weather.precipitation is None
    
    def test_hourly_forecast_structure(self, parser, valid_raw_response):
        """Test that hourly forecast records are preserved as time-series."""
        records = parser.parse_hourly_records(valid_raw_response)
        
        # Should have 2 records for 2 hours
        assert len(records) == 2
        
        # Each record should have distinct forecast_valid_at
        forecast_times = [r.forecast_valid_at for r in records]
        assert len(set(forecast_times)) == 2
        
        # Times should be 1 hour apart
        time_diff = (records[1].forecast_valid_at - records[0].forecast_valid_at).total_seconds()
        assert time_diff == 3600  # 1 hour in seconds


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
