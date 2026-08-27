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
    
    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()
