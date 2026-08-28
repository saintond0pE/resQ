"""
Comprehensive unit test suite for Unit 6 Thermal Stress Engine.
"""
from datetime import datetime, timezone
import pytest

from thermal import (
    HeatIndexCalculator,
    MRTCalculator,
    WBGTCalculator,
    UTCICalculator,
    ThermalStressEngine,
    CalculationStatus,
    InputStatus,
    ThermalCategory,
    ThermalStressRecord
)


class TestThermalStressEngine:
    
    # 1. Valid Heat Index calculation
    def test_valid_heat_index(self):
        # 35°C (95°F) with 60% RH -> high heat index
        result = HeatIndexCalculator.calculate(temperature_c=35.0, relative_humidity=60.0)
        assert result.status == CalculationStatus.CALCULATED
        assert result.value is not None
        assert result.value > 35.0  # Heat Index higher than air temp in high humidity
        assert result.unit == "°C"
        assert result.category in [ThermalCategory.HIGH, ThermalCategory.VERY_HIGH, ThermalCategory.EXTREME]

    # 2. Invalid temperature
    def test_invalid_temperature(self):
        result = HeatIndexCalculator.calculate(temperature_c=120.0, relative_humidity=50.0)
        assert result.status == CalculationStatus.UNAVAILABLE
        assert result.value is None
        assert "outside physical domain" in result.status_detail.lower()

    # 3. Invalid humidity
    def test_invalid_humidity(self):
        result = HeatIndexCalculator.calculate(temperature_c=35.0, relative_humidity=150.0)
        assert result.status == CalculationStatus.UNAVAILABLE
        assert result.value is None

    # 4. Missing humidity
    def test_missing_humidity(self):
        result = HeatIndexCalculator.calculate(temperature_c=35.0, relative_humidity=None)
        assert result.status == CalculationStatus.UNAVAILABLE
        assert result.value is None
        assert "missing required input" in result.status_detail.lower()

    # 5. Valid WBGT calculation
    def test_valid_wbgt_calculation(self):
        # 32°C, 50% RH, 2 m/s wind, 400 W/m² solar radiation
        result = WBGTCalculator.calculate(
            temperature_c=32.0,
            relative_humidity=50.0,
            wind_speed=2.0,
            shortwave_radiation=400.0
        )
        assert result.status == CalculationStatus.ESTIMATED
        assert result.value is not None
        assert result.unit == "°C"
        assert result.category is not None
        assert "globe_temperature_c" in result.metadata

    # 6. WBGT with estimated radiation/globe input
    def test_wbgt_estimated_globe_input(self):
        result = WBGTCalculator.calculate(
            temperature_c=30.0,
            relative_humidity=70.0,
            wind_speed=1.0,
            shortwave_radiation=600.0
        )
        assert result.status == CalculationStatus.ESTIMATED
        assert result.metadata["globe_temperature_status"] == "ESTIMATED"

    # 7. WBGT unavailable when required inputs cannot be obtained
    def test_wbgt_unavailable_missing_inputs(self):
        result = WBGTCalculator.calculate(
            temperature_c=None,
            relative_humidity=50.0
        )
        assert result.status == CalculationStatus.UNAVAILABLE
        assert result.value is None

    # 8. Valid UTCI calculation
    def test_valid_utci_calculation(self):
        result = UTCICalculator.calculate(
            temperature_c=30.0,
            relative_humidity=50.0,
            wind_speed=1.5,
            mrt_c=35.0
        )
        assert result.status == CalculationStatus.CALCULATED
        assert result.value is not None
        assert result.unit == "°C"
        assert result.category is not None

    # 9. UTCI with valid MRT
    def test_utci_with_valid_mrt(self):
        result = UTCICalculator.calculate(
            temperature_c=35.0,
            relative_humidity=40.0,
            wind_speed=2.0,
            mrt_c=45.0
        )
        assert result.status == CalculationStatus.CALCULATED
        assert result.value is not None
        assert result.metadata["mrt_used"] == 45.0

    # 10. UTCI when MRT cannot be calculated (fallback to estimated air temp MRT)
    def test_utci_mrt_fallback(self):
        result = UTCICalculator.calculate(
            temperature_c=30.0,
            relative_humidity=50.0,
            wind_speed=1.5,
            mrt_c=None
        )
        assert result.status == CalculationStatus.ESTIMATED
        assert result.value is not None

    # 11. MRT calculation/estimation
    def test_mrt_calculation_and_estimation(self):
        # Case A: With shortwave radiation -> ESTIMATED (Sol-Air shortwave)
        mrt_est = MRTCalculator.calculate(
            temperature_c=30.0,
            shortwave_radiation=800.0,
            wind_speed=2.0
        )
        assert mrt_est.status == CalculationStatus.ESTIMATED
        assert mrt_est.value > 30.0  # Solar radiation increases MRT above air temp

        # Case B: Without radiation -> Fallback air temp
        mrt_fallback = MRTCalculator.calculate(
            temperature_c=30.0,
            shortwave_radiation=None
        )
        assert mrt_fallback.status == CalculationStatus.ESTIMATED
        assert mrt_fallback.value == 30.0

    # 12. Extreme heat conditions
    def test_extreme_heat_conditions(self):
        # 45°C, 50% RH, high solar radiation -> EXTREME stress
        rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {
                "temperature": 45.0,
                "relative_humidity": 50.0,
                "wind_speed": 1.0,
                "shortwave_radiation": 900.0
            },
            "latitude": 28.6139,
            "longitude": 77.2090
        })
        assert rec.overall_classification == ThermalCategory.EXTREME
        assert rec.heat_index.category == ThermalCategory.EXTREME

    # 13. Missing values handling (No fake zeros!)
    def test_missing_values_preservation(self):
        rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {
                "temperature": 30.0,
                "relative_humidity": None,
                "wind_speed": 2.0,
                "shortwave_radiation": None
            },
            "latitude": 28.6139,
            "longitude": 77.2090
        })
        # Relative humidity is missing -> Heat Index and WBGT and UTCI must be UNAVAILABLE, not 0!
        assert rec.heat_index.status == CalculationStatus.UNAVAILABLE
        assert rec.heat_index.value is None
        assert rec.wbgt.status == CalculationStatus.UNAVAILABLE
        assert rec.wbgt.value is None
        assert rec.input_provenance["relative_humidity"] == InputStatus.UNAVAILABLE

    # 14. Unit consistency
    def test_unit_consistency(self):
        rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {
                "temperature": 32.0,
                "relative_humidity": 60.0,
                "wind_speed": 2.5,
                "shortwave_radiation": 500.0
            },
            "latitude": 19.0760,
            "longitude": 72.8777
        })
        assert rec.heat_index.unit == "°C"
        assert rec.wbgt.unit == "°C"
        assert rec.utci.unit == "°C"
        assert rec.mrt.unit == "°C"

    # 15. Thermal classification boundaries
    def test_thermal_classification_boundaries(self):
        # Mild conditions (22°C, 40% RH) -> LOW
        low_rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 22.0, "relative_humidity": 40.0, "wind_speed": 3.0}
        })
        assert low_rec.heat_index.category == ThermalCategory.LOW

        # Warm conditions (30°C, 45% RH) -> MODERATE
        mod_rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 30.0, "relative_humidity": 45.0, "wind_speed": 2.0}
        })
        assert mod_rec.heat_index.category in [ThermalCategory.MODERATE, ThermalCategory.HIGH]

    # 16. Model provenance/status
    def test_model_provenance_status(self):
        rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {
                "temperature": 36.0,
                "relative_humidity": 55.0,
                "wind_speed": 2.0,
                "shortwave_radiation": 650.0
            }
        })
        assert rec.input_provenance["temperature"] == InputStatus.MODEL_DERIVED
        assert rec.input_provenance["relative_humidity"] == InputStatus.MODEL_DERIVED
        assert rec.input_provenance["shortwave_radiation"] == InputStatus.MODEL_DERIVED

    # 17. Point/district metadata preservation
    def test_point_district_metadata_preservation(self):
        valid_time = datetime.now(timezone.utc)
        rec = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 33.0, "relative_humidity": 50.0},
            "forecast_valid_at": valid_time.isoformat(),
            "latitude": 28.6139,
            "longitude": 77.2090,
            "district_id": "07_01",
            "district_name": "New Delhi",
            "state_id": "07",
            "state_name": "Delhi"
        })
        assert rec.district_id == "07_01"
        assert rec.district_name == "New Delhi"
        assert rec.state_id == "07"
        assert rec.state_name == "Delhi"
        assert rec.latitude == 28.6139
        assert rec.longitude == 77.2090

    # 18. Scientific Sanity Checks
    def test_scientific_sanity_checks(self):
        # Scenario A: Moderate temp + low humidity + wind
        scen_a = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 28.0, "relative_humidity": 30.0, "wind_speed": 4.0, "shortwave_radiation": 200.0}
        })
        
        # Scenario B: High temp + high humidity + weak wind
        scen_b = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 38.0, "relative_humidity": 75.0, "wind_speed": 0.5, "shortwave_radiation": 400.0}
        })
        
        # Scenario C: High temp + high solar radiation + low wind
        scen_c = ThermalStressEngine.calculate_from_weather_dict({
            "weather": {"temperature": 42.0, "relative_humidity": 20.0, "wind_speed": 1.0, "shortwave_radiation": 950.0}
        })

        # Sanity 1: Scenario B heat index must be significantly higher than Scenario A
        assert scen_b.heat_index.value > scen_a.heat_index.value + 10.0
        
        # Sanity 2: Scenario C MRT must be significantly higher than Scenario A MRT
        assert scen_c.mrt.value > scen_a.mrt.value + 15.0
        
        # Sanity 3: Scenario B overall classification must be higher than Scenario A
        order = ThermalStressEngine.SEVERITY_ORDER
        assert order[scen_b.overall_classification] > order[scen_a.overall_classification]
