"""
District Demographic, Exposure, and Vulnerability Profiles for resQ Heatwave Early Warning System.

Provides district-level demographic, occupational, and socioeconomic fallback
profiles. Current built-in values are representative planning assumptions unless
a profile's data_provenance marks a field otherwise.
"""
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List


@dataclass
class DistrictProfile:
    """Demographic, occupational, and socioeconomic profile of an administrative district."""
    district_id: str
    district_name: str
    state_id: str
    state_name: str
    
    # Exposure indicators
    population_density: float = 800.0          # Persons per km²
    outdoor_worker_fraction: float = 0.40      # Fraction in agriculture, construction, informal outdoor labor
    urban_fraction: float = 0.35               # Fraction living in urban built-up environment
    
    # Vulnerability indicators
    elderly_ratio: float = 0.08                # Fraction aged >= 65 years
    children_ratio: float = 0.09               # Fraction aged < 5 years
    socioeconomic_vulnerability: float = 0.45  # 0-1 index of precarious housing / lack of cooling / poverty
    
    # Climatological baseline
    climatological_summer_tmax_normal: float = 40.0  # °C baseline normal for summer heat
    
    # Adaptive / Protective capacity (Optional)
    cooling_shelter_density: Optional[float] = None  # Shelters per 100k population
    hospital_bed_capacity: Optional[float] = None    # Beds per 100k population
    
    # Provenance
    data_provenance: Dict[str, str] = field(default_factory=lambda: {
        "demographics": "estimated_profile",
        "workforce": "estimated_profile",
        "socioeconomic": "estimated_profile",
        "climatology": "estimated_profile"
    })


