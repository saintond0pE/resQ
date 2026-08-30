"""
Parser for normalizing Open-Meteo responses to canonical format.
"""
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any
from models import (
    CanonicalWeatherRecord, WeatherData, WeatherMetadata, 
    Location, RequestedLocation, ReturnedLocation, WeatherSource,
    RawWeatherResponse
)


class WeatherParser:
    """Parser for converting Open-Meteo responses to canonical format."""
    
    def __init__(self):
        self.required_fields = {
            'hourly': ['time', 'temperature_2m', 'relative_humidity_2m', 
                      'wind_speed_10m', 'shortwave_radiation']
        }
    
    def _parse_location(self, raw_response: RawWeatherResponse) -> tuple[Location, ReturnedLocation]:
        """
        Extract location information from raw response.
        
        Returns:
            Tuple of (Location, ReturnedLocation)
        """
        response_data = raw_response.response_data
        
        # Open-Meteo returns the requested coordinates in the response
        # The actual grid location may differ, but Open-Meteo doesn't explicitly
        # return the grid coordinates. We use the requested coordinates as returned.
        returned_latitude = response_data.get('latitude', raw_response.requested_location.latitude)
        returned_longitude = response_data.get('longitude', raw_response.requested_location.longitude)
        
        location = Location(
            latitude=raw_response.requested_location.latitude,
            longitude=raw_response.requested_location.longitude
        )
        
        returned_location = ReturnedLocation(
            latitude=returned_latitude,
            longitude=returned_longitude
        )
        
        return location, returned_location
    
    def _parse_weather_data(
        self,
        response_data: Dict[str, Any],
        hour_index: int
    ) -> WeatherData:
        """
        Parse weather data for a specific hour from the response.
        
        Args:
            response_data: Raw API response data
            hour_index: Index in the hourly arrays
        
        Returns:
            WeatherData object
        """
        hourly = response_data.get('hourly', {})
        
        # Extract hourly data
        weather_data = WeatherData(
            temperature=self._get_hourly_value(hourly, 'temperature_2m', hour_index),
            relative_humidity=self._get_hourly_value(hourly, 'relative_humidity_2m', hour_index),
            wind_speed=self._get_hourly_value(hourly, 'wind_speed_10m', hour_index),
            shortwave_radiation=self._get_hourly_value(hourly, 'shortwave_radiation', hour_index),
            dew_point=self._get_hourly_value(hourly, 'dew_point_2m', hour_index),
            wind_direction=self._get_hourly_value(hourly, 'wind_direction_10m', hour_index),
            wind_gust=self._get_hourly_value(hourly, 'wind_gusts_10m', hour_index),
            direct_radiation=self._get_hourly_value(hourly, 'direct_radiation', hour_index),
            diffuse_radiation=self._get_hourly_value(hourly, 'diffuse_radiation', hour_index),
            pressure=self._get_hourly_value(hourly, 'pressure_msl', hour_index),
            cloud_cover=self._get_hourly_value(hourly, 'cloud_cover', hour_index),
            precipitation=self._get_hourly_value(hourly, 'precipitation', hour_index)
        )
        
        # Add daily temperature extremes if available
        daily = response_data.get('daily', {})
        if daily:
            # For simplicity, use the first day's values
            # In production, match the hour to the correct day
            weather_data.daily_max_temperature = self._get_daily_value(daily, 'temperature_2m_max', 0)
            weather_data.daily_min_temperature = self._get_daily_value(daily, 'temperature_2m_min', 0)
        
        return weather_data
    
    def _get_hourly_value(
        self,
        hourly: Dict[str, Any],
        field: str,
        index: int
    ) -> Optional[float]:
        """Safely get a value from hourly arrays."""
        array = hourly.get(field, [])
        if isinstance(array, list) and 0 <= index < len(array):
            value = array[index]
            return float(value) if value is not None else None
        return None
    
    def _get_daily_value(
        self,
        daily: Dict[str, Any],
        field: str,
        index: int
    ) -> Optional[float]:
        """Safely get a value from daily arrays."""
        array = daily.get(field, [])
        if isinstance(array, list) and 0 <= index < len(array):
            value = array[index]
            return float(value) if value is not None else None
        return None
    
    def _parse_timestamp(self, timestamp_str: str) -> datetime:
        """
        Parse timestamp string to UTC datetime.
        
        Args:
            timestamp_str: ISO-8601 timestamp string
        
        Returns:
            UTC datetime object
        
        Raises:
            ValueError: If timestamp is invalid
        """
        try:
            # Open-Meteo returns timestamps in ISO-8601 format
            # Ensure they are treated as UTC
            dt = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc)
        except Exception as e:
            raise ValueError(f"Invalid timestamp format: {timestamp_str}") from e
    
    def _validate_response_structure(self, response_data: Dict[str, Any]) -> None:
        """
        Validate basic response structure.
        
        Args:
            response_data: Raw API response data
        
        Raises:
            ValueError: If response structure is invalid
        """
        if not isinstance(response_data, dict):
            raise ValueError("Response is not a dictionary")
        
        if 'hourly' not in response_data:
            raise ValueError("Missing 'hourly' data in response")
        
        hourly = response_data['hourly']
        if not isinstance(hourly, dict):
            raise ValueError("'hourly' is not a dictionary")
        
        # Check required fields
        for field in self.required_fields['hourly']:
            if field not in hourly:
                raise ValueError(f"Missing required hourly field: {field}")
            
            array = hourly[field]
            if not isinstance(array, list) or len(array) == 0:
                raise ValueError(f"Invalid or empty array for field: {field}")
    
    def parse_hourly_records(
        self,
        raw_response: RawWeatherResponse
    ) -> List[CanonicalWeatherRecord]:
        """
        Parse hourly forecast records from raw Open-Meteo response.
        
        Args:
            raw_response: Raw API response
        
        Returns:
            List of CanonicalWeatherRecord objects, one per hour
        
        Raises:
            ValueError: If response structure is invalid
        """
        response_data = raw_response.response_data
        
        # Validate structure
        self._validate_response_structure(response_data)
        
        # Parse location
        location, returned_location = self._parse_location(raw_response)
        
        # Create metadata
        # generationtime_ms is Open-Meteo API processing duration (milliseconds),
        # not NWP model-run time or forecast initialization time.
        model_info_value = response_data.get('generationtime_ms')
        if model_info_value is not None:
            model_info_value = str(model_info_value)
        
        metadata = WeatherMetadata(
            source=raw_response.source,
            model_info=model_info_value,
            requested_location=raw_response.requested_location,
            returned_location=returned_location
        )
        
        # Parse hourly records
        hourly = response_data['hourly']
        times = hourly.get('time', [])
        
        records = []
        
        for hour_index, time_str in enumerate(times):
            try:
                # Parse forecast valid time
                forecast_valid_at = self._parse_timestamp(time_str)
                
                # Parse weather data
                weather_data = self._parse_weather_data(response_data, hour_index)
                
                # Create canonical record
                record = CanonicalWeatherRecord(
                    location=location,
                    forecast_valid_at=forecast_valid_at,
                    retrieved_at=raw_response.retrieved_at,
                    weather=weather_data,
                    metadata=metadata
                )
                
                records.append(record)
                
            except Exception as e:
                # Skip invalid hour but continue with others
                print(f"Error parsing hour {hour_index}: {e}")
                continue
        
        return records
    
    def check_mvp_completeness(self, record: CanonicalWeatherRecord) -> bool:
        """
        Check if a record has all MVP fields.
        
        Args:
            record: Canonical weather record
        
        Returns:
            True if all MVP fields are present
        """
        mvp_fields = [
            record.weather.temperature,
            record.weather.relative_humidity,
            record.weather.wind_speed,
            record.weather.shortwave_radiation
        ]
        
        return all(field is not None for field in mvp_fields)
