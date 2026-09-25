"""
Database layer for resQ Heatwave Early Warning System.
"""
from datetime import datetime
from typing import Optional, Any
from sqlalchemy import create_engine, Column, String, Float, DateTime, Integer, Text, JSON, inspect, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from contextlib import contextmanager
from config import settings
Base = declarative_base()
from models_user import UserProfileDB  # noqa: F401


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


class PipelineRunDB(Base):
    """Database model for pipeline run metadata and diagnostics."""
    __tablename__ = "pipeline_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(100), nullable=False, unique=True, index=True)
    started_at = Column(DateTime, nullable=False, index=True)
    completed_at = Column(DateTime, nullable=True)
    status = Column(String(50), nullable=False, index=True)
    source = Column(String(50), nullable=False, default="open-meteo")
    points_requested = Column(Integer, default=0)
    points_processed = Column(Integer, default=0)
    points_failed = Column(Integer, default=0)
    districts_processed = Column(Integer, default=0)
    alerts_generated = Column(Integer, default=0)
    warnings = Column(JSON, nullable=True)
    errors = Column(JSON, nullable=True)
    duration_seconds = Column(Float, default=0.0)
    data_timestamp = Column(DateTime, nullable=True)
    forecast_valid_range = Column(JSON, nullable=True)
    freshness = Column(String(50), nullable=True)
    source_health = Column(JSON, nullable=True)


class LatestStateDB(Base):
    """Database model for storing precomputed latest state for fast read serving."""
    __tablename__ = "latest_state"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(100), nullable=False, unique=True, index=True)
    updated_at = Column(DateTime, nullable=False, index=True)
    run_id = Column(String(100), nullable=False)
    data = Column(JSON, nullable=False)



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
    # Analytical output columns added for Chapter 1 and risk modules
    _ensure_column("weather_records", "thermal_result", "JSON")
    _ensure_column("weather_records", "thermal_hazard_score", "FLOAT")
    _ensure_column("weather_records", "thermal_classification", "VARCHAR(50)")
    _ensure_column("weather_records", "risk_result", "JSON")
    _ensure_column("weather_records", "human_heat_risk_score", "FLOAT")
    _ensure_column("weather_records", "human_heat_risk_category", "VARCHAR(50)")
    _ensure_column("weather_records", "priority_level", "VARCHAR(50)")
    _ensure_column("weather_records", "decision_support_summary", "JSON")
    _ensure_column("weather_records", "alert_level", "VARCHAR(50)")
    _ensure_column("weather_records", "primary_drivers", "JSON")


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


def _make_json_safe(data: Any) -> Any:
    """Ensure data is serializable as pure JSON primitives."""
    if data is None:
        return None
    import json
    return json.loads(json.dumps(data, default=str))