class DistrictProfileRegistry:
    """
    Registry for district-level exposure and vulnerability profiles.
    Singleton pattern providing district profiles with state and national fallbacks.
    """
    
    _instance: Optional['DistrictProfileRegistry'] = None
    
    def __init__(self):
        self._profiles: Dict[str, DistrictProfile] = {}
        self._profiles_by_name: Dict[str, DistrictProfile] = {}
        self._state_defaults: Dict[str, DistrictProfile] = {}
        self._init_default_profiles()
    
    @classmethod
    def get_instance(cls) -> 'DistrictProfileRegistry':
        """Get or create singleton instance."""
        if cls._instance is None:
            cls._instance = DistrictProfileRegistry()
        return cls._instance
    
    def _init_default_profiles(self):
        """Initialize representative district and state profiles."""
        
        # Delhi (High density, high urban, significant informal/outdoor labor, low agricultural)
        self.register_profile(DistrictProfile(
            district_id="07_01",
            district_name="New Delhi",
            state_id="07",
            state_name="Delhi",
            population_density=11297.0,
            outdoor_worker_fraction=0.32,
            urban_fraction=0.98,
            elderly_ratio=0.07,
            children_ratio=0.08,
            socioeconomic_vulnerability=0.30,
            climatological_summer_tmax_normal=41.5,
            cooling_shelter_density=2.5,
            hospital_bed_capacity=280.0
        ))
        
        self.register_profile(DistrictProfile(
            district_id="07_02",
            district_name="Delhi",
            state_id="07",
            state_name="Delhi",
            population_density=9340.0,
            outdoor_worker_fraction=0.35,
            urban_fraction=0.95,
            elderly_ratio=0.07,
            children_ratio=0.08,
            socioeconomic_vulnerability=0.35,
            climatological_summer_tmax_normal=41.0,
            cooling_shelter_density=2.0,
            hospital_bed_capacity=240.0
        ))

        # Mumbai (Extremely high density, high slum/tin roof housing, high humidity exposure)
        self.register_profile(DistrictProfile(
            district_id="27_518",
            district_name="Mumbai",
            state_id="27",
            state_name="Maharashtra",
            population_density=20000.0,
            outdoor_worker_fraction=0.38,
            urban_fraction=1.00,
            elderly_ratio=0.08,
            children_ratio=0.07,
            socioeconomic_vulnerability=0.48,
            climatological_summer_tmax_normal=34.5,
            cooling_shelter_density=1.5,
            hospital_bed_capacity=220.0
        ))

        # Ahmedabad, Gujarat (High dry heat, pioneering Heat Action Plan)
        self.register_profile(DistrictProfile(
            district_id="24_474",
            district_name="Ahmedabad",
            state_id="24",
            state_name="Gujarat",
            population_density=900.0,
            outdoor_worker_fraction=0.42,
            urban_fraction=0.84,
            elderly_ratio=0.08,
            children_ratio=0.08,
            socioeconomic_vulnerability=0.38,
            climatological_summer_tmax_normal=43.0,
            cooling_shelter_density=4.0,
            hospital_bed_capacity=250.0
        ))

        # Rural / Agricultural District Representative (e.g. Gaya, Bihar)
        self.register_profile(DistrictProfile(
            district_id="10_236",
            district_name="Gaya",
            state_id="10",
            state_name="Bihar",
            population_density=880.0,
            outdoor_worker_fraction=0.68,
            urban_fraction=0.13,
            elderly_ratio=0.06,
            children_ratio=0.12,
            socioeconomic_vulnerability=0.72,
            climatological_summer_tmax_normal=42.5,
            cooling_shelter_density=0.5,
            hospital_bed_capacity=65.0
        ))

        # Bengaluru Urban, Karnataka
        self.register_profile(DistrictProfile(
            district_id="29_572",
            district_name="Bengaluru Urban",
            state_id="29",
            state_name="Karnataka",
            population_density=4381.0,
            outdoor_worker_fraction=0.28,
            urban_fraction=0.91,
            elderly_ratio=0.08,
            children_ratio=0.07,
            socioeconomic_vulnerability=0.25,
            climatological_summer_tmax_normal=34.0,
            cooling_shelter_density=2.0,
            hospital_bed_capacity=310.0
        ))
    
    def register_profile(self, profile: DistrictProfile) -> None:
        """Register or update a district profile."""
        self._profiles[profile.district_id] = profile
        self._profiles_by_name[profile.district_name.lower()] = profile
        
        # Also maintain state-level fallback profile
        if profile.state_id not in self._state_defaults:
            self._state_defaults[profile.state_id] = profile
    
    def get_profile(
        self,
        district_id: Optional[str] = None,
        district_name: Optional[str] = None,
        state_id: Optional[str] = None,
        state_name: Optional[str] = None
    ) -> DistrictProfile:
        """
        Get district profile with graceful hierarchy fallback:
        1. Exact district_id match
        2. Exact district_name match
        3. State-level default profile
        4. National baseline profile
        """
        if district_id and district_id in self._profiles:
            return self._profiles[district_id]
        
        if district_name and district_name.lower() in self._profiles_by_name:
            return self._profiles_by_name[district_name.lower()]
        
        if state_id and state_id in self._state_defaults:
            p = self._state_defaults[state_id]
            return DistrictProfile(
                district_id=district_id or f"{state_id}_fallback",
                district_name=district_name or f"{state_name or state_id} District",
                state_id=state_id,
                state_name=state_name or p.state_name,
                population_density=p.population_density,
                outdoor_worker_fraction=p.outdoor_worker_fraction,
                urban_fraction=p.urban_fraction,
                elderly_ratio=p.elderly_ratio,
                children_ratio=p.children_ratio,
                socioeconomic_vulnerability=p.socioeconomic_vulnerability,
                climatological_summer_tmax_normal=p.climatological_summer_tmax_normal,
                data_provenance={"source": "state_fallback_profile"}
            )
        
        # National baseline fallback
        return DistrictProfile(
            district_id=district_id or "national_baseline",
            district_name=district_name or "Unknown District",
            state_id=state_id or "IN",
            state_name=state_name or "India",
            population_density=500.0,
            outdoor_worker_fraction=0.45,
            urban_fraction=0.35,
            elderly_ratio=0.08,
            children_ratio=0.09,
            socioeconomic_vulnerability=0.45,
            climatological_summer_tmax_normal=39.0,
            data_provenance={"source": "national_baseline_fallback"}
        )
