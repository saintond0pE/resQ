"""
Database layer for resQ Heatwave Early Warning System.
"""
from datetime import datetime
from typing import Optional
from sqlalchemy import create_engine, Column, String, Float, DateTime, Integer, Text, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from contextlib import contextmanager
from config import settings

Base = declarative_base()


class WeatherRecordDB(Base):
    """Database model for canonical weather records."""
    __tablename__ = "weather_records"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    
    # Location
    latitude = Column(Float, nullable=False, index=True)
    longitude = Column(Float, nullable=False, index=True)
    source_location_id = Column(String(100), nullable=True)
    
    # Time
    forecast_valid_at = Column(DateTime, nullable=False, index=True)
    retrieved_at = Column(DateTime, nullable=False, index=True)
    
    # Weather Data
    temperature = Column(Float, nullable=True)
    relative_humidity = Column(Float, nullable=True)
    wind_speed = Column(Float, nullable=True)
    shortwave_radiation = Column(Float, nullable=True)
    dew_point = Column(Float, nullable=True)
    wind_direction = Column(Float, nullable=True)
    wind_gust = Column(Float, nullable=True)
    direct_radiation = Column(Float, nullable=True)
    diffuse_radiation = Column(Float, nullable=True)
    pressure = Column(Float, nullable=True)
    cloud_cover = Column(Float, nullable=True)
    precipitation = Column(Float, nullable=True)
    daily_max_temperature = Column(Float, nullable=True)
    daily_min_temperature = Column(Float, nullable=True)
    
    # Metadata
    source = Column(String(50), nullable=False, index=True)
    model_info = Column(String(200), nullable=True)
    requested_latitude = Column(Float, nullable=False)
    requested_longitude = Column(Float, nullable=False)
    returned_latitude = Column(Float, nullable=False)
    returned_longitude = Column(Float, nullable=False)
    
    # Raw response (optional, for debugging)
    raw_response = Column(JSON, nullable=True)
    
    # Validation status
    validation_status = Column(String(20), nullable=False, default="valid", index=True)
    validation_errors = Column(Text, nullable=True)
    data_type = Column(String(20), nullable=False, default="forecast", index=True)
    
    # Spatial association
    district_id = Column(String(50), nullable=True, index=True)
    district_name = Column(String(100), nullable=True)
    state_id = Column(String(50), nullable=True, index=True)
    state_name = Column(String(100), nullable=True)
    spatial_association_status = Column(String(50), nullable=True, default="unassigned", index=True)
    spatial_association_detail = Column(Text, nullable=True)

    # Thermal stress calculations
    heat_index = Column(Float, nullable=True)
    heat_index_status = Column(String(50), nullable=True)
    wbgt = Column(Float, nullable=True)
    wbgt_status = Column(String(50), nullable=True)
    utci = Column(Float, nullable=True)
    utci_status = Column(String(50), nullable=True)
    mrt = Column(Float, nullable=True)
    mrt_status = Column(String(50), nullable=True)
    thermal_classification = Column(String(50), nullable=True, index=True)
    thermal_provenance = Column(JSON, nullable=True)
    thermal_metadata = Column(JSON, nullable=True)

    # Human Heat-Risk calculations
    risk_score = Column(Float, nullable=True, index=True)
    risk_class = Column(String(50), nullable=True, index=True)
    priority_level = Column(String(50), nullable=True, index=True)
    hazard_score = Column(Float, nullable=True)
    exposure_score = Column(Float, nullable=True)
    vulnerability_score = Column(Float, nullable=True)
    persistence_multiplier = Column(Float, nullable=True)
    risk_drivers = Column(JSON, nullable=True)
    risk_breakdown = Column(JSON, nullable=True)


class RawWeatherResponseDB(Base):
    """Database model for raw API responses."""
    __tablename__ = "raw_weather_responses"
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String(50), nullable=False, index=True)
    requested_latitude = Column(Float, nullable=False)
    requested_longitude = Column(Float, nullable=False)
    response_data = Column(JSON, nullable=False)
    retrieved_at = Column(DateTime, nullable=False, index=True)
    response_time_ms = Column(Float, nullable=True)


