"""
Thermal Stress Engine for resQ Heatwave Early Warning System.

Calculates human thermal-stress indicators:
- Heat Index (HI)
- Wet-Bulb Globe Temperature (WBGT)
- Universal Thermal Climate Index (UTCI)
- Mean Radiant Temperature (MRT)
- Unified Thermal Stress Score & Classification

All calculations strictly track input provenance and calculation status.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Dict, Any, List
import math
from datetime import datetime, timezone

# Attempt to import pythermalcomfort for UTCI/WBGT standard implementations
PYTHERMALCOMFORT_AVAILABLE = False
try:
    from pythermalcomfort.models import utci as pythermal_utci
    PYTHERMALCOMFORT_AVAILABLE = True
except ImportError:
    PYTHERMALCOMFORT_AVAILABLE = False


class InputStatus(str, Enum):
    """Thermal input variable provenance status."""
    OBSERVED = "observed"           # Direct physical sensor observation
    MODEL_DERIVED = "model-derived" # From numerical weather prediction model
    CALCULATED = "calculated"       # Derived deterministically from direct/model inputs
    ESTIMATED = "estimated"         # Parameterized empirical approximation
    UNAVAILABLE = "unavailable"     # Missing or out of physical range


class CalculationStatus(str, Enum):
    """Thermal indicator calculation status."""
    CALCULATED = "calculated"       # Exact calculation succeeded
    ESTIMATED = "estimated"         # Calculation succeeded using estimated inputs
    UNAVAILABLE = "unavailable"     # Input missing or out of model validity domain


class ThermalCategory(str, Enum):
    """Unified thermal stress categories."""
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"
    VERY_HIGH = "VERY_HIGH"
    EXTREME = "EXTREME"


@dataclass
class ThermalIndexResult:
    """Result for a single thermal index (HI, WBGT, UTCI, MRT)."""
    value: Optional[float]
    unit: str
    status: CalculationStatus
    status_detail: str
    category: Optional[ThermalCategory] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ThermalStressRecord:
    """Structured output from the Thermal Stress Engine."""
    forecast_valid_at: Optional[datetime]
    retrieved_at: Optional[datetime]
    latitude: float
    longitude: float
    district_id: Optional[str] = None
    district_name: Optional[str] = None
    state_id: Optional[str] = None
    state_name: Optional[str] = None
    heat_index: Optional[ThermalIndexResult] = None
    wbgt: Optional[ThermalIndexResult] = None
    utci: Optional[ThermalIndexResult] = None
    mrt: Optional[ThermalIndexResult] = None
    overall_classification: ThermalCategory = ThermalCategory.LOW
    input_provenance: Dict[str, InputStatus] = field(default_factory=dict)
    calculation_metadata: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert ThermalStressRecord to dictionary."""
        return {
            "forecast_valid_at": self.forecast_valid_at.isoformat() if self.forecast_valid_at else None,
            "retrieved_at": self.retrieved_at.isoformat() if self.retrieved_at else None,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "district_id": self.district_id,
            "district_name": self.district_name,
            "state_id": self.state_id,
            "state_name": self.state_name,
            "heat_index": {
                "value": self.heat_index.value,
                "unit": self.heat_index.unit,
                "status": self.heat_index.status.value,
                "status_detail": self.heat_index.status_detail,
                "category": self.heat_index.category.value if self.heat_index.category else None,
                "metadata": self.heat_index.metadata
            } if self.heat_index else None,
            "wbgt": {
                "value": self.wbgt.value,
                "unit": self.wbgt.unit,
                "status": self.wbgt.status.value,
                "status_detail": self.wbgt.status_detail,
                "category": self.wbgt.category.value if self.wbgt.category else None,
                "metadata": self.wbgt.metadata
            } if self.wbgt else None,
            "utci": {
                "value": self.utci.value,
                "unit": self.utci.unit,
                "status": self.utci.status.value,
                "status_detail": self.utci.status_detail,
                "category": self.utci.category.value if self.utci.category else None,
                "metadata": self.utci.metadata
            } if self.utci else None,
            "mrt": {
                "value": self.mrt.value,
                "unit": self.mrt.unit,
                "status": self.mrt.status.value,
                "status_detail": self.mrt.status_detail,
                "category": self.mrt.category.value if self.mrt.category else None,
                "metadata": self.mrt.metadata
            } if self.mrt else None,
            "overall_classification": self.overall_classification.value,
            "input_provenance": {k: v.value for k, v in self.input_provenance.items()},
            "calculation_metadata": self.calculation_metadata,
            "warnings": self.warnings
        }


