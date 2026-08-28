"""
Human Heat-Risk Engine for resQ Heatwave Early Warning System.

Combines environmental Thermal Hazard (Unit 6) with district-level Exposure,
Vulnerability, and Duration/Persistence to produce structured, explainable
Human Heat-Risk assessments.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Dict, Any, List
import math
from datetime import datetime, timezone

from thermal import ThermalStressRecord, ThermalIndexResult, CalculationStatus, InputStatus
from district_profiles import DistrictProfileRegistry, DistrictProfile


class RiskCategory(str, Enum):
    """Human Heat Risk categories."""
    LOW = "LOW"             # 0.0 - 24.9
    MODERATE = "MODERATE"   # 25.0 - 49.9
    HIGH = "HIGH"           # 50.0 - 69.9
    VERY_HIGH = "VERY_HIGH" # 70.0 - 84.9
    EXTREME = "EXTREME"     # 85.0 - 100.0


class PriorityLevel(str, Enum):
    """Institutional action priority level."""
    NORMAL = "NORMAL"
    WATCH = "WATCH"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"
    EMERGENCY = "EMERGENCY"


class DominantHazardMetric(str, Enum):
    """Primary thermal index driving the hazard assessment."""
    UTCI = "UTCI"
    WBGT = "WBGT"
    HEAT_INDEX = "HEAT_INDEX"
    NIGHTTIME_HEAT = "NIGHTTIME_HEAT"
    AMBIENT_TEMP = "AMBIENT_TEMP"


@dataclass
class HazardAssessment:
    """Breakdown of the environmental thermal hazard component."""
    score: float                         # 0.0 to 1.0
    dominant_metric: DominantHazardMetric
    utci_hazard: float = 0.0             # 0.0 to 1.0
    wbgt_hazard: float = 0.0             # 0.0 to 1.0
    hi_hazard: float = 0.0               # 0.0 to 1.0
    nighttime_penalty: float = 0.0       # 0.0 to 0.20
    climatological_anomaly: Optional[float] = None  # °C departure from normal
    unusual_heat_flag: bool = False
    category: RiskCategory = RiskCategory.LOW


@dataclass
class ExposureAssessment:
    """Breakdown of the population and occupational exposure component."""
    score: float                         # 0.0 to 1.0
    population_density: float            # Persons / km²
    outdoor_worker_fraction: float       # Fraction of workforce in outdoor labor
    urban_fraction: float                # Fraction living in urban built-up areas
    category: RiskCategory = RiskCategory.LOW


@dataclass
class VulnerabilityAssessment:
    """Breakdown of the physiological and socioeconomic vulnerability component."""
    score: float                         # 0.0 to 1.0
    elderly_ratio: float                 # Fraction >= 65 years
    children_ratio: float                # Fraction < 5 years
    socioeconomic_vulnerability: float   # 0.0 to 1.0 index of housing / cooling deficit
    category: RiskCategory = RiskCategory.LOW


@dataclass
class PersistenceAssessment:
    """Breakdown of multi-hour or multi-day heat duration / persistence."""
    multiplier: float = 1.0              # 1.0 to 1.5
    consecutive_high_heat_hours: int = 0
    consecutive_high_heat_days: int = 1
    category: str = "ISOLATED_HOURS"


@dataclass
class HumanRiskRecord:
    """Structured, explainable human heat-risk assessment record."""
    forecast_valid_at: Optional[datetime]
    retrieved_at: Optional[datetime]
    latitude: float
    longitude: float
    district_id: Optional[str]
    district_name: Optional[str]
    state_id: Optional[str]
    state_name: Optional[str]
    
    hazard: HazardAssessment
    exposure: ExposureAssessment
    vulnerability: VulnerabilityAssessment
    persistence: PersistenceAssessment
    
    risk_score: float                    # 0.0 to 100.0
    risk_class: RiskCategory
    priority_level: PriorityLevel
    
    primary_risk_drivers: List[str] = field(default_factory=list)
    input_provenance: Dict[str, str] = field(default_factory=dict)
    calculation_metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert HumanRiskRecord to a JSON-serializable dictionary."""
        return {
            "forecast_valid_at": self.forecast_valid_at.isoformat() if self.forecast_valid_at else None,
            "retrieved_at": self.retrieved_at.isoformat() if self.retrieved_at else None,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "district_id": self.district_id,
            "district_name": self.district_name,
            "state_id": self.state_id,
            "state_name": self.state_name,
            "hazard": {
                "score": round(self.hazard.score, 4),
                "dominant_metric": self.hazard.dominant_metric.value,
                "utci_hazard": round(self.hazard.utci_hazard, 4),
                "wbgt_hazard": round(self.hazard.wbgt_hazard, 4),
                "hi_hazard": round(self.hazard.hi_hazard, 4),
                "nighttime_penalty": round(self.hazard.nighttime_penalty, 4),
                "climatological_anomaly": round(self.hazard.climatological_anomaly, 2) if self.hazard.climatological_anomaly is not None else None,
                "unusual_heat_flag": self.hazard.unusual_heat_flag,
                "category": self.hazard.category.value
            },
            "exposure": {
                "score": round(self.exposure.score, 4),
                "population_density": round(self.exposure.population_density, 1),
                "outdoor_worker_fraction": round(self.exposure.outdoor_worker_fraction, 4),
                "urban_fraction": round(self.exposure.urban_fraction, 4),
                "category": self.exposure.category.value
            },
            "vulnerability": {
                "score": round(self.vulnerability.score, 4),
                "elderly_ratio": round(self.vulnerability.elderly_ratio, 4),
                "children_ratio": round(self.vulnerability.children_ratio, 4),
                "socioeconomic_vulnerability": round(self.vulnerability.socioeconomic_vulnerability, 4),
                "category": self.vulnerability.category.value
            },
            "persistence": {
                "multiplier": round(self.persistence.multiplier, 2),
                "consecutive_high_heat_hours": self.persistence.consecutive_high_heat_hours,
                "consecutive_high_heat_days": self.persistence.consecutive_high_heat_days,
                "category": self.persistence.category
            },
            "risk_score": round(self.risk_score, 2),
            "risk_class": self.risk_class.value,
            "priority_level": self.priority_level.value,
            "primary_risk_drivers": self.primary_risk_drivers,
            "input_provenance": self.input_provenance,
            "calculation_metadata": self.calculation_metadata
        }


class HazardCalculator:
    """Calculates normalized environmental Thermal Hazard Score H in [0.0, 1.0]."""
    
    @staticmethod
    def _normalize_utci(utci_c: Optional[float]) -> float:
        if utci_c is None:
            return 0.0
        if utci_c < 26.0:
            return 0.0
        elif utci_c < 32.0:
            return 0.0 + 0.35 * (utci_c - 26.0) / 6.0
        elif utci_c < 38.0:
            return 0.35 + 0.30 * (utci_c - 32.0) / 6.0
        elif utci_c < 46.0:
            return 0.65 + 0.25 * (utci_c - 38.0) / 8.0
        else:
            return min(1.0, 0.90 + 0.10 * (utci_c - 46.0) / 6.0)
            
    @staticmethod
    def _normalize_wbgt(wbgt_c: Optional[float]) -> float:
        if wbgt_c is None:
            return 0.0
        if wbgt_c < 26.7:
            return 0.0
        elif wbgt_c < 29.4:
            return 0.0 + 0.40 * (wbgt_c - 26.7) / 2.7
        elif wbgt_c < 31.1:
            return 0.40 + 0.30 * (wbgt_c - 29.4) / 1.7
        elif wbgt_c < 32.2:
            return 0.70 + 0.20 * (wbgt_c - 31.1) / 1.1
        else:
            return min(1.0, 0.90 + 0.10 * (wbgt_c - 32.2) / 2.0)
            
    @staticmethod
    def _normalize_hi(hi_c: Optional[float]) -> float:
        if hi_c is None:
            return 0.0
        if hi_c < 27.0:
            return 0.0
        elif hi_c < 32.2:
            return 0.0 + 0.30 * (hi_c - 27.0) / 5.2
        elif hi_c < 40.6:
            return 0.30 + 0.30 * (hi_c - 32.2) / 8.4
        elif hi_c < 54.4:
            return 0.60 + 0.30 * (hi_c - 40.6) / 13.8
        else:
            return min(1.0, 0.90 + 0.10 * (hi_c - 54.4) / 5.0)

    @classmethod
    def evaluate(
        cls,
        thermal_record: ThermalStressRecord,
        nighttime_tmin_c: Optional[float] = None,
        climatological_normal_tmax_c: Optional[float] = None,
        daily_tmax_c: Optional[float] = None
    ) -> HazardAssessment:
        """Evaluate thermal hazard from Unit 6 thermal stress indicators."""
        hi_val = thermal_record.heat_index.value if thermal_record.heat_index and thermal_record.heat_index.status != CalculationStatus.UNAVAILABLE else None
        wbgt_val = thermal_record.wbgt.value if thermal_record.wbgt and thermal_record.wbgt.status != CalculationStatus.UNAVAILABLE else None
        utci_val = thermal_record.utci.value if thermal_record.utci and thermal_record.utci.status != CalculationStatus.UNAVAILABLE else None
        
        utci_h = cls._normalize_utci(utci_val)
        wbgt_h = cls._normalize_wbgt(wbgt_val)
        hi_h = cls._normalize_hi(hi_val)
        
        # Determine dominant daytime hazard metric
        candidates = [
            (utci_h, DominantHazardMetric.UTCI),
            (wbgt_h, DominantHazardMetric.WBGT),
            (hi_h, DominantHazardMetric.HEAT_INDEX)
        ]
        max_h, dominant_metric = max(candidates, key=lambda x: x[0])
        
        # Weighted composite daytime thermal score
        # For general population: UTCI (0.40), WBGT (0.35), HI (0.25)
        available_weights = []
        available_scores = []
        if utci_val is not None:
            available_weights.append(0.40)
            available_scores.append(utci_h)
        if wbgt_val is not None:
            available_weights.append(0.35)
            available_scores.append(wbgt_h)
        if hi_val is not None:
            available_weights.append(0.25)
            available_scores.append(hi_h)
            
        if available_scores:
            daytime_score = sum(w * s for w, s in zip(available_weights, available_scores)) / sum(available_weights)
        else:
            daytime_score = 0.0
            dominant_metric = DominantHazardMetric.AMBIENT_TEMP
        
        # Nighttime thermoregulatory recovery failure penalty
        # WHO / NDMA: Tmin >= 25°C triggers steep cardiovascular strain
        nighttime_penalty = 0.0
        if nighttime_tmin_c is not None and nighttime_tmin_c >= 25.0:
            nighttime_penalty = min(0.20, (nighttime_tmin_c - 25.0) * 0.04)
            if nighttime_penalty > 0.10 and daytime_score < 0.50:
                dominant_metric = DominantHazardMetric.NIGHTTIME_HEAT
        
        total_hazard = min(1.0, daytime_score + nighttime_penalty)
        
        # Climatological Anomaly Check
        anomaly = None
        unusual_heat = False
        if daily_tmax_c is not None and climatological_normal_tmax_c is not None:
            anomaly = daily_tmax_c - climatological_normal_tmax_c
            if anomaly >= 4.5:  # IMD standard heatwave threshold departure
                unusual_heat = True
                
        # Category
        if total_hazard < 0.25:
            cat = RiskCategory.LOW
        elif total_hazard < 0.50:
            cat = RiskCategory.MODERATE
        elif total_hazard < 0.70:
            cat = RiskCategory.HIGH
        elif total_hazard < 0.85:
            cat = RiskCategory.VERY_HIGH
        else:
            cat = RiskCategory.EXTREME
            
        return HazardAssessment(
            score=round(total_hazard, 4),
            dominant_metric=dominant_metric,
            utci_hazard=round(utci_h, 4),
            wbgt_hazard=round(wbgt_h, 4),
            hi_hazard=round(hi_h, 4),
            nighttime_penalty=round(nighttime_penalty, 4),
            climatological_anomaly=round(anomaly, 2) if anomaly is not None else None,
            unusual_heat_flag=unusual_heat,
            category=cat
        )


