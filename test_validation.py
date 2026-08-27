"""
Unit tests for weather data validation layer.
"""
import pytest
from datetime import datetime, timezone, timedelta
from validation import WeatherValidator, ValidationStatus, ValidationError, classify_data_type, DataType
from models import (
    CanonicalWeatherRecord, WeatherData, WeatherMetadata, 
    Location, RequestedLocation, ReturnedLocation, WeatherSource
)


class TestWeatherValidator:
    """Test suite for WeatherValidator."""
    
    @pytest.fixture
    def validator(self):
        """Create a WeatherValidator instance."""
        return WeatherValidator()
    
    @pytest.fixture
    def valid_record(self):
        """Create a valid weather record for testing."""
        return CanonicalWeatherRecord(
            location=Location(latitude=28.6139, longitude=77.2090),
            forecast_valid_at=datetime.now(timezone.utc),
            retrieved_at=datetime.now(timezone.utc),
            weather=WeatherData(
                temperature=30.5,
                relative_humidity=65.0,
                wind_speed=3.5,
                shortwave_radiation=200.0,
                dew_point=23.0,
                wind_direction=180,
                wind_gust=5.0,
                direct_radiation=150.0,
                diffuse_radiation=50.0,
                pressure=1013.0,
                cloud_cover=20.0,
                precipitation=0.0
            ),
            metadata=WeatherMetadata(
                source=WeatherSource.OPEN_METEO,
                model_info="test",
                requested_location=RequestedLocation(latitude=28.6139, longitude=77.2090),
                returned_location=ReturnedLocation(latitude=28.576448, longitude=77.18678)
            )
        )
    
    def test_valid_record_passes_validation(self, validator, valid_record):
        """Test that a valid record passes validation."""
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.VALID
        assert len(validator.errors) == 0
    
    def test_invalid_latitude(self, validator, valid_record):
        """Test that invalid latitude fails validation."""
        valid_record.location.latitude = 95.0  # Out of range
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("latitude" in str(e) for e in validator.errors)
    
    def test_invalid_longitude(self, validator, valid_record):
        """Test that invalid longitude fails validation."""
        valid_record.location.longitude = 200.0  # Out of range
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("longitude" in str(e) for e in validator.errors)
    
    def test_temperature_out_of_range(self, validator, valid_record):
        """Test that extreme temperature fails validation."""
        valid_record.weather.temperature = 100.0  # Out of range
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("temperature" in str(e) for e in validator.errors)
    
    def test_temperature_negative_extreme(self, validator, valid_record):
        """Test that extreme negative temperature fails validation."""
        valid_record.weather.temperature = -100.0  # Out of range
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("temperature" in str(e) for e in validator.errors)
    
    def test_humidity_out_of_range(self, validator, valid_record):
        """Test that invalid humidity fails validation."""
        valid_record.weather.relative_humidity = 150.0  # Out of range
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("relative_humidity" in str(e) for e in validator.errors)
    
    def test_humidity_negative(self, validator, valid_record):
        """Test that negative humidity fails validation."""
        valid_record.weather.relative_humidity = -10.0
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("relative_humidity" in str(e) for e in validator.errors)
    
    def test_wind_speed_negative(self, validator, valid_record):
        """Test that negative wind speed fails validation."""
        valid_record.weather.wind_speed = -5.0
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("wind_speed" in str(e) for e in validator.errors)
    
    def test_wind_direction_out_of_range(self, validator, valid_record):
        """Test that invalid wind direction fails validation."""
        valid_record.weather.wind_direction = 400.0  # Out of range
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("wind_direction" in str(e) for e in validator.errors)
    
    def test_pressure_out_of_range(self, validator, valid_record):
        """Test that invalid pressure fails validation."""
        valid_record.weather.pressure = 1200.0  # Out of range
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("pressure" in str(e) for e in validator.errors)
    
    def test_precipitation_negative(self, validator, valid_record):
        """Test that negative precipitation fails validation."""
        valid_record.weather.precipitation = -5.0
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("precipitation" in str(e) for e in validator.errors)
    
    def test_radiation_negative(self, validator, valid_record):
        """Test that negative radiation fails validation."""
        valid_record.weather.shortwave_radiation = -100.0
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("shortwave_radiation" in str(e) for e in validator.errors)
    
    def test_cloud_cover_out_of_range(self, validator, valid_record):
        """Test that invalid cloud cover fails validation."""
        valid_record.weather.cloud_cover = 150.0  # Out of range
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("cloud_cover" in str(e) for e in validator.errors)
    
    def test_missing_required_field_creates_warning(self, validator, valid_record):
        """Test that missing required field creates warning, not error."""
        valid_record.weather.temperature = None
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INCOMPLETE
        assert len(validator.warnings) > 0
        assert any("temperature" in str(w) for w in validator.warnings)
    
    def test_non_numeric_temperature_fails(self, validator, valid_record):
        """Test that non-numeric temperature fails validation."""
        valid_record.weather.temperature = "invalid"
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("temperature" in str(e) for e in validator.errors)
    
    def test_timezone_aware_timestamp_required(self, validator, valid_record):
        """Test that timezone-aware timestamp is required."""
        valid_record.forecast_valid_at = datetime.now()  # No timezone
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("forecast_valid_at" in str(e) for e in validator.errors)
    
    def test_utc_timestamp_required(self, validator, valid_record):
        """Test that UTC timestamp is required."""
        # Create a non-UTC timezone
        from datetime import timezone as tz
        non_utc = tz(timedelta(hours=5, minutes=30))
        valid_record.forecast_valid_at = datetime.now(non_utc)
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert any("UTC" in str(e) for e in validator.errors)
    
    def test_extreme_heat_allowed(self, validator, valid_record):
        """Test that extreme heat (within range) is allowed."""
        valid_record.weather.temperature = 55.0  # Extreme but within range
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.VALID
    
    def test_extreme_wind_allowed(self, validator, valid_record):
        """Test that extreme wind (within range) is allowed."""
        valid_record.weather.wind_speed = 40.0  # Extreme but within range
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.VALID
    
    def test_multiple_errors_accumulated(self, validator, valid_record):
        """Test that multiple validation errors are accumulated."""
        valid_record.location.latitude = 95.0
        valid_record.weather.temperature = 100.0
        valid_record.weather.relative_humidity = 150.0
        
        status = validator.validate_record(valid_record)
        assert status == ValidationStatus.INVALID
        assert len(validator.errors) >= 3


class TestDataTypeClassification:
    """Test suite for data type classification."""
    
    def test_current_data_classification(self):
        """Test classification of current data."""
        now = datetime.now(timezone.utc)
        record = CanonicalWeatherRecord(
            location=Location(latitude=28.6139, longitude=77.2090),
            forecast_valid_at=now,
            retrieved_at=now,
            weather=WeatherData(temperature=30.0),
            metadata=WeatherMetadata(
                source=WeatherSource.OPEN_METEO,
                requested_location=RequestedLocation(latitude=28.6139, longitude=77.2090),
                returned_location=ReturnedLocation(latitude=28.576448, longitude=77.18678)
            )
        )
        
        data_type = classify_data_type(record, now)
        assert data_type == DataType.CURRENT
    
    def test_forecast_data_classification(self):
        """Test classification of forecast data."""
        now = datetime.now(timezone.utc)
        future = now + timedelta(hours=24)
        
        record = CanonicalWeatherRecord(
            location=Location(latitude=28.6139, longitude=77.2090),
            forecast_valid_at=future,
            retrieved_at=now,
            weather=WeatherData(temperature=30.0),
            metadata=WeatherMetadata(
                source=WeatherSource.OPEN_METEO,
                requested_location=RequestedLocation(latitude=28.6139, longitude=77.2090),
                returned_location=ReturnedLocation(latitude=28.576448, longitude=77.18678)
            )
        )
        
        data_type = classify_data_type(record, now)
        assert data_type == DataType.FORECAST
    
    def test_near_future_classification(self):
        """Test classification of near-future data as current."""
        now = datetime.now(timezone.utc)
        near_future = now + timedelta(minutes=30)
        
        record = CanonicalWeatherRecord(
            location=Location(latitude=28.6139, longitude=77.2090),
            forecast_valid_at=near_future,
            retrieved_at=now,
            weather=WeatherData(temperature=30.0),
            metadata=WeatherMetadata(
                source=WeatherSource.OPEN_METEO,
                requested_location=RequestedLocation(latitude=28.6139, longitude=77.2090),
                returned_location=ReturnedLocation(latitude=28.576448, longitude=77.18678)
            )
        )
        
        data_type = classify_data_type(record, now)
        assert data_type == DataType.CURRENT
    
    def test_historical_data_classification(self):
        """Test classification of historical data as forecast."""
        now = datetime.now(timezone.utc)
        past = now - timedelta(hours=24)
        
        record = CanonicalWeatherRecord(
            location=Location(latitude=28.6139, longitude=77.2090),
            forecast_valid_at=past,
            retrieved_at=now,
            weather=WeatherData(temperature=30.0),
            metadata=WeatherMetadata(
                source=WeatherSource.OPEN_METEO,
                requested_location=RequestedLocation(latitude=28.6139, longitude=77.2090),
                returned_location=ReturnedLocation(latitude=28.576448, longitude=77.18678)
            )
        )
        
        data_type = classify_data_type(record, now)
        assert data_type == DataType.FORECAST


class TestValidationError:
    """Test suite for ValidationError class."""
    
    def test_validation_error_string_representation(self):
        """Test ValidationError string representation."""
        error = ValidationError("temperature", "out of range", 100.0)
        error_str = str(error)
        assert "temperature" in error_str
        assert "out of range" in error_str
        assert "100.0" in error_str


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