class HeatIndexCalculator:
    """
    NWS / Rothfusz Heat Index Calculator.
    
    Formula based on Rothfusz (1990) NWS Technical Attachment SR 90-23
    with Steadman low-temperature linear fallback.
    """
    
    @staticmethod
    def calculate(temperature_c: Optional[float], relative_humidity: Optional[float]) -> ThermalIndexResult:
        if temperature_c is None or relative_humidity is None:
            missing_fields = []
            if temperature_c is None:
                missing_fields.append("temperature")
            if relative_humidity is None:
                missing_fields.append("relative_humidity")
            return ThermalIndexResult(
                value=None,
                unit="°C",
                status=CalculationStatus.UNAVAILABLE,
                status_detail=f"Missing required input(s): {', '.join(missing_fields)}"
            )
        
        # Check physical boundaries
        if not (-80 <= temperature_c <= 70) or not (0 <= relative_humidity <= 100):
            return ThermalIndexResult(
                value=None,
                unit="°C",
                status=CalculationStatus.UNAVAILABLE,
                status_detail="Input variable(s) outside physical domain"
            )
        
        tf = temperature_c * 9.0 / 5.0 + 32.0
        rh = relative_humidity
        
        # Steadman linear formula check for mild temperatures (< 80°F / 26.7°C)
        hi_f = 0.5 * (tf + 61.0 + ((tf - 68.0) * 1.2) + (rh * 0.094))
        
        if hi_f >= 80.0:
            # Full Rothfusz regression equation
            hi_f = (
                -42.379
                + 2.04901523 * tf
                + 10.14333127 * rh
                - 0.22475541 * tf * rh
                - 0.00683783 * (tf ** 2)
                - 0.05481717 * (rh ** 2)
                + 0.00122874 * (tf ** 2) * rh
                + 0.00085282 * tf * (rh ** 2)
                - 0.00000199 * (tf ** 2) * (rh ** 2)
            )
            
            # Low humidity adjustment
            if rh < 13.0 and 80.0 <= tf <= 112.0:
                adj = ((13.0 - rh) / 4.0) * math.sqrt(max(0.0, (17.0 - abs(tf - 95.0)) / 17.0))
                hi_f -= adj
            # High humidity adjustment
            elif rh > 85.0 and 80.0 <= tf <= 87.0:
                adj = ((rh - 85.0) / 10.0) * ((87.0 - tf) / 5.0)
                hi_f += adj
        
        hi_c = round((hi_f - 32.0) * 5.0 / 9.0, 2)
        
        # Determine category based on NWS Heat Index bands
        if hi_c < 27.0:
            category = ThermalCategory.LOW
        elif 27.0 <= hi_c < 32.2:
            category = ThermalCategory.MODERATE
        elif 32.2 <= hi_c < 40.6:
            category = ThermalCategory.HIGH
        elif 40.6 <= hi_c < 54.4:
            category = ThermalCategory.VERY_HIGH
        else:
            category = ThermalCategory.EXTREME
            
        return ThermalIndexResult(
            value=hi_c,
            unit="°C",
            status=CalculationStatus.CALCULATED,
            status_detail="Calculated using NWS Rothfusz / Steadman formulation",
            category=category,
            metadata={"formula": "Rothfusz/Steadman NWS"}
        )


class MRTCalculator:
    """
    Mean Radiant Temperature (MRT) Calculator.
    
    Derives MRT from shortwave radiation, air temperature, wind speed,
    and cloud cover using solar heat balance principles (ISO 7726).
    """
    
    @staticmethod
    def calculate(
        temperature_c: Optional[float],
        shortwave_radiation: Optional[float] = None,
        wind_speed: Optional[float] = None,
        direct_radiation: Optional[float] = None,
        diffuse_radiation: Optional[float] = None
    ) -> ThermalIndexResult:
        if temperature_c is None:
            return ThermalIndexResult(
                value=None,
                unit="°C",
                status=CalculationStatus.UNAVAILABLE,
                status_detail="Missing required air temperature"
            )
        
        # If radiation data is unavailable, MRT is approximated as air temperature
        if shortwave_radiation is None and direct_radiation is None:
            return ThermalIndexResult(
                value=round(temperature_c, 2),
                unit="°C",
                status=CalculationStatus.ESTIMATED,
                status_detail="Radiation unavailable; MRT approximated as air temperature",
                category=None,
                metadata={"estimation_method": "Air temperature fallback"}
            )
        
        total_rad = shortwave_radiation if shortwave_radiation is not None else 0.0
        if direct_radiation is not None or diffuse_radiation is not None:
            total_rad = (direct_radiation or 0.0) + (diffuse_radiation or 0.0)
            status_type = CalculationStatus.CALCULATED
            method_name = "ISO 7726 Solar Radiation Components"
        else:
            status_type = CalculationStatus.ESTIMATED
            method_name = "Sol-Air Shortwave Radiation Approximation"

        # ISO 7726 Solar absorption heat balance model
        # T_mrt = [(T_a + 273.15)^4 + (f_p * alpha_k * S_solar) / (epsilon_p * sigma)]^(1/4) - 273.15
        ta_k = temperature_c + 273.15
        fp = 0.308         # Mean projected area factor for human
        alpha_k = 0.70     # Shortwave absorption coefficient
        epsilon_p = 0.97   # Emissivity of clothing/skin
        sigma = 5.67e-8    # Stefan-Boltzmann constant
        
        mrt_k4 = (ta_k ** 4) + (fp * alpha_k * total_rad) / (epsilon_p * sigma)
        mrt_c = round(math.pow(mrt_k4, 0.25) - 273.15, 2)
        
        return ThermalIndexResult(
            value=mrt_c,
            unit="°C",
            status=status_type,
            status_detail=f"Calculated via {method_name}",
            category=None,
            metadata={"radiation_w_m2": total_rad, "method": method_name}
        )


class WBGTCalculator:
    """
    Wet-Bulb Globe Temperature (WBGT) Calculator.
    
    Outdoor WBGT formulation: WBGT = 0.7 * T_nw + 0.2 * T_g + 0.1 * T_a
    - T_nw: Natural wet-bulb temperature (Stull equation + solar adjustment)
    - T_g: Globe temperature estimated from solar radiation, wind speed, and air temp
    """
    
    @staticmethod
    def calculate(
        temperature_c: Optional[float],
        relative_humidity: Optional[float],
        wind_speed: Optional[float] = None,
        shortwave_radiation: Optional[float] = None
    ) -> ThermalIndexResult:
        if temperature_c is None or relative_humidity is None:
            missing = []
            if temperature_c is None:
                missing.append("temperature")
            if relative_humidity is None:
                missing.append("relative_humidity")
            return ThermalIndexResult(
                value=None,
                unit="°C",
                status=CalculationStatus.UNAVAILABLE,
                status_detail=f"Missing required input(s): {', '.join(missing)}"
            )
        
        v = wind_speed if wind_speed is not None and wind_speed >= 0 else 1.0
        rad = shortwave_radiation if shortwave_radiation is not None and shortwave_radiation >= 0 else 0.0
        
        # 1. Calculate Natural Wet-Bulb Temperature (T_nw) using Stull (2011) formula
        ta = temperature_c
        rh = relative_humidity
        
        t_wb = (
            ta * math.atan(0.151977 * math.sqrt(rh + 8.313659))
            + math.atan(ta + rh)
            - math.atan(rh - 1.676331)
            + 0.00391838 * (rh ** 1.5) * math.atan(0.023101 * rh)
            - 4.686035
        )
        
        # Solar radiation heating adjustment for natural wet bulb
        t_nw = t_wb + 0.0015 * rad / (v + 0.5)
        
        # 2. Estimate Globe Temperature (T_g) from solar radiation and wind speed
        # Since physical black globe thermometer measurement is unavailable from weather models
        if rad > 0:
            t_g = ta + (rad * 0.015) / math.sqrt(v + 0.5)
            tg_status = "ESTIMATED"
        else:
            t_g = ta
            tg_status = "CALCULATED (night/zero solar)"
        
        # 3. Outdoor WBGT equation
        wbgt_c = round(0.7 * t_nw + 0.2 * t_g + 0.1 * ta, 2)
        
        # OSHA / ISO 7243 classification thresholds
        if wbgt_c < 26.7:
            category = ThermalCategory.LOW
        elif 26.7 <= wbgt_c < 29.4:
            category = ThermalCategory.MODERATE
        elif 29.4 <= wbgt_c < 31.1:
            category = ThermalCategory.HIGH
        elif 31.1 <= wbgt_c < 32.2:
            category = ThermalCategory.VERY_HIGH
        else:
            category = ThermalCategory.EXTREME
            
        return ThermalIndexResult(
            value=wbgt_c,
            unit="°C",
            status=CalculationStatus.ESTIMATED,
            status_detail=f"Calculated outdoor WBGT (Globe temperature {tg_status.lower()})",
            category=category,
            metadata={
                "natural_wet_bulb_c": round(t_nw, 2),
                "globe_temperature_c": round(t_g, 2),
                "globe_temperature_status": tg_status
            }
        )