def save_pipeline_run(run_result: dict, session: Session) -> int:
    """Save or update a pipeline run record."""
    run_id = run_result['run_id']
    existing = session.query(PipelineRunDB).filter(PipelineRunDB.run_id == run_id).first()
    
    started_at = run_result['started_at']
    if isinstance(started_at, str):
        started_at = datetime.fromisoformat(started_at)
        
    completed_at = run_result.get('completed_at')
    if isinstance(completed_at, str):
        completed_at = datetime.fromisoformat(completed_at)
        
    data_ts = run_result.get('data_timestamp')
    if isinstance(data_ts, str):
        data_ts = datetime.fromisoformat(data_ts)

    status_str = run_result['status'].value if hasattr(run_result['status'], 'value') else str(run_result['status'])
    freshness_str = run_result.get('freshness').value if hasattr(run_result.get('freshness'), 'value') else (str(run_result.get('freshness')) if run_result.get('freshness') else None)

    if existing:
        existing.completed_at = completed_at
        existing.status = status_str
        existing.points_requested = run_result.get('points_requested', 0)
        existing.points_processed = run_result.get('points_processed', 0)
        existing.points_failed = run_result.get('points_failed', 0)
        existing.districts_processed = run_result.get('districts_processed', 0)
        existing.alerts_generated = run_result.get('alerts_generated', 0)
        existing.warnings = _make_json_safe(run_result.get('warnings', []))
        existing.errors = _make_json_safe(run_result.get('errors', []))
        existing.duration_seconds = run_result.get('duration_seconds', 0.0)
        existing.data_timestamp = data_ts
        existing.forecast_valid_range = _make_json_safe(run_result.get('forecast_valid_range'))
        existing.freshness = freshness_str
        existing.source_health = _make_json_safe(run_result.get('source_health'))
        session.flush()
        return existing.id
    else:
        db_run = PipelineRunDB(
            run_id=run_id,
            started_at=started_at,
            completed_at=completed_at,
            status=status_str,
            source=run_result.get('source', 'open-meteo'),
            points_requested=run_result.get('points_requested', 0),
            points_processed=run_result.get('points_processed', 0),
            points_failed=run_result.get('points_failed', 0),
            districts_processed=run_result.get('districts_processed', 0),
            alerts_generated=run_result.get('alerts_generated', 0),
            warnings=_make_json_safe(run_result.get('warnings', [])),
            errors=_make_json_safe(run_result.get('errors', [])),
            duration_seconds=run_result.get('duration_seconds', 0.0),
            data_timestamp=data_ts,
            forecast_valid_range=_make_json_safe(run_result.get('forecast_valid_range')),
            freshness=freshness_str,
            source_health=_make_json_safe(run_result.get('source_health'))
        )
        session.add(db_run)
        session.flush()
        return db_run.id


def get_latest_pipeline_run(session: Session) -> Optional[dict]:
    """Retrieve the most recent pipeline run record."""
    db_run = session.query(PipelineRunDB).order_by(PipelineRunDB.started_at.desc()).first()
    if not db_run:
        return None
    return {
        "run_id": db_run.run_id,
        "started_at": db_run.started_at.isoformat() if db_run.started_at else None,
        "completed_at": db_run.completed_at.isoformat() if db_run.completed_at else None,
        "status": db_run.status,
        "source": db_run.source,
        "points_requested": db_run.points_requested,
        "points_processed": db_run.points_processed,
        "points_failed": db_run.points_failed,
        "districts_processed": db_run.districts_processed,
        "alerts_generated": db_run.alerts_generated,
        "warnings": db_run.warnings or [],
        "errors": db_run.errors or [],
        "duration_seconds": db_run.duration_seconds,
        "data_timestamp": db_run.data_timestamp.isoformat() if db_run.data_timestamp else None,
        "forecast_valid_range": db_run.forecast_valid_range,
        "freshness": db_run.freshness,
        "source_health": db_run.source_health,
    }


def save_latest_precomputed_state(key: str, run_id: str, data: dict, updated_at: datetime, session: Session) -> int:
    """Save or update precomputed latest state in database."""
    safe_data = _make_json_safe(data)
    existing = session.query(LatestStateDB).filter(LatestStateDB.key == key).first()
    if existing:
        existing.run_id = run_id
        existing.data = safe_data
        existing.updated_at = updated_at
        session.flush()
        return existing.id
    else:
        db_state = LatestStateDB(
            key=key,
            run_id=run_id,
            data=safe_data,
            updated_at=updated_at
        )
        session.add(db_state)
        session.flush()
        return db_state.id


def get_latest_precomputed_state(key: str, session: Session) -> Optional[dict]:
    """Get precomputed latest state for a key."""
    existing = session.query(LatestStateDB).filter(LatestStateDB.key == key).first()
    if not existing:
        return None
    return {
        "key": existing.key,
        "run_id": existing.run_id,
        "updated_at": existing.updated_at.isoformat() if existing.updated_at else None,
        "data": existing.data
    }

