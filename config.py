"""
Configuration management for resQ Heatwave Early Warning System.
"""
from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """Application settings."""
    
    # Open-Meteo Configuration
    OPEN_METEO_BASE_URL: str = "https://api.open-meteo.com/v1/forecast"
    OPEN_METEO_TIMEOUT_SECONDS: int = 30
    OPEN_METEO_MAX_RETRIES: int = 3
    OPEN_METEO_RETRY_DELAY_SECONDS: float = 1.0
    
    # Database Configuration
    DATABASE_URL: str = "sqlite:///./resq.db"
    
    # Application Configuration
    APP_NAME: str = "resQ Heatwave Early Warning System"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = True
    DEMO_MODE: bool = True
    
    # Pipeline & Scheduling Configuration
    FRESH_THRESHOLD_HOURS: float = 3.0
    AGING_THRESHOLD_HOURS: float = 6.0
    STALE_THRESHOLD_HOURS: float = 12.0
    
    PIPELINE_MAX_RETRIES: int = 3
    PIPELINE_RETRY_INITIAL_BACKOFF: float = 0.5
    PIPELINE_RETRY_BACKOFF_FACTOR: float = 2.0
    
    SCHEDULER_INTERVAL_MINUTES: int = 60
    SCHEDULER_ENABLED: bool = False
    
    DEFAULT_PIPELINE_LOCATIONS: list[tuple[float, float]] = [
        (28.6139, 77.2090),  # Delhi
        (19.0760, 72.8777),  # Mumbai
        (12.9716, 77.5946),  # Bengaluru
        (22.5726, 88.3639),  # Kolkata
        (13.0827, 80.2707),  # Chennai
    ]

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