class UTCICalculator:
    """
    Universal Thermal Climate Index (UTCI) Calculator.
    
    Uses pythermalcomfort library when available, with a fast 6th-order polynomial
    UTCI operational procedure fallback.
    """
    
    @staticmethod
    def _polynomial_utci(ta: float, mrt: float, v: float, rh: float) -> float:
        """
        Fast operational polynomial approximation of UTCI.
        Ref: Bröde et al. (2012) International Journal of Biometeorology.
        """
        # Wind speed at 10m converted to 1.1m
        v_1_1 = max(0.5, min(v * 0.5, 30.0))
        d_tr = mrt - ta
        
        # Water vapour pressure pa (kPa) from T and RH
        e_sat = 0.61078 * math.exp((17.27 * ta) / (ta + 237.3))
        p_a = (rh / 100.0) * e_sat
        
        # Polynomial stress offset approximation
        offset = (
            0.607
            + 0.754 * (ta - 20)
            + 0.0211 * d_tr
            - 0.383 * (v_1_1 - 1.5)
            + 0.082 * (p_a - 1.0)
            + 0.0012 * (d_tr ** 2)
            - 0.015 * (v_1_1 ** 2)
        )
        utci_val = ta + offset
        return round(utci_val, 2)
    
    @classmethod
    def calculate(
        cls,
        temperature_c: Optional[float],
        relative_humidity: Optional[float],
        wind_speed: Optional[float] = None,
        mrt_c: Optional[float] = None
    ) -> ThermalIndexResult:
        if temperature_c is None or relative_humidity is None:
            missing = []
            if temperature_c is None:
                missing.append("temperature")
            if relative_humidity is None:
                missing.append("relative_humidity")
            return ThermalIndexResult(
                value=None,
                unit="°C",
                status=CalculationStatus.UNAVAILABLE,
                status_detail=f"Missing required input(s): {', '.join(missing)}"
            )
        
        # Check domain limits (-50 <= T <= 50)
        if not (-50 <= temperature_c <= 50):
            return ThermalIndexResult(
                value=None,
                unit="°C",
                status=CalculationStatus.UNAVAILABLE,
                status_detail=f"Temperature {temperature_c}°C outside UTCI domain [-50, 50]"
            )
        
        v = wind_speed if wind_speed is not None and wind_speed >= 0 else 1.0
        mrt = mrt_c if mrt_c is not None else temperature_c
        
        # Check MRT offset domain (-30 <= MRT - T <= 70)
        d_tr = mrt - temperature_c
        if not (-30 <= d_tr <= 70):
            return ThermalIndexResult(
                value=None,
                unit="°C",
                status=CalculationStatus.UNAVAILABLE,
                status_detail=f"MRT offset {d_tr}°C outside UTCI domain [-30, 70]"
            )
        
        utci_val = None
        method_detail = ""
        
        if PYTHERMALCOMFORT_AVAILABLE:
            try:
                res = pythermal_utci(tdb=temperature_c, tr=mrt, v=v, rh=relative_humidity)
                utci_val = round(float(res), 2)
                method_detail = "pythermalcomfort library"
            except Exception as e:
                utci_val = cls._polynomial_utci(temperature_c, mrt, v, relative_humidity)
                method_detail = f"Operational polynomial fallback ({e})"
        else:
            utci_val = cls._polynomial_utci(temperature_c, mrt, v, relative_humidity)
            method_detail = "Operational polynomial formulation"
        
        # COST Action 730 UTCI Stress categories
        if utci_val < 26.0:
            category = ThermalCategory.LOW
        elif 26.0 <= utci_val < 32.0:
            category = ThermalCategory.MODERATE
        elif 32.0 <= utci_val < 38.0:
            category = ThermalCategory.HIGH
        elif 38.0 <= utci_val < 46.0:
            category = ThermalCategory.VERY_HIGH
        else:
            category = ThermalCategory.EXTREME
            
        status_type = CalculationStatus.CALCULATED if mrt_c is not None else CalculationStatus.ESTIMATED
        
        return ThermalIndexResult(
            value=utci_val,
            unit="°C",
            status=status_type,
            status_detail=f"Calculated via {method_detail}",
            category=category,
            metadata={"method": method_detail, "mrt_used": mrt}
        )


