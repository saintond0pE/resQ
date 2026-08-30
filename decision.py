"""
Decision Support Engine for resQ Heatwave Early Warning System.

Provides structured explainability, data confidence assessment, 
stakeholder recommendations, and alert readiness formatting.
"""
from dataclasses import dataclass, field
from typing import List, Dict, Any, Optional
from datetime import datetime, timezone

from risk import HumanRiskRecord, RiskCategory, PriorityLevel
from thermal import ThermalStressRecord, CalculationStatus

@dataclass
class Explanation:
    primary_drivers: List[str]
    secondary_drivers: List[str]
    contextual_flags: List[str]

@dataclass
class ConfidenceData:
    data_completeness: str
    assessment_confidence: str
    uncertainty_flags: List[str]
    estimated_inputs: List[str]
    missing_inputs: List[str]

@dataclass
class StakeholderRecommendations:
    citizens: List[str]
    outdoor_workers: List[str]
    local_authorities: List[str]
    health_services: List[str]

@dataclass
class AlertReadiness:
    alert_level: str
    alert_title: str
    alert_summary: str
    valid_from: Optional[datetime]
    valid_until: Optional[datetime]

@dataclass
class DecisionSupportRecord:
    forecast_valid_at: Optional[datetime]
    retrieved_at: Optional[datetime]
    latitude: float
    longitude: float
    district_id: Optional[str]
    district_name: Optional[str]
    state_id: Optional[str]
    state_name: Optional[str]
    
    risk_score: float
    risk_class: str
    priority_level: str
    
    explanation: Explanation
    confidence: ConfidenceData
    recommendations: StakeholderRecommendations
    alert: AlertReadiness
    
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "identity": {
                "forecast_valid_at": self.forecast_valid_at.isoformat() if self.forecast_valid_at else None,
                "retrieved_at": self.retrieved_at.isoformat() if self.retrieved_at else None,
                "latitude": self.latitude,
                "longitude": self.longitude,
                "district_id": self.district_id,
                "district_name": self.district_name,
                "state_id": self.state_id,
                "state_name": self.state_name,
            },
            "risk_summary": {
                "risk_score": self.risk_score,
                "risk_class": self.risk_class,
                "priority_level": self.priority_level
            },
            "explanation": {
                "primary_drivers": self.explanation.primary_drivers,
                "secondary_drivers": self.explanation.secondary_drivers,
                "contextual_flags": self.explanation.contextual_flags,
            },
            "confidence": {
                "data_completeness": self.confidence.data_completeness,
                "assessment_confidence": self.confidence.assessment_confidence,
                "uncertainty_flags": self.confidence.uncertainty_flags,
                "estimated_inputs": self.confidence.estimated_inputs,
                "missing_inputs": self.confidence.missing_inputs,
            },
            "recommendations": {
                "citizens": self.recommendations.citizens,
                "outdoor_workers": self.recommendations.outdoor_workers,
                "local_authorities": self.recommendations.local_authorities,
                "health_services": self.recommendations.health_services,
            },
            "alert": {
                "alert_level": self.alert.alert_level,
                "alert_title": self.alert.alert_title,
                "alert_summary": self.alert.alert_summary,
                "valid_from": self.alert.valid_from.isoformat() if self.alert.valid_from else None,
                "valid_until": self.alert.valid_until.isoformat() if self.alert.valid_until else None,
            },
            "metadata": self.metadata
        }