class ExposureCalculator:
    """Calculates normalized district Exposure Score E in [0.0, 1.0]."""
    
    @staticmethod
    def evaluate(profile: DistrictProfile) -> ExposureAssessment:
        # Population density log-normalization (1 to 15,000+ per km²)
        pop_dens = max(1.0, profile.population_density)
        norm_density = min(1.0, math.log10(pop_dens) / math.log10(15000.0))
        
        outdoor_fraction = max(0.0, min(1.0, profile.outdoor_worker_fraction))
        urban_fraction = max(0.0, min(1.0, profile.urban_fraction))
        
        # Composite exposure
        exposure_score = (
            0.45 * norm_density
            + 0.35 * outdoor_fraction
            + 0.20 * urban_fraction
        )
        exposure_score = max(0.0, min(1.0, exposure_score))
        
        if exposure_score < 0.25:
            cat = RiskCategory.LOW
        elif exposure_score < 0.50:
            cat = RiskCategory.MODERATE
        elif exposure_score < 0.70:
            cat = RiskCategory.HIGH
        elif exposure_score < 0.85:
            cat = RiskCategory.VERY_HIGH
        else:
            cat = RiskCategory.EXTREME
            
        return ExposureAssessment(
            score=round(exposure_score, 4),
            population_density=profile.population_density,
            outdoor_worker_fraction=profile.outdoor_worker_fraction,
            urban_fraction=profile.urban_fraction,
            category=cat
        )