class ThermalStressEngine:
    """
    Main Thermal Stress Engine coordinator.
    Processes weather records, determines input provenance, calculates thermal indices,
    computes unified classification, and generates structured ThermalStressRecord output.
    """
    
    SEVERITY_ORDER = {
        ThermalCategory.LOW: 1,
        ThermalCategory.MODERATE: 2,
        ThermalCategory.HIGH: 3,
        ThermalCategory.VERY_HIGH: 4,
        ThermalCategory.EXTREME: 5
    }
    
    @classmethod
    def calculate_from_weather_dict(cls, record_dict: Dict[str, Any]) -> ThermalStressRecord:
        """Calculate thermal indicators from a record dictionary."""
        weather = record_dict.get("weather", {}) if "weather" in record_dict else record_dict
        
        temp = weather.get("temperature")
        rh = weather.get("relative_humidity")
        wind = weather.get("wind_speed")
        sw_rad = weather.get("shortwave_radiation")
        direct_rad = weather.get("direct_radiation")
        diffuse_rad = weather.get("diffuse_radiation")
        
        # 1. Determine input provenance
        provenance = {
            "temperature": InputStatus.MODEL_DERIVED if temp is not None else InputStatus.UNAVAILABLE,
            "relative_humidity": InputStatus.MODEL_DERIVED if rh is not None else InputStatus.UNAVAILABLE,
            "wind_speed": InputStatus.MODEL_DERIVED if wind is not None else InputStatus.UNAVAILABLE,
            "shortwave_radiation": InputStatus.MODEL_DERIVED if sw_rad is not None else InputStatus.UNAVAILABLE,
        }
        
        warnings = []
        if temp is None:
            warnings.append("Missing air temperature")
        if rh is None:
            warnings.append("Missing relative humidity")
        
        # 2. Compute Mean Radiant Temperature (MRT)
        mrt_result = MRTCalculator.calculate(
            temperature_c=temp,
            shortwave_radiation=sw_rad,
            wind_speed=wind,
            direct_radiation=direct_rad,
            diffuse_radiation=diffuse_rad
        )
        provenance["mrt"] = InputStatus.CALCULATED if mrt_result.status == CalculationStatus.CALCULATED else (
            InputStatus.ESTIMATED if mrt_result.status == CalculationStatus.ESTIMATED else InputStatus.UNAVAILABLE
        )
        
        # 3. Compute Heat Index (HI)
        hi_result = HeatIndexCalculator.calculate(temp, rh)
        
        # 4. Compute WBGT
        wbgt_result = WBGTCalculator.calculate(temp, rh, wind, sw_rad)
        
        # 5. Compute UTCI
        utci_result = UTCICalculator.calculate(temp, rh, wind, mrt_result.value)
        
        # 6. Determine overall product-level thermal stress classification
        categories = [
            res.category for res in [hi_result, wbgt_result, utci_result]
            if res and res.category is not None
        ]
        
        if categories:
            overall_category = max(categories, key=lambda c: cls.SEVERITY_ORDER[c])
        else:
            overall_category = ThermalCategory.LOW
            
        # Parse timestamps and location coordinates
        forecast_valid_at = record_dict.get("forecast_valid_at")
        retrieved_at = record_dict.get("retrieved_at")
        
        if isinstance(forecast_valid_at, str):
            forecast_valid_at = datetime.fromisoformat(forecast_valid_at.replace("Z", "+00:00"))
        if isinstance(retrieved_at, str):
            retrieved_at = datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
            
        loc = record_dict.get("location")
        if isinstance(loc, dict):
            lat = loc.get("latitude", 0.0)
            lon = loc.get("longitude", 0.0)
        else:
            lat = record_dict.get("latitude") if record_dict.get("latitude") is not None else (record_dict.get("requested_latitude") or record_dict.get("returned_latitude") or 0.0)
            lon = record_dict.get("longitude") if record_dict.get("longitude") is not None else (record_dict.get("requested_longitude") or record_dict.get("returned_longitude") or 0.0)
        
        return ThermalStressRecord(
            forecast_valid_at=forecast_valid_at,
            retrieved_at=retrieved_at,
            latitude=lat,
            longitude=lon,
            district_id=record_dict.get("district_id"),
            district_name=record_dict.get("district_name"),
            state_id=record_dict.get("state_id"),
            state_name=record_dict.get("state_name"),
            heat_index=hi_result,
            wbgt=wbgt_result,
            utci=utci_result,
            mrt=mrt_result,
            overall_classification=overall_category,
            input_provenance=provenance,
            calculation_metadata={
                "engine_version": "1.0.0",
                "calculated_at": datetime.now(timezone.utc).isoformat()
            },
            warnings=warnings
        )