class DecisionSupportEngine:
    
    @staticmethod
    def _generate_explanation(risk_record: HumanRiskRecord) -> Explanation:
        primary = []
        secondary = []
        contextual = []
        
        # Hazard
        h = risk_record.hazard
        if h.score >= 0.70:
            primary.append(f"Extreme {h.dominant_metric.value} thermal stress")
        elif h.score >= 0.40:
            secondary.append(f"Elevated {h.dominant_metric.value} conditions")
            
        if h.nighttime_penalty >= 0.08:
            secondary.append("High nighttime minimum temperature preventing recovery")
            
        if h.unusual_heat_flag:
            contextual.append(f"Unseasonal heat anomaly (+{h.climatological_anomaly}°C)")
            
        # Exposure
        e = risk_record.exposure
        if e.score >= 0.70 and e.population_density >= 5000:
            primary.append("High urban population exposure")
        elif e.score >= 0.40 and e.population_density >= 5000:
            secondary.append("High urban population exposure")
            
        if e.score >= 0.70 and e.outdoor_worker_fraction >= 0.45:
            primary.append("Large outdoor worker population exposed")
        elif e.score >= 0.40 and e.outdoor_worker_fraction >= 0.45:
            secondary.append("Large outdoor worker population exposed")
            
        # Vulnerability
        v = risk_record.vulnerability
        if v.score >= 0.70:
            primary.append("High district socioeconomic and demographic vulnerability")
        elif v.score >= 0.40:
            secondary.append("Elevated demographic vulnerability")
            
        # Persistence
        p = risk_record.persistence
        if p.multiplier > 1.10:
            primary.append("Multi-day heat persistence compounding risk")
            
        if not primary and not secondary:
            contextual.append("Conditions are within normal bounds")
            
        return Explanation(
            primary_drivers=primary,
            secondary_drivers=secondary,
            contextual_flags=contextual
        )

    @staticmethod
    def _assess_confidence(risk_record: HumanRiskRecord, thermal_record: ThermalStressRecord) -> ConfidenceData:
        uncertainties = []
        estimated = []
        missing = []
        
        # Weather completeness
        uncertainties.append("Weather data is model-derived, not direct station observation")
        
        # Thermal completeness
        if thermal_record.utci and thermal_record.utci.status == CalculationStatus.ESTIMATED:
            estimated.append("UTCI (estimated from components)")
        elif not thermal_record.utci or thermal_record.utci.status == CalculationStatus.UNAVAILABLE:
            missing.append("UTCI")
            
        if thermal_record.wbgt and thermal_record.wbgt.status == CalculationStatus.ESTIMATED:
            estimated.append("WBGT (estimated without physical black globe)")
            
        if thermal_record.mrt and thermal_record.mrt.status == CalculationStatus.ESTIMATED:
            estimated.append("MRT (estimated from available radiation/temp)")
            
        # Profile confidence
        exp_prov = risk_record.input_provenance.get("exposure_profile", "")
        vul_prov = risk_record.input_provenance.get("vulnerability_profile", "")
        if "estimated_profile" in exp_prov or "estimated_profile" in vul_prov:
            uncertainties.append("District vulnerability profile uses representative baseline, not real-time data")
            
        completeness = "HIGH" if not missing else "MODERATE" if len(missing) < 2 else "LIMITED"
        conf_level = "MODERATE" if estimated or uncertainties else "HIGH"
        
        return ConfidenceData(
            data_completeness=completeness,
            assessment_confidence=conf_level,
            uncertainty_flags=uncertainties,
            estimated_inputs=estimated,
            missing_inputs=missing
        )

    @staticmethod
    def _generate_recommendations(risk_record: HumanRiskRecord) -> StakeholderRecommendations:
        priority = risk_record.priority_level
        
        citizens = []
        workers = []
        authorities = []
        health = []
        
        if priority == PriorityLevel.NORMAL:
            citizens.append("Maintain normal hydration.")
            workers.append("Follow standard occupational safety guidelines.")
            authorities.append("Routine monitoring of weather forecasts.")
            health.append("Standard operational readiness.")
            
        elif priority == PriorityLevel.WATCH:
            citizens.append("Stay hydrated and avoid strenuous activity during peak heat hours.")
            workers.append("Ensure regular water access and observe rest cycles.")
            authorities.append("Increase public awareness messaging for vulnerable groups.")
            health.append("Monitor for early signs of heat-related illness in clinics.")
            
        elif priority == PriorityLevel.WARNING:
            citizens.append("Limit outdoor exposure during midday. Seek cooling centers if needed.")
            workers.append("Enforce strict work-rest schedules. Provide shaded recovery areas.")
            authorities.append("Activate targeted heat response protocols for high-risk zones.")
            health.append("Prepare for increased heat-related emergency cases.")
            
        elif priority == PriorityLevel.CRITICAL:
            citizens.append("Avoid prolonged outdoor exposure entirely. Check on elderly neighbors.")
            workers.append("Halt non-essential high-intensity outdoor labor during peak hours.")
            authorities.append("Coordinate high-priority response. Open cooling shelters.")
            health.append("Increase emergency readiness for heat stroke and cardiovascular strain.")
            
        elif priority == PriorityLevel.EMERGENCY:
            citizens.append("Urgent: Stay indoors in cool environments. Follow emergency directives.")
            workers.append("Mandatory suspension of all outdoor labor.")
            authorities.append("Maximum response readiness. Conduct welfare checks on vulnerable groups.")
            health.append("Activate maximum capacity for heat-stress mass casualties.")
            
        return StakeholderRecommendations(
            citizens=citizens,
            outdoor_workers=workers,
            local_authorities=authorities,
            health_services=health
        )

    @staticmethod
    def _generate_alert(risk_record: HumanRiskRecord, explanation: Explanation) -> AlertReadiness:
        priority = risk_record.priority_level
        district = risk_record.district_name or "Unknown District"
        
        if priority == PriorityLevel.NORMAL:
            title = "No Heat Alert"
            summary = "Conditions are within normal bounds."
        elif priority == PriorityLevel.WATCH:
            title = f"Heat Watch for {district}"
            summary = "Elevated heat conditions expected. Vulnerable groups should take precautions."
        elif priority == PriorityLevel.WARNING:
            title = f"Heat Warning for {district}"
            summary = "Dangerous heat levels expected. " + (explanation.primary_drivers[0] if explanation.primary_drivers else "Limit outdoor activities.")
        elif priority == PriorityLevel.CRITICAL:
            title = f"CRITICAL Heat Alert: {district}"
            summary = "Severe thermal hazard. " + (" ".join(explanation.primary_drivers[:2]) if explanation.primary_drivers else "")
        else:
            title = f"EMERGENCY Heat Warning: {district}"
            summary = "EXTREME HEAT EMERGENCY. " + (" ".join(explanation.primary_drivers[:2]) if explanation.primary_drivers else "")
            
        return AlertReadiness(
            alert_level=priority.value,
            alert_title=title,
            alert_summary=summary,
            valid_from=risk_record.forecast_valid_at,
            valid_until=risk_record.forecast_valid_at
        )

    @classmethod
    def evaluate(cls, risk_record: HumanRiskRecord, thermal_record: ThermalStressRecord) -> DecisionSupportRecord:
        explanation = cls._generate_explanation(risk_record)
        confidence = cls._assess_confidence(risk_record, thermal_record)
        recommendations = cls._generate_recommendations(risk_record)
        alert = cls._generate_alert(risk_record, explanation)
        
        return DecisionSupportRecord(
            forecast_valid_at=risk_record.forecast_valid_at,
            retrieved_at=risk_record.retrieved_at,
            latitude=risk_record.latitude,
            longitude=risk_record.longitude,
            district_id=risk_record.district_id,
            district_name=risk_record.district_name,
            state_id=risk_record.state_id,
            state_name=risk_record.state_name,
            risk_score=risk_record.risk_score,
            risk_class=risk_record.risk_class.value,
            priority_level=risk_record.priority_level.value,
            explanation=explanation,
            confidence=confidence,
            recommendations=recommendations,
            alert=alert,
            metadata={
                "decision_engine_version": "1.0.0",
                "generated_at": datetime.now(timezone.utc).isoformat()
            }
        )
