from datetime import datetime
from typing import Any, Dict
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, JSON

from database import Base

class UserProfileDB(Base):
    """Database model for a personalized user heat‑risk profile.
    All fields are nullable except `age_group`, which is required during onboarding.
    The `user_id` column stores an external authentication identifier when available.
    """
    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String(100), nullable=True, unique=True, index=True)
    age_group = Column(String(10), nullable=False)  # e.g. "0-17", "18-64", "65+"
    occupation = Column(String(100), nullable=True)
    heat_exposure = Column(String(20), nullable=True)          # indoor / outdoor / mixed
    outdoor_hours = Column(Float, nullable=True)               # hours per day during peak heat
    physical_activity_level = Column(String(15), nullable=True)  # low / moderate / high
    cooling_access = Column(String(10), nullable=True)         # none / partial / full
    hydration_access = Column(String(10), nullable=True)       # none / partial / full
    health_conditions = Column(JSON, nullable=True)            # e.g. ["CVD", "COPD"]
    medication_context = Column(JSON, nullable=True)           # e.g. ["diuretic", "beta_blocker"]
    pregnancy = Column(Boolean, nullable=True)
    # Structured adaptive‑capacity options (validated set)
    adaptive_capacity_factors = Column(JSON, nullable=True)    # e.g. ["community_cooling_center", "social_support"]
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)

    def as_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "age_group": self.age_group,
            "occupation": self.occupation,
            "heat_exposure": self.heat_exposure,
            "outdoor_hours": self.outdoor_hours,
            "physical_activity_level": self.physical_activity_level,
            "cooling_access": self.cooling_access,
            "hydration_access": self.hydration_access,
            "health_conditions": self.health_conditions,
            "medication_context": self.medication_context,
            "pregnancy": self.pregnancy,
            "adaptive_capacity_factors": self.adaptive_capacity_factors,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }
