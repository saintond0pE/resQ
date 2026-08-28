"""
Comprehensive unit test suite for Unit 7 Human Heat-Risk Engine.
"""
from datetime import datetime, timezone
import pytest

from thermal import (
    ThermalStressEngine,
    ThermalStressRecord,
    ThermalIndexResult,
    CalculationStatus,
    ThermalCategory
)
from district_profiles import DistrictProfile, DistrictProfileRegistry
from risk import (
    HumanRiskEngine,
    HazardCalculator,
    ExposureCalculator,
    VulnerabilityCalculator,
    PersistenceCalculator,
    RiskCategory,
    PriorityLevel,
    DominantHazardMetric
)


class TestHumanHeatRiskEngine:
    
    # 1. Low hazard + low exposure -> LOW risk
    def test_low_hazard_low_exposure(self):
        # Mild weather: 24°C, 40% RH
        thermal_rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 24.0, "relative_humidity": 40.0, "wind_speed": 3.0},
            "latitude": 28.6139,
            "longitude": 77.2090
        })
        profile = DistrictProfile(
            district_id="test_low_exp",
            district_name="Low Density Area",
            state_id="01",
            state_name="Test State",
            population_density=50.0,
            outdoor_worker_fraction=0.20,
            urban_fraction=0.10,
            elderly_ratio=0.05,
            children_ratio=0.05,
            socioeconomic_vulnerability=0.20
        )
        risk_rec = HumanRiskEngine.evaluate_record(thermal_rec, district_profile=profile)
        assert risk_rec.risk_class == RiskCategory.LOW
        assert risk_rec.risk_score < 25.0
        assert risk_rec.priority_level == PriorityLevel.NORMAL

    # 2. High hazard + low exposure -> MODERATE to HIGH risk
    def test_high_hazard_low_exposure(self):
        # Extreme heat: 44°C, 45% RH, high solar
        thermal_rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 44.0, "relative_humidity": 45.0, "wind_speed": 1.0, "shortwave_radiation": 900.0}
        })
        low_exp_profile = DistrictProfile(
            district_id="low_exp",
            district_name="Sparse Desert",
            state_id="08",
            state_name="Rajasthan",
            population_density=15.0,
            outdoor_worker_fraction=0.20,
            urban_fraction=0.05,
            elderly_ratio=0.06,
            children_ratio=0.06,
            socioeconomic_vulnerability=0.30
        )
        risk_rec = HumanRiskEngine.evaluate_record(thermal_rec, district_profile=low_exp_profile)
        assert risk_rec.hazard.score >= 0.70
        assert risk_rec.risk_score >= 25.0  # High hazard elevates risk above low

    # 3. High hazard + high exposure -> VERY HIGH or EXTREME risk
    def test_high_hazard_high_exposure(self):
        # Extreme heat: 43°C, 55% RH, high solar radiation
        thermal_rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 43.0, "relative_humidity": 55.0, "wind_speed": 1.0, "shortwave_radiation": 850.0}
        })
        high_exp_profile = DistrictProfile(
            district_id="07_01",
            district_name="New Delhi",
            state_id="07",
            state_name="Delhi",
            population_density=12000.0,
            outdoor_worker_fraction=0.45,
            urban_fraction=0.98,
            elderly_ratio=0.08,
            children_ratio=0.08,
            socioeconomic_vulnerability=0.55
        )
        risk_rec = HumanRiskEngine.evaluate_record(thermal_rec, district_profile=high_exp_profile)
        assert risk_rec.risk_class in [RiskCategory.VERY_HIGH, RiskCategory.EXTREME]
        assert risk_rec.priority_level in [PriorityLevel.CRITICAL, PriorityLevel.EMERGENCY]

    # 4. High hazard + high vulnerability
    def test_high_hazard_high_vulnerability(self):
        thermal_rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 41.0, "relative_humidity": 50.0, "wind_speed": 1.5, "shortwave_radiation": 800.0}
        })
        high_vuln_profile = DistrictProfile(
            district_id="10_236",
            district_name="Vulnerable Rural District",
            state_id="10",
            state_name="Bihar",
            population_density=900.0,
            outdoor_worker_fraction=0.70,
            urban_fraction=0.15,
            elderly_ratio=0.12,
            children_ratio=0.14,
            socioeconomic_vulnerability=0.85
        )
        risk_rec = HumanRiskEngine.evaluate_record(thermal_rec, district_profile=high_vuln_profile)
        assert risk_rec.vulnerability.score > 0.65
        assert risk_rec.risk_score > 45.0

    # 5. Multi-day persistence compounds risk
    def test_persistence_multiplier(self):
        thermal_rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 39.0, "relative_humidity": 50.0, "wind_speed": 2.0, "shortwave_radiation": 600.0}
        })
        # Single-day
        single_day = HumanRiskEngine.evaluate_record(thermal_rec, consecutive_days=1)
        # 3-day persistent heatwave
        multi_day = HumanRiskEngine.evaluate_record(thermal_rec, consecutive_days=3)
        # 5-day prolonged heatwave
        prolonged = HumanRiskEngine.evaluate_record(thermal_rec, consecutive_days=5)
        
        assert multi_day.persistence.multiplier > single_day.persistence.multiplier
        assert prolonged.persistence.multiplier > multi_day.persistence.multiplier
        assert multi_day.risk_score > single_day.risk_score
        assert prolonged.risk_score > multi_day.risk_score

    # 6. Zero hazard baseline: H = 0 implies Risk = 0
    def test_zero_hazard_implies_zero_risk(self):
        # Comfortable cool day: 18°C, 40% RH
        thermal_rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 18.0, "relative_humidity": 40.0, "wind_speed": 2.0}
        })
        # Even with high density / vulnerable district:
        dense_profile = DistrictProfile(
            district_id="dense",
            district_name="Dense City",
            state_id="01",
            state_name="State",
            population_density=15000.0,
            outdoor_worker_fraction=0.60,
            urban_fraction=1.0,
            elderly_ratio=0.10,
            children_ratio=0.10,
            socioeconomic_vulnerability=0.80
        )
        risk_rec = HumanRiskEngine.evaluate_record(thermal_rec, district_profile=dense_profile)
        assert risk_rec.hazard.score == 0.0
        assert risk_rec.risk_score == 0.0
        assert risk_rec.risk_class == RiskCategory.LOW

    # 7. Missing exposure / vulnerability data fallback
    def test_district_fallback_registry(self):
        thermal_rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 35.0, "relative_humidity": 50.0},
            "district_id": "unknown_999",
            "district_name": "Nonexistent District",
            "state_id": "XX",
            "state_name": "Unknown State"
        })
        # Evaluates gracefully using national baseline fallback
        risk_rec = HumanRiskEngine.evaluate_record(thermal_rec)
        assert risk_rec.exposure.score > 0.0
        assert risk_rec.vulnerability.score > 0.0
        assert risk_rec.input_provenance["exposure_profile"] == "estimated_profile"

    # 8. Nighttime heat recovery failure penalty
    def test_nighttime_cooling_failure(self):
        thermal_rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 38.0, "relative_humidity": 50.0, "wind_speed": 1.0}
        })
        # Cool night (20°C min) vs hot night (30°C min)
        cool_night_risk = HumanRiskEngine.evaluate_record(thermal_rec, nighttime_tmin_c=20.0)
        hot_night_risk = HumanRiskEngine.evaluate_record(thermal_rec, nighttime_tmin_c=30.0)
        
        assert hot_night_risk.hazard.nighttime_penalty > 0.0
        assert cool_night_risk.hazard.nighttime_penalty == 0.0
        assert hot_night_risk.hazard.score > cool_night_risk.hazard.score
        assert hot_night_risk.risk_score > cool_night_risk.risk_score

    # 9. Climatological anomaly detection
    def test_climatological_anomaly_flag(self):
        thermal_rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 45.0, "relative_humidity": 30.0}
        })
        profile = DistrictProfile(
            district_id="test",
            district_name="City",
            state_id="01",
            state_name="State",
            climatological_summer_tmax_normal=38.0
        )
        # Daily max 45°C vs normal 38°C -> +7°C anomaly (IMD heatwave anomaly >= 4.5°C)
        risk_rec = HumanRiskEngine.evaluate_record(
            thermal_rec,
            district_profile=profile,
            daily_tmax_c=45.0
        )
        assert risk_rec.hazard.climatological_anomaly == 7.0
        assert risk_rec.hazard.unusual_heat_flag is True
        assert any("Unseasonal heat spike" in d for d in risk_rec.primary_risk_drivers)

    # 10. Explainability driver generation
    def test_explainability_drivers_generation(self):
        thermal_rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 42.0, "relative_humidity": 60.0, "wind_speed": 1.0, "shortwave_radiation": 800.0}
        })
        profile = DistrictProfile(
            district_id="07_01",
            district_name="New Delhi",
            state_id="07",
            state_name="Delhi",
            population_density=11000.0,
            outdoor_worker_fraction=0.50,
            urban_fraction=0.95,
            elderly_ratio=0.09,
            children_ratio=0.08,
            socioeconomic_vulnerability=0.60
        )
        risk_rec = HumanRiskEngine.evaluate_record(
            thermal_rec,
            district_profile=profile,
            nighttime_tmin_c=29.0,
            consecutive_days=3
        )
        assert len(risk_rec.primary_risk_drivers) >= 2
        # Check driver content strings
        driver_text = " ".join(risk_rec.primary_risk_drivers)
        assert "thermal hazard" in driver_text.lower()
        assert "nighttime" in driver_text.lower() or "outdoor" in driver_text.lower()

    # 11. Sensitivity Analysis (Monotonicity Check)
    def test_sensitivity_monotonicity(self):
        # Base scenario
        t_base = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 35.0, "relative_humidity": 45.0, "wind_speed": 2.0}
        })
        p_base = DistrictProfile(
            district_id="base",
            district_name="Base",
            state_id="01",
            state_name="State",
            population_density=500.0,
            outdoor_worker_fraction=0.35,
            urban_fraction=0.30,
            elderly_ratio=0.07,
            children_ratio=0.07,
            socioeconomic_vulnerability=0.40
        )
        r_base = HumanRiskEngine.evaluate_record(t_base, district_profile=p_base).risk_score

        # Higher Hazard -> Higher Risk
        t_higher = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 40.0, "relative_humidity": 55.0, "wind_speed": 2.0}
        })
        r_higher_hazard = HumanRiskEngine.evaluate_record(t_higher, district_profile=p_base).risk_score
        assert r_higher_hazard >= r_base

        # Higher Exposure -> Higher Risk
        p_higher_exp = DistrictProfile(
            district_id="base",
            district_name="Base",
            state_id="01",
            state_name="State",
            population_density=5000.0,
            outdoor_worker_fraction=0.60,
            urban_fraction=0.80,
            elderly_ratio=0.07,
            children_ratio=0.07,
            socioeconomic_vulnerability=0.40
        )
        r_higher_exp = HumanRiskEngine.evaluate_record(t_base, district_profile=p_higher_exp).risk_score
        assert r_higher_exp >= r_base

        # Higher Vulnerability -> Higher Risk
        p_higher_vuln = DistrictProfile(
            district_id="base",
            district_name="Base",
            state_id="01",
            state_name="State",
            population_density=500.0,
            outdoor_worker_fraction=0.35,
            urban_fraction=0.30,
            elderly_ratio=0.14,
            children_ratio=0.14,
            socioeconomic_vulnerability=0.85
        )
        r_higher_vuln = HumanRiskEngine.evaluate_record(t_base, district_profile=p_higher_vuln).risk_score
        assert r_higher_vuln >= r_base

    # 12. Serialization to Dictionary
    def test_record_to_dict_serialization(self):
        thermal_rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 36.0, "relative_humidity": 50.0},
            "latitude": 28.6139,
            "longitude": 77.2090,
            "district_id": "07_01",
            "district_name": "New Delhi",
            "state_id": "07",
            "state_name": "Delhi"
        })
        risk_rec = HumanRiskEngine.evaluate_record(thermal_rec)
        d = risk_rec.to_dict()
        assert "risk_score" in d
        assert "risk_class" in d
        assert "priority_level" in d
        assert "hazard" in d
        assert "exposure" in d
        assert "vulnerability" in d
        assert "persistence" in d
        assert "primary_risk_drivers" in d
