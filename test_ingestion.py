"""
Test script for weather data ingestion pipeline.
"""
import asyncio
from ingestion import WeatherIngestionPipeline


async def test_single_location():
    """Test ingestion for a single Indian location."""
    pipeline = WeatherIngestionPipeline()
    
    # Test with Delhi coordinates
    latitude = 28.6139
    longitude = 77.2090
    
    print(f"Testing ingestion for Delhi ({latitude}, {longitude})...")
    
    try:
        records, raw_response = await pipeline.ingest_location(
            latitude=latitude,
            longitude=longitude,
            forecast_hours=120,  # 5 days
            save_raw=True
        )
        
        # Get statistics
        stats = pipeline.get_ingestion_stats(records)
        
        print(f"\n✓ Ingestion successful!")
        print(f"  Total records: {stats['total_records']}")
        print(f"  MVP complete: {stats['mvp_complete']}")
        print(f"  MVP incomplete: {stats['mvp_incomplete']}")
        print(f"  Forecast hours: {stats['forecast_hours']}")
        
        if stats['time_range']:
            print(f"  Time range: {stats['time_range']['start']} to {stats['time_range']['end']}")
        
        # Show first record as example
        if records:
            first_record = records[0]
            print(f"\nFirst record example:")
            print(f"  Location: ({first_record.location.latitude}, {first_record.location.longitude})")
            print(f"  Forecast valid at: {first_record.forecast_valid_at}")
            print(f"  Retrieved at: {first_record.retrieved_at}")
            print(f"  Temperature: {first_record.weather.temperature}°C")
            print(f"  Humidity: {first_record.weather.relative_humidity}%")
            print(f"  Wind speed: {first_record.weather.wind_speed} m/s")
            print(f"  Radiation: {first_record.weather.shortwave_radiation} W/m²")
            print(f"  Source: {first_record.metadata.source}")
            print(f"  Requested: ({first_record.metadata.requested_location.latitude}, {first_record.metadata.requested_location.longitude})")
            print(f"  Returned: ({first_record.metadata.returned_location.latitude}, {first_record.metadata.returned_location.longitude})")
        
        return records, raw_response
        
    except Exception as e:
        print(f"\n✗ Ingestion failed: {e}")
        import traceback
        traceback.print_exc()
        return None, None


async def test_parser_validation():
    """Test parser validation with sample data."""
    from weather_parser import WeatherParser
    from models import RawWeatherResponse, WeatherSource, RequestedLocation
    from datetime import datetime, timezone
    
    parser = WeatherParser()
    
    # Create a minimal valid response
    sample_response = RawWeatherResponse(
        source=WeatherSource.OPEN_METEO,
        requested_location=RequestedLocation(latitude=28.6139, longitude=77.2090),
        response_data={
            "latitude": 28.6139,
            "longitude": 77.2090,
            "generationtime_ms": "0.5",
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
    
    print("Testing parser validation...")
    
    try:
        records = parser.parse_hourly_records(sample_response)
        print(f"✓ Parser validation successful!")
        print(f"  Parsed {len(records)} records")
        
        # Check MVP completeness
        for i, record in enumerate(records):
            is_complete = parser.check_mvp_completeness(record)
            print(f"  Record {i}: MVP complete = {is_complete}")
        
        return records
        
    except Exception as e:
        print(f"✗ Parser validation failed: {e}")
        import traceback
        traceback.print_exc()
        return None


async def main():
    """Run all tests."""
    print("=" * 60)
    print("Weather Ingestion Pipeline Tests")
    print("=" * 60)
    
    # Test parser validation first (no API call)
    print("\n1. Parser Validation Test")
    print("-" * 60)
    await test_parser_validation()
    
    # Test single location ingestion (requires API call)
    print("\n2. Single Location Ingestion Test")
    print("-" * 60)
    await test_single_location()
    
    print("\n" + "=" * 60)
    print("Tests completed")
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
