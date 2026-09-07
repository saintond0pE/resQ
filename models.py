"""
Canonical weather data models for resQ Heatwave Early Warning System.
"""
from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator
from enum import Enum


class WeatherSource(str, Enum):
    """Weather data source identifiers."""
    OPEN_METEO = "open-meteo"
    IMD = "imd"


class Location(BaseModel):
    """Location information."""
    latitude: float = Field(..., ge=-90, le=90, description="Latitude in WGS84")
    longitude: float = Field(..., ge=-180, le=180, description="Longitude in WGS84")
    source_location_id: Optional[str] = Field(None, description="Optional source location identifier")


class RequestedLocation(BaseModel):
    """Requested location coordinates."""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class ReturnedLocation(BaseModel):
    """Returned model-grid location coordinates."""
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)


class WeatherData(BaseModel):
    """Core weather variables."""
    temperature: Optional[float] = Field(None, description="Temperature in °C")
    relative_humidity: Optional[float] = Field(None, ge=0, le=100, description="Relative humidity in %")
    wind_speed: Optional[float] = Field(None, ge=0, description="Wind speed in m/s")
    shortwave_radiation: Optional[float] = Field(None, ge=0, description="Shortwave radiation in W/m²")
    dew_point: Optional[float] = Field(None, description="Dew point in °C")
    wind_direction: Optional[float] = Field(None, ge=0, le=360, description="Wind direction in degrees")
    wind_gust: Optional[float] = Field(None, ge=0, description="Wind gust in m/s")
    direct_radiation: Optional[float] = Field(None, ge=0, description="Direct radiation in W/m²")
    diffuse_radiation: Optional[float] = Field(None, ge=0, description="Diffuse radiation in W/m²")
    pressure: Optional[float] = Field(None, ge=0, description="Pressure in hPa")
    cloud_cover: Optional[float] = Field(None, ge=0, le=100, description="Cloud cover in %")
    precipitation: Optional[float] = Field(None, ge=0, description="Precipitation in mm")
    daily_max_temperature: Optional[float] = Field(None, description="Daily max temperature in °C")
    daily_min_temperature: Optional[float] = Field(None, description="Daily min temperature in °C")


class WeatherMetadata(BaseModel):
    """Weather data metadata."""
    source: WeatherSource = Field(..., description="Data source identifier")
    model_info: Optional[str] = Field(None, description="Model information from source")
    requested_location: RequestedLocation
    returned_location: ReturnedLocation


class CanonicalWeatherRecord(BaseModel):
    """
    Canonical weather record representing a single time point.
    
    This is the internal canonical representation after normalization
    from external API responses.
    """
    location: Location
    forecast_valid_at: datetime = Field(..., description="Forecast valid time in UTC ISO-8601")
    retrieved_at: datetime = Field(..., description="Data retrieval timestamp in UTC ISO-8601")
    weather: WeatherData
    metadata: WeatherMetadata
    
    @field_validator('forecast_valid_at', 'retrieved_at')
    @classmethod
    def validate_utc_datetime(cls, v: datetime) -> datetime:
        """Ensure datetime is timezone-aware UTC."""
        if v.tzinfo is None:
            raise ValueError("Datetime must be timezone-aware")
        if v.tzinfo.utcoffset(v) != timedelta(0):
            raise ValueError("Datetime must be in UTC")
        return v
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class RawWeatherResponse(BaseModel):
    """Raw API response preservation."""
    source: WeatherSource
    requested_location: RequestedLocation
    response_data: dict
    retrieved_at: datetime
    response_time_ms: Optional[float] = None


# Import timedelta for validator
from datetime import timedelta


class PipelineRunStatus(str, Enum):
    """Pipeline execution status."""
    STARTED = "STARTED"
    SUCCESS = "SUCCESS"
    PARTIAL_SUCCESS = "PARTIAL_SUCCESS"
    FAILED = "FAILED"


class FreshnessStatus(str, Enum):
    """Data freshness classification."""
    FRESH = "FRESH"
    AGING = "AGING"
    STALE = "STALE"
    UNAVAILABLE = "UNAVAILABLE"


class PipelineRunResult(BaseModel):
    """Structured pipeline run result contract."""
    run_id: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    status: PipelineRunStatus
    source: str = "open-meteo"
    points_requested: int = 0
    points_processed: int = 0
    points_failed: int = 0
    districts_processed: int = 0
    alerts_generated: int = 0
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    duration_seconds: float = 0.0
    data_timestamp: Optional[datetime] = None
    forecast_valid_range: Optional[dict[str, str]] = None
    freshness: FreshnessStatus = FreshnessStatus.UNAVAILABLE
    source_health: Optional[dict] = None

    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }

