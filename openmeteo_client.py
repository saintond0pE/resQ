"""
Open-Meteo API client for weather data ingestion.
"""
import asyncio
import time
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List
import httpx
from config import settings
from models import WeatherSource, RequestedLocation, RawWeatherResponse


class OpenMeteoClient:
    """Client for Open-Meteo Forecast API."""
    
    def __init__(self):
        self.base_url = settings.OPEN_METEO_BASE_URL
        self.timeout = settings.OPEN_METEO_TIMEOUT_SECONDS
        self.max_retries = settings.OPEN_METEO_MAX_RETRIES
        self.retry_delay = settings.OPEN_METEO_RETRY_DELAY_SECONDS
    
    def _build_request_params(
        self,
        latitude: float,
        longitude: float,
        forecast_hours: int = 120
    ) -> Dict[str, Any]:
        """
        Build request parameters for Open-Meteo API.
        
        Args:
            latitude: Latitude in WGS84
            longitude: Longitude in WGS84
            forecast_hours: Number of forecast hours to request (default: 120 = 5 days)
        
        Returns:
            Dictionary of request parameters
        """
        return {
            "latitude": latitude,
            "longitude": longitude,
            "current": [
                "temperature_2m",
                "relative_humidity_2m",
                "wind_speed_10m",
                "wind_direction_10m",
                "wind_gusts_10m"
            ],
            "hourly": [
                "temperature_2m",
                "relative_humidity_2m",
                "dew_point_2m",
                "wind_speed_10m",
                "wind_direction_10m",
                "wind_gusts_10m",
                "direct_radiation",
                "diffuse_radiation",
                "shortwave_radiation",
                "pressure_msl",
                "cloud_cover",
                "precipitation"
            ],
            "daily": [
                "temperature_2m_max",
                "temperature_2m_min"
            ],
            "wind_speed_unit": "ms",  # Explicitly request m/s
            "timezone": "UTC",
            "forecast_days": min(7, (forecast_hours + 23) // 24)  # Max 7 days
        }
    
    async def _make_request(
        self,
        params: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Make HTTP request to Open-Meteo API with retry logic.
        
        Args:
            params: Request parameters
        
        Returns:
            JSON response data
        
        Raises:
            httpx.HTTPError: If request fails after retries
            ValueError: If response is invalid
        """
        last_error = None
        
        for attempt in range(self.max_retries):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.get(self.base_url, params=params)
                    response.raise_for_status()
                    
                    data = response.json()
                    
                    # Basic validation
                    if not data or not isinstance(data, dict):
                        raise ValueError("Empty or invalid response")
                    
                    return data
                    
            except httpx.HTTPStatusError as e:
                last_error = e
                if e.response.status_code >= 500 and attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay * (attempt + 1))
                    continue
                raise
            except httpx.TimeoutException as e:
                last_error = e
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay * (attempt + 1))
                    continue
                raise
            except httpx.RequestError as e:
                last_error = e
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(self.retry_delay * (attempt + 1))
                    continue
                raise
            except Exception as e:
                last_error = e
                raise
        
        raise last_error or Exception("Max retries exceeded")
    
    async def fetch_weather(
        self,
        latitude: float,
        longitude: float,
        forecast_hours: int = 120
    ) -> RawWeatherResponse:
        """
        Fetch weather data from Open-Meteo API.
        
        Args:
            latitude: Latitude in WGS84
            longitude: Longitude in WGS84
            forecast_hours: Number of forecast hours to request
        
        Returns:
            RawWeatherResponse containing the API response
        
        Raises:
            ValueError: If coordinates are invalid
            httpx.HTTPError: If API request fails
        """
        # Validate coordinates
        if not -90 <= latitude <= 90:
            raise ValueError(f"Invalid latitude: {latitude}. Must be between -90 and 90")
        if not -180 <= longitude <= 180:
            raise ValueError(f"Invalid longitude: {longitude}. Must be between -180 and 180")
        
        # Build request parameters
        params = self._build_request_params(latitude, longitude, forecast_hours)
        
        # Make request with timing
        start_time = time.time()
        retrieved_at = datetime.now(timezone.utc)
        
        try:
            response_data = await self._make_request(params)
            response_time_ms = (time.time() - start_time) * 1000
        except Exception as e:
            response_time_ms = (time.time() - start_time) * 1000
            raise
        
        # Create raw response object
        raw_response = RawWeatherResponse(
            source=WeatherSource.OPEN_METEO,
            requested_location=RequestedLocation(latitude=latitude, longitude=longitude),
            response_data=response_data,
            retrieved_at=retrieved_at,
            response_time_ms=response_time_ms
        )
        
        return raw_response
    
    async def fetch_weather_batch(
        self,
        locations: List[tuple[float, float]],
        forecast_hours: int = 120
    ) -> List[RawWeatherResponse]:
        """
        Fetch weather data for multiple locations.
        
        Args:
            locations: List of (latitude, longitude) tuples
            forecast_hours: Number of forecast hours to request for each location
        
        Returns:
            List of RawWeatherResponse objects
        
        Note:
            This method processes requests sequentially to respect rate limits.
            For large batches, implement rate limiting and parallel processing.
        """
        results = []
        
        for latitude, longitude in locations:
            try:
                response = await self.fetch_weather(latitude, longitude, forecast_hours)
                results.append(response)
            except Exception as e:
                # Log error but continue with other locations
                print(f"Failed to fetch weather for ({latitude}, {longitude}): {e}")
                continue
            
            # Small delay between requests to respect rate limits
            await asyncio.sleep(0.1)
        
        return results
