"""
Tests for Unit 8 - Explainability & Decision Support
"""
from datetime import datetime, timezone
import pytest

from risk import HumanRiskRecord, RiskCategory, PriorityLevel, HazardAssessment, DominantHazardMetric, ExposureAssessment, VulnerabilityAssessment, PersistenceAssessment
from thermal import ThermalStressRecord, ThermalIndexResult, CalculationStatus, InputStatus
from decision import DecisionSupportEngine

def _mock_thermal_record(status=CalculationStatus.CALCULATED):
    return ThermalStressRecord(
        latitude=28.6,
        longitude=77.2,
        forecast_valid_at=datetime.now(timezone.utc),
        retrieved_at=datetime.now(timezone.utc),
        heat_index=ThermalIndexResult(45.0, "HI", status, ""),
        utci=ThermalIndexResult(42.0, "UTCI", status, ""),
        wbgt=ThermalIndexResult(32.0, "WBGT", status, ""),
        mrt=ThermalIndexResult(45.0, "MRT", status, "")
    )

def _mock_risk_record(score, category, priority, unusual_heat=False):
    return HumanRiskRecord(
        forecast_valid_at=datetime.now(timezone.utc),
        retrieved_at=datetime.now(timezone.utc),
        latitude=28.6,
        longitude=77.2,
        district_id="test_id",
        district_name="Test District",
        state_id="test_state",
        state_name="Test State",
        hazard=HazardAssessment(
            score=0.8 if score >= 70 else 0.4 if score >= 40 else 0.1,
            dominant_metric=DominantHazardMetric.UTCI,
            utci_hazard=0.8,
            nighttime_penalty=0.1,
            unusual_heat_flag=unusual_heat,
            climatological_anomaly=5.0 if unusual_heat else None
        ),
        exposure=ExposureAssessment(
            score=0.75,
            population_density=10000,
            outdoor_worker_fraction=0.5,
            urban_fraction=0.8
        ),
        vulnerability=VulnerabilityAssessment(
            score=0.75,
            elderly_ratio=0.1,
            children_ratio=0.1,
            socioeconomic_vulnerability=0.6
        ),
        persistence=PersistenceAssessment(
            multiplier=1.2,
            consecutive_high_heat_hours=12,
            consecutive_high_heat_days=3,
            category="MULTI_DAY_PERSISTENT_HEAT"
        ),
        risk_score=score,
        risk_class=category,
        priority_level=priority
    )

def test_extreme_risk_produces_urgent_recommendations():
    thermal = _mock_thermal_record()
    risk = _mock_risk_record(95.0, RiskCategory.EXTREME, PriorityLevel.EMERGENCY)
    
    decision = DecisionSupportEngine.evaluate(risk, thermal)
    assert decision.alert.alert_level == "EMERGENCY"
    assert "Urgent:" in decision.recommendations.citizens[0]
    assert "Mandatory suspension" in decision.recommendations.outdoor_workers[0]

def test_low_risk_produces_proportionate_recommendations():
    thermal = _mock_thermal_record()
    risk = _mock_risk_record(15.0, RiskCategory.LOW, PriorityLevel.NORMAL)
    
    # Manually override hazard to low for this test
    risk.hazard.score = 0.1
    risk.exposure.score = 0.1
    risk.vulnerability.score = 0.1
    risk.persistence.multiplier = 1.0
    
    decision = DecisionSupportEngine.evaluate(risk, thermal)
    assert decision.alert.alert_level == "NORMAL"
    assert "Maintain normal hydration" in decision.recommendations.citizens[0]
    assert "Conditions are within normal bounds" in decision.alert.alert_summary

def test_missing_inputs_produce_uncertainty_flags():
    thermal = _mock_thermal_record(status=CalculationStatus.UNAVAILABLE)
    risk = _mock_risk_record(50.0, RiskCategory.MODERATE, PriorityLevel.WATCH)
    
    decision = DecisionSupportEngine.evaluate(risk, thermal)
    assert decision.confidence.assessment_confidence == "MODERATE"
    assert "UTCI" in decision.confidence.missing_inputs
    assert decision.confidence.data_completeness != "HIGH"

def test_drivers_are_prioritized_correctly():
    thermal = _mock_thermal_record()
    risk = _mock_risk_record(80.0, RiskCategory.VERY_HIGH, PriorityLevel.CRITICAL)
    
    decision = DecisionSupportEngine.evaluate(risk, thermal)
    # Check that high scores went to primary
    assert any("Extreme UTCI thermal stress" in d for d in decision.explanation.primary_drivers)
    assert any("High urban population exposure" in d for d in decision.explanation.primary_drivers)
    assert any("Multi-day heat persistence compounding risk" in d for d in decision.explanation.primary_drivers)

def test_contextual_flags_remain_separate():
    thermal = _mock_thermal_record()
    risk = _mock_risk_record(80.0, RiskCategory.VERY_HIGH, PriorityLevel.CRITICAL, unusual_heat=True)
    
    decision = DecisionSupportEngine.evaluate(risk, thermal)
    assert any("Unseasonal heat anomaly" in d for d in decision.explanation.contextual_flags)
    assert not any("Unseasonal heat anomaly" in d for d in decision.explanation.primary_drivers)

def test_alert_ready_output_structured_correctly():
    thermal = _mock_thermal_record()
    risk = _mock_risk_record(75.0, RiskCategory.HIGH, PriorityLevel.WARNING)
    
    decision = DecisionSupportEngine.evaluate(risk, thermal)
    dict_val = decision.to_dict()
    assert "alert" in dict_val
    assert dict_val["alert"]["alert_level"] == "WARNING"
    assert "Heat Warning" in dict_val["alert"]["alert_title"]
