"""
Weather data ingestion pipeline.
"""
from datetime import datetime, timezone
from typing import List, Optional
from openmeteo_client import OpenMeteoClient
from weather_parser import WeatherParser
from database import init_db, get_db_session, save_weather_record, save_raw_response
from models import RawWeatherResponse, CanonicalWeatherRecord
from validation import WeatherValidator, ValidationStatus, classify_data_type, DataType
from spatial import get_spatial_registry, initialize_test_registry, initialize_production_registry, SpatialAssociationStatus
from thermal import ThermalStressEngine
from risk import HumanRiskEngine


class WeatherIngestionPipeline:
    """Pipeline for ingesting weather data from Open-Meteo."""
    
    def __init__(
        self,
        enable_spatial: bool = False,
        use_production_boundaries: bool = False,
        enable_thermal: bool = False,
        enable_risk: bool = False
    ):
        self.client = OpenMeteoClient()
        self.parser = WeatherParser()
        self.validator = WeatherValidator()
        self.enable_spatial = enable_spatial
        self.use_production_boundaries = use_production_boundaries
        self.enable_thermal = enable_thermal
        self.enable_risk = enable_risk
        self._db_initialized = False
        self._spatial_initialized = False
    
    def _ensure_db_initialized(self):
        """Initialize database if not already done."""
        if not self._db_initialized:
            init_db()
            self._db_initialized = True
    
    def _ensure_spatial_initialized(self):
        """Initialize spatial registry if enabled and not already done."""
        if self.enable_spatial and not self._spatial_initialized:
            if self.use_production_boundaries:
                initialize_production_registry()
            else:
                initialize_test_registry()
            self._spatial_initialized = True
    
    async def ingest_location(
        self,
        latitude: float,
        longitude: float,
        forecast_hours: int = 120,
        save_raw: bool = True
    ) -> tuple[List[CanonicalWeatherRecord], Optional[RawWeatherResponse]]:
        """
        Ingest weather data for a single location.
        
        Args:
            latitude: Latitude in WGS84
            longitude: Longitude in WGS84
            forecast_hours: Number of forecast hours to request
            save_raw: Whether to save raw response to database
        
        Returns:
            Tuple of (list of canonical records, raw response)
        
        Raises:
            Exception: If ingestion fails
        """
        # Ensure database is initialized
        self._ensure_db_initialized()
        
        # Fetch raw data from API
        raw_response = await self.client.fetch_weather(latitude, longitude, forecast_hours)
        
        # Save raw response if requested
        if save_raw:
            with get_db_session() as session:
                save_raw_response(raw_response.dict(), session)
        
        # Parse canonical records
        canonical_records = self.parser.parse_hourly_records(raw_response)
        
        # Validate and classify records
        validated_records = []
        for record in canonical_records:
            # Validate the record
            validation_status = self.validator.validate_record(record)
            
            # Classify as current or forecast
            data_type = classify_data_type(record)
            
            # Perform spatial association if enabled
            spatial_info = {}
            if self.enable_spatial:
                self._ensure_spatial_initialized()
                registry = get_spatial_registry()
                
                # Use returned (model) coordinates for spatial association
                # as these represent the actual weather data location
                model_lat = record.metadata.returned_location.latitude
                model_lon = record.metadata.returned_location.longitude
                
                spatial_assoc = registry.find_district_for_point(model_lat, model_lon)
                
                spatial_info = {
                    'district_id': spatial_assoc.district_id,
                    'district_name': spatial_assoc.district_name,
                    'state_id': spatial_assoc.state_id,
                    'state_name': spatial_assoc.state_name,
                    'spatial_association_status': spatial_assoc.status.value,
                    'spatial_association_detail': spatial_assoc.status_detail
                }
            
            # Prepare record dict with validation and spatial info
            record_dict = record.dict()
            record_dict['validation_status'] = validation_status.value
            record_dict['validation_errors'] = '; '.join(self.validator.get_errors()) if self.validator.get_errors() else None
            record_dict['data_type'] = data_type.value
            record_dict['raw_response'] = raw_response.response_data if save_raw else None
            record_dict.update(spatial_info)
            
            # Perform thermal stress calculation if enabled or needed for risk
            thermal_rec = None
            if self.enable_thermal or self.enable_risk:
                thermal_rec = ThermalStressEngine.calculate_from_weather_dict(record_dict)
                if self.enable_thermal:
                    record_dict.update({
                        'heat_index': thermal_rec.heat_index.value if thermal_rec.heat_index else None,
                        'heat_index_status': thermal_rec.heat_index.status.value if thermal_rec.heat_index else None,
                        'wbgt': thermal_rec.wbgt.value if thermal_rec.wbgt else None,
                        'wbgt_status': thermal_rec.wbgt.status.value if thermal_rec.wbgt else None,
                        'utci': thermal_rec.utci.value if thermal_rec.utci else None,
                        'utci_status': thermal_rec.utci.status.value if thermal_rec.utci else None,
                        'mrt': thermal_rec.mrt.value if thermal_rec.mrt else None,
                        'mrt_status': thermal_rec.mrt.status.value if thermal_rec.mrt else None,
                        'thermal_classification': thermal_rec.overall_classification.value,
                        'thermal_provenance': {k: v.value for k, v in thermal_rec.input_provenance.items()},
                        'thermal_metadata': thermal_rec.calculation_metadata
                    })
            
            # Perform human heat-risk calculation if enabled
            if self.enable_risk and thermal_rec is not None:
                nighttime_tmin = record.weather.daily_min_temperature
                daily_tmax = record.weather.daily_max_temperature
                risk_rec = HumanRiskEngine.evaluate_record(
                    thermal_record=thermal_rec,
                    nighttime_tmin_c=nighttime_tmin,
                    daily_tmax_c=daily_tmax
                )
                record_dict.update({
                    'risk_score': risk_rec.risk_score,
                    'risk_class': risk_rec.risk_class.value,
                    'priority_level': risk_rec.priority_level.value,
                    'hazard_score': risk_rec.hazard.score,
                    'exposure_score': risk_rec.exposure.score,
                    'vulnerability_score': risk_rec.vulnerability.score,
                    'persistence_multiplier': risk_rec.persistence.multiplier,
                    'risk_drivers': risk_rec.primary_risk_drivers,
                    'risk_breakdown': {
                        'hazard': risk_rec.hazard.__dict__,
                        'exposure': risk_rec.exposure.__dict__,
                        'vulnerability': risk_rec.vulnerability.__dict__,
                        'persistence': risk_rec.persistence.__dict__
                    }
                })
            
            validated_records.append(record_dict)
        
        # Save canonical records to database
        with get_db_session() as session:
            for record_dict in validated_records:
                save_weather_record(record_dict, session)
        
        return canonical_records, raw_response
    
    async def ingest_location_batch(
        self,
        locations: List[tuple[float, float]],
        forecast_hours: int = 120,
        save_raw: bool = True
    ) -> dict[tuple[float, float], tuple[List[CanonicalWeatherRecord], Optional[RawWeatherResponse]]]:
        """
        Ingest weather data for multiple locations.
        
        Args:
            locations: List of (latitude, longitude) tuples
            forecast_hours: Number of forecast hours to request
            save_raw: Whether to save raw responses to database
        
        Returns:
            Dictionary mapping location to (records, raw_response)
        """
        results = {}
        
        for latitude, longitude in locations:
            try:
                records, raw = await self.ingest_location(
                    latitude, longitude, forecast_hours, save_raw
                )
                results[(latitude, longitude)] = (records, raw)
            except Exception as e:
                print(f"Failed to ingest location ({latitude}, {longitude}): {e}")
                results[(latitude, longitude)] = ([], None)
        
        return results
    
    def get_ingestion_stats(self, records: List[CanonicalWeatherRecord]) -> dict:
        """
        Get statistics about ingested records.
        
        Args:
            records: List of canonical weather records
        
        Returns:
            Dictionary with ingestion statistics
        """
        if not records:
            return {
                'total_records': 0,
                'mvp_complete': 0,
                'mvp_incomplete': 0,
                'forecast_hours': 0,
                'time_range': None
            }
        
        mvp_complete = sum(
            1 for record in records 
            if self.parser.check_mvp_completeness(record)
        )
        
        time_range = {
            'start': min(r.forecast_valid_at for r in records),
            'end': max(r.forecast_valid_at for r in records)
        }
        
        return {
            'total_records': len(records),
            'mvp_complete': mvp_complete,
            'mvp_incomplete': len(records) - mvp_complete,
            'forecast_hours': len(records),
            'time_range': time_range
        }