# Database engine and session
engine = create_engine(
    settings.DATABASE_URL,
    echo=settings.DEBUG,
    connect_args={"check_same_thread": False} if "sqlite" in settings.DATABASE_URL else {}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def init_db():
    """Initialize database tables and perform column auto-migrations."""
    Base.metadata.create_all(bind=engine)
    
    # Auto-migrate columns if SQLite table already existed from earlier units
    if "sqlite" in settings.DATABASE_URL:
        with engine.connect() as conn:
            result = conn.exec_driver_sql("PRAGMA table_info(weather_records)")
            existing_cols = {row[1] for row in result.fetchall()}
            
            new_columns = {
                "heat_index": "FLOAT",
                "heat_index_status": "VARCHAR(50)",
                "wbgt": "FLOAT",
                "wbgt_status": "VARCHAR(50)",
                "utci": "FLOAT",
                "utci_status": "VARCHAR(50)",
                "mrt": "FLOAT",
                "mrt_status": "VARCHAR(50)",
                "thermal_classification": "VARCHAR(50)",
                "thermal_provenance": "JSON",
                "thermal_metadata": "JSON",
                "risk_score": "FLOAT",
                "risk_class": "VARCHAR(50)",
                "priority_level": "VARCHAR(50)",
                "hazard_score": "FLOAT",
                "exposure_score": "FLOAT",
                "vulnerability_score": "FLOAT",
                "persistence_multiplier": "FLOAT",
                "risk_drivers": "JSON",
                "risk_breakdown": "JSON"
            }
            
            for col_name, col_type in new_columns.items():
                if col_name not in existing_cols:
                    conn.exec_driver_sql(f"ALTER TABLE weather_records ADD COLUMN {col_name} {col_type}")
            conn.commit()


@contextmanager
def get_db_session() -> Session:
    """Context manager for database sessions."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_duplicate_exists(
    latitude: float,
    longitude: float,
    forecast_valid_at: datetime,
    source: str,
    session: Session
) -> bool:
    """
    Check if a duplicate weather record already exists.
    
    Args:
        latitude: Location latitude
        longitude: Location longitude
        forecast_valid_at: Forecast valid time
        source: Data source
        session: Database session
    
    Returns:
        True if duplicate exists, False otherwise
    """
    existing = session.query(WeatherRecordDB).filter(
        WeatherRecordDB.latitude == latitude,
        WeatherRecordDB.longitude == longitude,
        WeatherRecordDB.forecast_valid_at == forecast_valid_at,
        WeatherRecordDB.source == source
    ).first()
    
    return existing is not None


def save_weather_record(record: dict, session: Session, skip_duplicates: bool = True) -> int:
    """
    Save a canonical weather record to the database.
    
    Args:
        record: Weather record dictionary
        session: Database session
        skip_duplicates: If True, skip saving if duplicate exists
    
    Returns:
        Database record ID, or None if skipped due to duplicate
    """
    # Check for duplicate if enabled
    if skip_duplicates:
        latitude = record['location']['latitude']
        longitude = record['location']['longitude']
        forecast_valid_at = record['forecast_valid_at']
        source = record['metadata']['source']
        
        if check_duplicate_exists(latitude, longitude, forecast_valid_at, source, session):
            return None
    
    db_record = WeatherRecordDB(
        latitude=record['location']['latitude'],
        longitude=record['location']['longitude'],
        source_location_id=record['location'].get('source_location_id'),
        forecast_valid_at=record['forecast_valid_at'],
        retrieved_at=record['retrieved_at'],
        temperature=record['weather'].get('temperature'),
        relative_humidity=record['weather'].get('relative_humidity'),
        wind_speed=record['weather'].get('wind_speed'),
        shortwave_radiation=record['weather'].get('shortwave_radiation'),
        dew_point=record['weather'].get('dew_point'),
        wind_direction=record['weather'].get('wind_direction'),
        wind_gust=record['weather'].get('wind_gust'),
        direct_radiation=record['weather'].get('direct_radiation'),
        diffuse_radiation=record['weather'].get('diffuse_radiation'),
        pressure=record['weather'].get('pressure'),
        cloud_cover=record['weather'].get('cloud_cover'),
        precipitation=record['weather'].get('precipitation'),
        daily_max_temperature=record['weather'].get('daily_max_temperature'),
        daily_min_temperature=record['weather'].get('daily_min_temperature'),
        source=record['metadata']['source'],
        model_info=record['metadata'].get('model_info'),
        requested_latitude=record['metadata']['requested_location']['latitude'],
        requested_longitude=record['metadata']['requested_location']['longitude'],
        returned_latitude=record['metadata']['returned_location']['latitude'],
        returned_longitude=record['metadata']['returned_location']['longitude'],
        raw_response=record.get('raw_response'),
        validation_status=record.get('validation_status', 'valid'),
        validation_errors=record.get('validation_errors'),
        data_type=record.get('data_type', 'forecast'),
        district_id=record.get('district_id'),
        district_name=record.get('district_name'),
        state_id=record.get('state_id'),
        state_name=record.get('state_name'),
        spatial_association_status=record.get('spatial_association_status', 'unassigned'),
        spatial_association_detail=record.get('spatial_association_detail'),
        heat_index=record.get('heat_index'),
        heat_index_status=record.get('heat_index_status'),
        wbgt=record.get('wbgt'),
        wbgt_status=record.get('wbgt_status'),
        utci=record.get('utci'),
        utci_status=record.get('utci_status'),
        mrt=record.get('mrt'),
        mrt_status=record.get('mrt_status'),
        thermal_classification=record.get('thermal_classification'),
        thermal_provenance=record.get('thermal_provenance'),
        thermal_metadata=record.get('thermal_metadata'),
        risk_score=record.get('risk_score'),
        risk_class=record.get('risk_class'),
        priority_level=record.get('priority_level'),
        hazard_score=record.get('hazard_score'),
        exposure_score=record.get('exposure_score'),
        vulnerability_score=record.get('vulnerability_score'),
        persistence_multiplier=record.get('persistence_multiplier'),
        risk_drivers=record.get('risk_drivers'),
        risk_breakdown=record.get('risk_breakdown')
    )
    session.add(db_record)
    session.flush()
    return db_record.id


def save_raw_response(raw_response: dict, session: Session) -> int:
    """Save a raw API response to the database."""
    db_raw = RawWeatherResponseDB(
        source=raw_response['source'],
        requested_latitude=raw_response['requested_location']['latitude'],
        requested_longitude=raw_response['requested_location']['longitude'],
        response_data=raw_response['response_data'],
        retrieved_at=raw_response['retrieved_at'],
        response_time_ms=raw_response.get('response_time_ms')
    )
    session.add(db_raw)
    session.flush()
    return db_raw.id
