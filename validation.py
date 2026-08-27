"""
Weather data validation layer for resQ Heatwave Early Warning System.
"""
from datetime import datetime, timezone, timedelta
from typing import Optional, List, Dict, Any
from enum import Enum
from models import CanonicalWeatherRecord


class ValidationStatus(str, Enum):
    """Validation status enumeration."""
    VALID = "valid"
    INVALID = "invalid"
    INCOMPLETE = "incomplete"


class DataType(str, Enum):
    """Data type enumeration."""
    CURRENT = "current"
    FORECAST = "forecast"


class ValidationError:
    """Represents a validation error."""
    def __init__(self, field: str, reason: str, value: Any = None):
        self.field = field
        self.reason = reason
        self.value = value
    
    def __str__(self):
        return f"{self.field}: {self.reason} (value: {self.value})"


class WeatherValidator:
    """Validator for canonical weather records."""
    
    # Physical reasonable ranges (allowing for extreme conditions)
    TEMPERATURE_RANGE = (-80, 70)  # °C - allows extreme heat/cold
    HUMIDITY_RANGE = (0, 100)  # %
    WIND_SPEED_RANGE = (0, 150)  # m/s - allows extreme winds
    WIND_DIRECTION_RANGE = (0, 360)  # degrees
    PRESSURE_RANGE = (500, 1100)  # hPa - allows extreme pressure
    PRECIPITATION_RANGE = (0, 1000)  # mm - allows extreme rainfall
    RADIATION_RANGE = (0, 1400)  # W/m² - solar constant
    
    def __init__(self):
        self.errors: List[ValidationError] = []
        self.warnings: List[ValidationError] = []
    
    def validate_record(self, record: CanonicalWeatherRecord) -> ValidationStatus:
        """
        Validate a canonical weather record.
        
        Args:
            record: Canonical weather record to validate
        
        Returns:
            ValidationStatus enum
        """
        self.errors = []
        self.warnings = []
        
        # Validate location
        self._validate_location(record)
        
        # Validate timestamps
        self._validate_timestamps(record)
        
        # Validate weather data
        self._validate_weather_data(record)
        
        # Determine status
        if self.errors:
            return ValidationStatus.INVALID
        elif self.warnings:
            return ValidationStatus.INCOMPLETE
        else:
            return ValidationStatus.VALID
    
    def _validate_location(self, record: CanonicalWeatherRecord) -> None:
        """Validate location coordinates."""
        lat = record.location.latitude
        lon = record.location.longitude
        
        if not -90 <= lat <= 90:
            self.errors.append(ValidationError("latitude", "out of range [-90, 90]", lat))
        
        if not -180 <= lon <= 180:
            self.errors.append(ValidationError("longitude", "out of range [-180, 180]", lon))
    
    def _validate_timestamps(self, record: CanonicalWeatherRecord) -> None:
        """Validate timestamps."""
        forecast_time = record.forecast_valid_at
        retrieved_time = record.retrieved_at
        
        # Check timezone awareness
        if forecast_time.tzinfo is None:
            self.errors.append(ValidationError("forecast_valid_at", "not timezone-aware", forecast_time))
        
        if retrieved_time.tzinfo is None:
            self.errors.append(ValidationError("retrieved_at", "not timezone-aware", retrieved_time))
        
        # Check UTC
        if forecast_time.tzinfo and forecast_time.utcoffset() != timedelta(0):
            self.errors.append(ValidationError("forecast_valid_at", "not in UTC", forecast_time))
        
        if retrieved_time.tzinfo and retrieved_time.utcoffset() != timedelta(0):
            self.errors.append(ValidationError("retrieved_at", "not in UTC", retrieved_time))
    
    def _validate_weather_data(self, record: CanonicalWeatherRecord) -> None:
        """Validate weather data values."""
        weather = record.weather
        
        # Temperature
        if weather.temperature is not None:
            if not isinstance(weather.temperature, (int, float)):
                self.errors.append(ValidationError("temperature", "not numeric", weather.temperature))
            elif not self.TEMPERATURE_RANGE[0] <= weather.temperature <= self.TEMPERATURE_RANGE[1]:
                self.errors.append(ValidationError("temperature", f"out of range {self.TEMPERATURE_RANGE}", weather.temperature))
        else:
            self.warnings.append(ValidationError("temperature", "missing", None))
        
        # Relative humidity
        if weather.relative_humidity is not None:
            if not isinstance(weather.relative_humidity, (int, float)):
                self.errors.append(ValidationError("relative_humidity", "not numeric", weather.relative_humidity))
            elif not self.HUMIDITY_RANGE[0] <= weather.relative_humidity <= self.HUMIDITY_RANGE[1]:
                self.errors.append(ValidationError("relative_humidity", f"out of range {self.HUMIDITY_RANGE}", weather.relative_humidity))
        else:
            self.warnings.append(ValidationError("relative_humidity", "missing", None))
        
        # Wind speed
        if weather.wind_speed is not None:
            if not isinstance(weather.wind_speed, (int, float)):
                self.errors.append(ValidationError("wind_speed", "not numeric", weather.wind_speed))
            elif weather.wind_speed < 0:
                self.errors.append(ValidationError("wind_speed", "negative", weather.wind_speed))
            elif not self.WIND_SPEED_RANGE[0] <= weather.wind_speed <= self.WIND_SPEED_RANGE[1]:
                self.warnings.append(ValidationError("wind_speed", f"extreme value {self.WIND_SPEED_RANGE}", weather.wind_speed))
        else:
            self.warnings.append(ValidationError("wind_speed", "missing", None))
        
        # Wind direction
        if weather.wind_direction is not None:
            if not isinstance(weather.wind_direction, (int, float)):
                self.errors.append(ValidationError("wind_direction", "not numeric", weather.wind_direction))
            elif not self.WIND_DIRECTION_RANGE[0] <= weather.wind_direction <= self.WIND_DIRECTION_RANGE[1]:
                self.errors.append(ValidationError("wind_direction", f"out of range {self.WIND_DIRECTION_RANGE}", weather.wind_direction))
        
        # Wind gust
        if weather.wind_gust is not None:
            if not isinstance(weather.wind_gust, (int, float)):
                self.errors.append(ValidationError("wind_gust", "not numeric", weather.wind_gust))
            elif weather.wind_gust < 0:
                self.errors.append(ValidationError("wind_gust", "negative", weather.wind_gust))
        
        # Pressure
        if weather.pressure is not None:
            if not isinstance(weather.pressure, (int, float)):
                self.errors.append(ValidationError("pressure", "not numeric", weather.pressure))
            elif not self.PRESSURE_RANGE[0] <= weather.pressure <= self.PRESSURE_RANGE[1]:
                self.errors.append(ValidationError("pressure", f"out of range {self.PRESSURE_RANGE}", weather.pressure))
        
        # Precipitation
        if weather.precipitation is not None:
            if not isinstance(weather.precipitation, (int, float)):
                self.errors.append(ValidationError("precipitation", "not numeric", weather.precipitation))
            elif weather.precipitation < 0:
                self.errors.append(ValidationError("precipitation", "negative", weather.precipitation))
            elif not self.PRECIPITATION_RANGE[0] <= weather.precipitation <= self.PRECIPITATION_RANGE[1]:
                self.warnings.append(ValidationError("precipitation", f"extreme value {self.PRECIPITATION_RANGE}", weather.precipitation))
        
        # Radiation fields
        for field_name, value in [
            ("shortwave_radiation", weather.shortwave_radiation),
            ("direct_radiation", weather.direct_radiation),
            ("diffuse_radiation", weather.diffuse_radiation)
        ]:
            if value is not None:
                if not isinstance(value, (int, float)):
                    self.errors.append(ValidationError(field_name, "not numeric", value))
                elif value < 0:
                    self.errors.append(ValidationError(field_name, "negative", value))
                elif not self.RADIATION_RANGE[0] <= value <= self.RADIATION_RANGE[1]:
                    self.warnings.append(ValidationError(field_name, f"extreme value {self.RADIATION_RANGE}", value))
        
        # Cloud cover
        if weather.cloud_cover is not None:
            if not isinstance(weather.cloud_cover, (int, float)):
                self.errors.append(ValidationError("cloud_cover", "not numeric", weather.cloud_cover))
            elif not self.HUMIDITY_RANGE[0] <= weather.cloud_cover <= self.HUMIDITY_RANGE[1]:
                self.errors.append(ValidationError("cloud_cover", f"out of range {self.HUMIDITY_RANGE}", weather.cloud_cover))
    
    def get_errors(self) -> List[str]:
        """Get validation error messages."""
        return [str(e) for e in self.errors]
    
    def get_warnings(self) -> List[str]:
        """Get validation warning messages."""
        return [str(w) for w in self.warnings]


def classify_data_type(record: CanonicalWeatherRecord, current_time: Optional[datetime] = None) -> DataType:
    """
    Classify a weather record as current or forecast based on timestamps.
    
    Args:
        record: Canonical weather record
        current_time: Reference time for classification (defaults to now)
    
    Returns:
        DataType enum (CURRENT or FORECAST)
    """
    if current_time is None:
        current_time = datetime.now(timezone.utc)
    
    # If forecast valid time is within 1 hour of current time, treat as current
    time_diff = abs((record.forecast_valid_at - current_time).total_seconds())
    
    if time_diff <= 3600:  # 1 hour threshold
        return DataType.CURRENT
    else:
        return DataType.FORECAST
