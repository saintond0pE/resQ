"""
Database layer for resQ Heatwave Early Warning System.
"""
from datetime import datetime
from typing import Optional
from sqlalchemy import create_engine, Column, String, Float, DateTime, Integer, Text, JSON, inspect, text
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

    # Forecast intelligence (Chapter 2 Unit 1) — retrieval lineage, not model-run identity
    forecast_snapshot_id = Column(String(200), nullable=True, index=True)
    forecast_horizon_hours = Column(Float, nullable=True)
    forecast_lineage_type = Column(String(50), nullable=True, default="RETRIEVAL")
    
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

    # Chapter 1 analytical outputs
    thermal_result = Column(JSON, nullable=True)
    thermal_hazard_score = Column(Float, nullable=True)
    thermal_classification = Column(String(50), nullable=True, index=True)
    risk_result = Column(JSON, nullable=True)
    human_heat_risk_score = Column(Float, nullable=True)
    human_heat_risk_category = Column(String(50), nullable=True, index=True)
    priority_level = Column(String(50), nullable=True, index=True)
    
    # Decision support outputs
    decision_support_summary = Column(JSON, nullable=True)
    alert_level = Column(String(50), nullable=True, index=True)
    primary_drivers = Column(JSON, nullable=True)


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


def _ensure_column(table_name: str, column_name: str, ddl: str) -> None:
    """Add a column if it does not already exist (SQLite-safe)."""
    inspector = inspect(engine)
    if table_name not in inspector.get_table_names():
        return
    existing = {column["name"] for column in inspector.get_columns(table_name)}
    if column_name in existing:
        return
    with engine.begin() as connection:
        connection.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {ddl}"))


def migrate_schema():
    """Apply additive schema changes without deleting existing records."""
    _ensure_column("weather_records", "forecast_snapshot_id", "VARCHAR(200)")
    _ensure_column("weather_records", "forecast_horizon_hours", "FLOAT")
    _ensure_column("weather_records", "forecast_lineage_type", "VARCHAR(50)")


def init_db():
    """Initialize database tables and apply additive migrations."""
    Base.metadata.create_all(bind=engine)
    migrate_schema()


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
    session: Session,
    retrieved_at: Optional[datetime] = None,
    forecast_snapshot_id: Optional[str] = None,
) -> bool:
    """
    Check if a duplicate weather record already exists.

    Duplicate identity is retrieval lineage:
    location + forecast_valid_at + source + (snapshot_id or retrieved_at)

    The same valid time from a later retrieval is NOT a duplicate.
    """
    query = session.query(WeatherRecordDB).filter(
        WeatherRecordDB.latitude == latitude,
        WeatherRecordDB.longitude == longitude,
        WeatherRecordDB.forecast_valid_at == forecast_valid_at,
        WeatherRecordDB.source == source
    )
    if forecast_snapshot_id:
        query = query.filter(WeatherRecordDB.forecast_snapshot_id == forecast_snapshot_id)
    elif retrieved_at is not None:
        query = query.filter(WeatherRecordDB.retrieved_at == retrieved_at)
    existing = query.first()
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
        
        if check_duplicate_exists(
            latitude,
            longitude,
            forecast_valid_at,
            source,
            session,
            retrieved_at=record.get("retrieved_at"),
            forecast_snapshot_id=record.get("forecast_snapshot_id"),
        ):
            return None
    
    db_record = WeatherRecordDB(
        latitude=record['location']['latitude'],
        longitude=record['location']['longitude'],
        source_location_id=record['location'].get('source_location_id'),
        forecast_valid_at=record['forecast_valid_at'],
        retrieved_at=record['retrieved_at'],
        forecast_snapshot_id=record.get('forecast_snapshot_id'),
        forecast_horizon_hours=record.get('forecast_horizon_hours'),
        forecast_lineage_type=record.get('forecast_lineage_type', 'RETRIEVAL'),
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
        thermal_result=record.get('thermal_result'),
        thermal_hazard_score=record.get('thermal_hazard_score'),
        thermal_classification=record.get('thermal_classification'),
        risk_result=record.get('risk_result'),
        human_heat_risk_score=record.get('human_heat_risk_score'),
        human_heat_risk_category=record.get('human_heat_risk_category'),
        priority_level=record.get('priority_level'),
        decision_support_summary=record.get('decision_support_summary'),
        alert_level=record.get('alert_level'),
        primary_drivers=record.get('primary_drivers')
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
