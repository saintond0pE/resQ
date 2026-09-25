from pydantic import BaseModel, Field
from typing import List, Optional

class UserProfileBase(BaseModel):
    age_group: str = Field(..., description="Age group, e.g., '0-17', '18-64', '65+'")
    occupation: Optional[str] = Field(None, description="User's occupation")
    heat_exposure: Optional[str] = Field(None, description="Indoor / outdoor / mixed")
    outdoor_hours: Optional[float] = Field(None, description="Average hours per day during peak heat")
    physical_activity_level: Optional[str] = Field(None, description="Low / moderate / high")
    cooling_access: Optional[str] = Field(None, description="None / partial / full")
    hydration_access: Optional[str] = Field(None, description="None / partial / full")
    health_conditions: Optional[List[str]] = Field(None, description="List of health conditions, e.g., ['CVD', 'COPD']")
    medication_context: Optional[List[str]] = Field(None, description="List of medication categories, e.g., ['diuretic']")
    pregnancy: Optional[bool] = Field(None, description="Pregnancy status, optional for privacy")
    adaptive_capacity_factors: Optional[List[str]] = Field(
        None, description="Validated adaptive capacity options, e.g., ['community_cooling_center', 'social_support']"
    )

class UserProfileCreate(UserProfileBase):
    user_id: Optional[str] = Field(None, description="External authentication identifier, nullable until auth is added")

class UserProfileUpdate(BaseModel):
    occupation: Optional[str] = None
    heat_exposure: Optional[str] = None
    outdoor_hours: Optional[float] = None
    physical_activity_level: Optional[str] = None
    cooling_access: Optional[str] = None
    hydration_access: Optional[str] = None
    health_conditions: Optional[List[str]] = None
    medication_context: Optional[List[str]] = None
    pregnancy: Optional[bool] = None
    adaptive_capacity_factors: Optional[List[str]] = None

class UserProfileResponse(UserProfileBase):
    id: int
    user_id: Optional[str]
    updated_at: Optional[str]

    class Config:
        orm_mode = True