class VulnerabilityCalculator:
    """Calculates normalized district Vulnerability Score V in [0.0, 1.0]."""
    
    @staticmethod
    def evaluate(profile: DistrictProfile) -> VulnerabilityAssessment:
        # Age-based physiological sensitivity normalization
        norm_elderly = min(1.0, max(0.0, profile.elderly_ratio) / 0.15)
        norm_children = min(1.0, max(0.0, profile.children_ratio) / 0.15)
        socio = max(0.0, min(1.0, profile.socioeconomic_vulnerability))
        
        # Composite vulnerability
        vuln_score = (
            0.40 * socio
            + 0.35 * norm_elderly
            + 0.25 * norm_children
        )
        vuln_score = max(0.0, min(1.0, vuln_score))
        
        if vuln_score < 0.25:
            cat = RiskCategory.LOW
        elif vuln_score < 0.50:
            cat = RiskCategory.MODERATE
        elif vuln_score < 0.70:
            cat = RiskCategory.HIGH
        elif vuln_score < 0.85:
            cat = RiskCategory.VERY_HIGH
        else:
            cat = RiskCategory.EXTREME
            
        return VulnerabilityAssessment(
            score=round(vuln_score, 4),
            elderly_ratio=profile.elderly_ratio,
            children_ratio=profile.children_ratio,
            socioeconomic_vulnerability=profile.socioeconomic_vulnerability,
            category=cat
        )


class PersistenceCalculator:
    """Calculates duration & persistence multiplier P in [1.0, 1.5]."""
    
    @staticmethod
    def evaluate(
        consecutive_high_heat_hours: int = 0,
        consecutive_high_heat_days: int = 1
    ) -> PersistenceAssessment:
        # Multi-day persistence compounds cumulative physiological stress
        if consecutive_high_heat_days >= 4 or consecutive_high_heat_hours >= 24:
            multiplier = 1.45
            category = "PROLONGED_MULTI_DAY_HEATWAVE"
        elif consecutive_high_heat_days >= 3 or consecutive_high_heat_hours >= 12:
            multiplier = 1.30
            category = "MULTI_DAY_PERSISTENT_HEAT"
        elif consecutive_high_heat_days >= 2 or consecutive_high_heat_hours >= 6:
            multiplier = 1.15
            category = "EXTENDED_DAYTIME_EXPOSURE"
        else:
            multiplier = 1.00
            category = "ISOLATED_HOURLY_PEAK"
            
        return PersistenceAssessment(
            multiplier=multiplier,
            consecutive_high_heat_hours=consecutive_high_heat_hours,
            consecutive_high_heat_days=consecutive_high_heat_days,
            category=category
        )


class HumanRiskEngine:
    """
    Main Human Heat-Risk Engine.
    Combines Hazard, Exposure, Vulnerability, and Persistence into structured,
    explainable Human Heat-Risk records.
    """
    
    @classmethod
    def evaluate_record(
        cls,
        thermal_record: ThermalStressRecord,
        district_profile: Optional[DistrictProfile] = None,
        nighttime_tmin_c: Optional[float] = None,
        daily_tmax_c: Optional[float] = None,
        consecutive_hours: int = 0,
        consecutive_days: int = 1
    ) -> HumanRiskRecord:
        """
        Evaluate comprehensive Human Heat-Risk for a given thermal stress record.
        """
        registry = DistrictProfileRegistry.get_instance()
        profile = district_profile or registry.get_profile(
            district_id=thermal_record.district_id,
            district_name=thermal_record.district_name,
            state_id=thermal_record.state_id,
            state_name=thermal_record.state_name
        )
        
        # 1. Evaluate Hazard
        hazard_assessment = HazardCalculator.evaluate(
            thermal_record=thermal_record,
            nighttime_tmin_c=nighttime_tmin_c,
            climatological_normal_tmax_c=profile.climatological_summer_tmax_normal,
            daily_tmax_c=daily_tmax_c
        )
        
        # 2. Evaluate Exposure
        exposure_assessment = ExposureCalculator.evaluate(profile)
        
        # 3. Evaluate Vulnerability
        vulnerability_assessment = VulnerabilityCalculator.evaluate(profile)
        
        # 4. Evaluate Persistence
        persistence_assessment = PersistenceCalculator.evaluate(
            consecutive_high_heat_hours=consecutive_hours,
            consecutive_high_heat_days=consecutive_days
        )
        
        # 5. Core Mathematical Risk Formulation
        # Context Burden = 0.50 * Exposure + 0.50 * Vulnerability
        # Base Risk = Hazard * (0.40 + 0.60 * Context Burden)
        # Final Risk Score = min(100.0, 100.0 * Base Risk * Persistence)
        h = hazard_assessment.score
        e = exposure_assessment.score
        v = vulnerability_assessment.score
        p = persistence_assessment.multiplier
        
        if h == 0.0:
            final_risk_score = 0.0
        else:
            context_burden = 0.50 * e + 0.50 * v
            base_risk = h * (0.40 + 0.60 * context_burden)
            final_risk_score = round(min(100.0, 100.0 * base_risk * p), 2)
            
        # 6. Risk Classification
        if final_risk_score < 25.0:
            risk_class = RiskCategory.LOW
            priority = PriorityLevel.NORMAL
        elif final_risk_score < 50.0:
            risk_class = RiskCategory.MODERATE
            priority = PriorityLevel.WATCH
        elif final_risk_score < 70.0:
            risk_class = RiskCategory.HIGH
            priority = PriorityLevel.WARNING
        elif final_risk_score < 85.0:
            risk_class = RiskCategory.VERY_HIGH
            priority = PriorityLevel.CRITICAL
        else:
            risk_class = RiskCategory.EXTREME
            priority = PriorityLevel.EMERGENCY
            
        # 7. Explainability Driver Generation
        drivers = []
        if h >= 0.70:
            drivers.append(f"Severe environmental thermal hazard ({hazard_assessment.dominant_metric.value} stress)")
        elif h >= 0.40:
            drivers.append(f"Elevated environmental thermal hazard ({hazard_assessment.dominant_metric.value} stress)")
            
        if hazard_assessment.nighttime_penalty >= 0.08:
            drivers.append(f"High nighttime minimum temperature ({nighttime_tmin_c}°C) preventing nocturnal cooling")
            
        if hazard_assessment.unusual_heat_flag:
            drivers.append(f"Unseasonal heat spike (+{hazard_assessment.climatological_anomaly}°C above summer baseline)")
            
        if profile.outdoor_worker_fraction >= 0.45:
            drivers.append(f"High concentration of outdoor & informal workers ({int(profile.outdoor_worker_fraction * 100)}% of workforce)")
            
        if profile.population_density >= 5000:
            drivers.append(f"Dense urban population exposure ({int(profile.population_density):,} persons/km²)")
            
        if profile.socioeconomic_vulnerability >= 0.50:
            drivers.append(f"Elevated socioeconomic vulnerability & tin/asbestos housing cooling deficit")
            
        if profile.elderly_ratio >= 0.08:
            drivers.append(f"Significant elderly population concentration ({int(profile.elderly_ratio * 100)}% >= 65 years)")
            
        if persistence_assessment.multiplier > 1.10:
            drivers.append(f"Persistent multi-day heatwave condition ({persistence_assessment.category})")
            
        if not drivers:
            drivers.append("Normal environmental conditions within baseline adaptive capacity")
            
        # Provenance tracking
        provenance = {
            "hazard_source": "unit_6_thermal_engine",
            "exposure_profile": profile.data_provenance.get("workforce", "estimated_profile"),
            "vulnerability_profile": profile.data_provenance.get("socioeconomic", "estimated_profile"),
            "persistence_source": "forecast_timeseries" if consecutive_hours > 0 else "single_timestamp"
        }
        
        return HumanRiskRecord(
            forecast_valid_at=thermal_record.forecast_valid_at,
            retrieved_at=thermal_record.retrieved_at,
            latitude=thermal_record.latitude,
            longitude=thermal_record.longitude,
            district_id=thermal_record.district_id,
            district_name=thermal_record.district_name,
            state_id=thermal_record.state_id,
            state_name=thermal_record.state_name,
            hazard=hazard_assessment,
            exposure=exposure_assessment,
            vulnerability=vulnerability_assessment,
            persistence=persistence_assessment,
            risk_score=final_risk_score,
            risk_class=risk_class,
            priority_level=priority,
            primary_risk_drivers=drivers[:4],  # Top 4 most significant drivers
            input_provenance=provenance,
            calculation_metadata={
                "risk_engine_version": "1.0.0",
                "calculated_at": datetime.now(timezone.utc).isoformat()
            }
        )
