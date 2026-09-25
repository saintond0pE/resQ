"""
Deterministic Demo Data Provider for resQ Heatwave Early Warning System.

Provides high-quality, scientifically consistent demo data representing key Indian
districts across all 5 risk bands (LOW, MODERATE, HIGH, VERY_HIGH, EXTREME).

Used for prototype UI demonstrations, offline testing, and fallback when live weather
API data is unavailable.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

# Constants for exact risk bands
# LOW: 0-24, MODERATE: 25-49, HIGH: 50-69, VERY_HIGH: 70-84, EXTREME: 85-100

def get_demo_timestamp_now() -> datetime:
    """Return the current reference timestamp in UTC."""
    return datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)


def get_demo_districts() -> List[Dict[str, Any]]:
    """
    Return district summaries exposing RESQ_SCORE, risk band, confidence,
    alert priority, and peak risk info for map rendering.
    """
    now = get_demo_timestamp_now()
    
    return [
        {
            "district_id": "07_001",
            "district_name": "Delhi",
            "state_id": "07",
            "state_name": "Delhi",
            "latitude": 28.6139,
            "longitude": 77.2090,
            "resq_score": 78.5,
            "risk_level": "VERY_HIGH",
            "confidence": "HIGH",
            "current_status": "Severe Heatwave Conditions Detected",
            "peak_risk_score": 83.2,
            "peak_valid_at": (now + timedelta(hours=4)).isoformat(),
            "time_to_peak_hours": 4.0,
            "alert_level": "WARNING",
            "alert_priority": "HIGH",
        },
        {
            "district_id": "27_505",
            "district_name": "Nagpur",
            "state_id": "27",
            "state_name": "Maharashtra",
            "latitude": 21.1458,
            "longitude": 79.0882,
            "resq_score": 91.0,
            "risk_level": "EXTREME",
            "confidence": "HIGH",
            "current_status": "Critical Extreme Heatwave Emergency",
            "peak_risk_score": 95.5,
            "peak_valid_at": (now + timedelta(hours=2)).isoformat(),
            "time_to_peak_hours": 2.0,
            "alert_level": "SEVERE_WARNING",
            "alert_priority": "CRITICAL",
        },
        {
            "district_id": "27_518",
            "district_name": "Mumbai",
            "state_id": "27",
            "state_name": "Maharashtra",
            "latitude": 19.0760,
            "longitude": 72.8777,
            "resq_score": 62.0,
            "risk_level": "HIGH",
            "confidence": "HIGH",
            "current_status": "High Humidity & Moderate Thermal Hazard",
            "peak_risk_score": 67.5,
            "peak_valid_at": (now + timedelta(hours=14)).isoformat(),
            "time_to_peak_hours": 14.0,
            "alert_level": "WATCH",
            "alert_priority": "MEDIUM",
        },
        {
            "district_id": "29_572",
            "district_name": "Bengaluru Urban",
            "state_id": "29",
            "state_name": "Karnataka",
            "latitude": 12.9716,
            "longitude": 77.5946,
            "resq_score": 38.0,
            "risk_level": "MODERATE",
            "confidence": "HIGH",
            "current_status": "Moderate Summer Warmth",
            "peak_risk_score": 42.0,
            "peak_valid_at": (now + timedelta(hours=26)).isoformat(),
            "time_to_peak_hours": 26.0,
            "alert_level": "ADVISORY",
            "alert_priority": "LOW",
        },
        {
            "district_id": "02_011",
            "district_name": "Shimla",
            "state_id": "02",
            "state_name": "Himachal Pradesh",
            "latitude": 31.1048,
            "longitude": 77.1734,
            "resq_score": 18.5,
            "risk_level": "LOW",
            "confidence": "HIGH",
            "current_status": "Normal Mild Mountain Weather",
            "peak_risk_score": 22.0,
            "peak_valid_at": (now + timedelta(hours=28)).isoformat(),
            "time_to_peak_hours": 28.0,
            "alert_level": "NONE",
            "alert_priority": "LOW",
        },
    ]


def get_demo_district_detail(district_id: str) -> Optional[Dict[str, Any]]:
    """Return comprehensive intelligence panel data for a single district."""
    summaries = {d["district_id"]: d for d in get_demo_districts()}
    if district_id not in summaries:
        return None

    now = get_demo_timestamp_now()

    details = {
        "07_001": {
            "identity": {
                "district_id": "07_001",
                "district_name": "Delhi",
                "state_id": "07",
                "state_name": "Delhi",
                "latitude": 28.6139,
                "longitude": 77.2090,
            },
            "risk": {
                "resq_score": 78.5,
                "risk_level": "VERY_HIGH",
                "confidence": "HIGH",
                "priority": "HIGH",
            },
            "thermal": {
                "temperature": 43.5,
                "relative_humidity": 52.0,
                "wind_speed": 2.5,
                "apparent_temperature": 47.8,
                "heat_index": 46.2,
                "wbgt": 32.1,
                "utci": 42.5,
                "mrt": 54.0,
            },
            "temporal": {
                "peak_risk": 83.2,
                "peak_valid_at": (now + timedelta(hours=4)).isoformat(),
                "time_to_peak_hours": 4.0,
                "dangerous_window": "11:00 UTC - 17:00 UTC",
                "persistence": "EXTENDED",
                "escalation_trend": "RAPID_ESCALATION",
                "nighttime_recovery": "POOR_RECOVERY",
                "nighttime_min_temp": 27.2,
            },
            "historical": {
                "anomaly": "+4.8°C",
                "baseline_mean": 38.7,
                "historical_extreme": 46.0,
                "classification": "STRONGLY_ABOVE_NORMAL",
                "historical_note": "Temperature exceeds 95th percentile for mid-May.",
            },
            "explainability": {
                "primary_drivers": ["Extreme Air Temperature", "High Shortwave Radiation"],
                "secondary_drivers": ["Low Wind Speed (2.5 m/s)", "Nighttime Heat Trapping"],
                "contextual_notes": "Urban heat island effect combined with stagnant air mass.",
            },
            "action": {
                "citizen_recommendations": [
                    "Avoid direct sun exposure between 11:00 AM and 4:00 PM.",
                    "Drink water regularly even if not feeling thirsty.",
                    "Keep indoors cool with shaded windows.",
                ],
                "authority_recommendations": [
                    "Open public cooling shelters and hydration stations.",
                    "Adjust outdoor work hours for municipal labourers.",
                    "Ensure backup power supply for hospital cooling systems.",
                ],
                "health_recommendations": [
                    "Prepare heat-stroke isolation beds at district hospitals.",
                    "Deploy mobile emergency medical teams in high-density areas.",
                ],
            },
            "alert": {
                "alert_level": "WARNING",
                "alert_status": "ACTIVE",
                "priority": "HIGH",
                "reason": "Rapid escalation to VERY_HIGH risk with poor nighttime thermal recovery.",
            },
        },
        "27_505": {
            "identity": {
                "district_id": "27_505",
                "district_name": "Nagpur",
                "state_id": "27",
                "state_name": "Maharashtra",
                "latitude": 21.1458,
                "longitude": 79.0882,
            },
            "risk": {
                "resq_score": 91.0,
                "risk_level": "EXTREME",
                "confidence": "HIGH",
                "priority": "CRITICAL",
            },
            "thermal": {
                "temperature": 46.2,
                "relative_humidity": 38.0,
                "wind_speed": 1.8,
                "apparent_temperature": 50.1,
                "heat_index": 49.5,
                "wbgt": 34.2,
                "utci": 46.0,
                "mrt": 58.0,
            },
            "temporal": {
                "peak_risk": 95.5,
                "peak_valid_at": (now + timedelta(hours=2)).isoformat(),
                "time_to_peak_hours": 2.0,
                "dangerous_window": "09:00 UTC - 19:00 UTC",
                "persistence": "MULTI_DAY",
                "escalation_trend": "SEVERE_ESCALATION",
                "nighttime_recovery": "SEVERE_RECOVERY_FAILURE",
                "nighttime_min_temp": 29.5,
            },
            "historical": {
                "anomaly": "+6.2°C",
                "baseline_mean": 40.0,
                "historical_extreme": 45.8,
                "classification": "STRONGLY_ABOVE_NORMAL",
                "historical_note": "Exceeds all-time historical high recorded in baseline store.",
            },
            "explainability": {
                "primary_drivers": ["Record High Air Temperature (46.2°C)", "Severe Nighttime Heat Trap (29.5°C)"],
                "secondary_drivers": ["Near Zero Wind Dispersion", "Prolonged Multi-Day Duration"],
                "contextual_notes": "Vidarbha regional heat wave peak with high human exposure.",
            },
            "action": {
                "citizen_recommendations": [
                    "CRITICAL: Remain indoors in shade/cooling. Do NOT attempt outdoor physical labor.",
                    "Apply wet towels to head and neck if overheating.",
                    "Seek immediate medical help if showing signs of heat stroke (dizziness, confusion, cessation of sweating).",
                ],
                "authority_recommendations": [
                    "Declare mandatory public health heat emergency.",
                    "Order complete pause on outdoor construction and farming activities between 10:00 AM and 5:00 PM.",
                    "Deploy water tankers to vulnerable informal settlements.",
                ],
                "health_recommendations": [
                    "Activate red alert in all emergency care units.",
                    "Stock IV fluids, oral rehydration salts (ORS), and ice packs at primary health centres.",
                ],
            },
            "alert": {
                "alert_level": "SEVERE_WARNING",
                "alert_status": "ESCALATED",
                "priority": "CRITICAL",
                "reason": "Extreme heat risk score (>90) with severe nighttime recovery failure.",
            },
        },
        "27_518": {
            "identity": {
                "district_id": "27_518",
                "district_name": "Mumbai",
                "state_id": "27",
                "state_name": "Maharashtra",
                "latitude": 19.0760,
                "longitude": 72.8777,
            },
            "risk": {
                "resq_score": 62.0,
                "risk_level": "HIGH",
                "confidence": "HIGH",
                "priority": "MEDIUM",
            },
            "thermal": {
                "temperature": 35.5,
                "relative_humidity": 78.0,
                "wind_speed": 4.2,
                "apparent_temperature": 42.0,
                "heat_index": 41.5,
                "wbgt": 29.8,
                "utci": 37.2,
                "mrt": 45.0,
            },
            "temporal": {
                "peak_risk": 67.5,
                "peak_valid_at": (now + timedelta(hours=14)).isoformat(),
                "time_to_peak_hours": 14.0,
                "dangerous_window": "12:00 UTC - 16:00 UTC",
                "persistence": "SHORT_DURATION",
                "escalation_trend": "GRADUAL_ESCALATION",
                "nighttime_recovery": "LIMITED_RECOVERY",
                "nighttime_min_temp": 24.8,
            },
            "historical": {
                "anomaly": "+2.5°C",
                "baseline_mean": 33.0,
                "historical_extreme": 38.5,
                "classification": "ABOVE_NORMAL",
                "historical_note": "High humidity pushing apparent temperature into dangerous band.",
            },
            "explainability": {
                "primary_drivers": ["Extreme Relative Humidity (78%)", "High Apparent Heat Index"],
                "secondary_drivers": ["Coastal Sea Breeze Mitigation"],
                "contextual_notes": "High moisture content reduces sweat evaporation efficiency.",
            },
            "action": {
                "citizen_recommendations": [
                    "Stay hydrated with ORS/water; high humidity increases fluid loss.",
                    "Wear lightweight, loose cotton clothing.",
                ],
                "authority_recommendations": [
                    "Issue coastal heat stress warnings for commuters and outdoor workers.",
                    "Ensure adequate drinking water availability at railway/bus terminals.",
                ],
                "health_recommendations": [
                    "Monitor heat exhaustion cases in outpatient clinics.",
                ],
            },
            "alert": {
                "alert_level": "WATCH",
                "alert_status": "ACTIVE",
                "priority": "MEDIUM",
                "reason": "High humidity driving thermal stress score above 60.",
            },
        },
        "29_572": {
            "identity": {
                "district_id": "29_572",
                "district_name": "Bengaluru Urban",
                "state_id": "29",
                "state_name": "Karnataka",
                "latitude": 12.9716,
                "longitude": 77.5946,
            },
            "risk": {
                "resq_score": 38.0,
                "risk_level": "MODERATE",
                "confidence": "HIGH",
                "priority": "LOW",
            },
            "thermal": {
                "temperature": 32.8,
                "relative_humidity": 45.0,
                "wind_speed": 3.8,
                "apparent_temperature": 34.0,
                "heat_index": 33.5,
                "wbgt": 24.2,
                "utci": 30.5,
                "mrt": 38.0,
            },
            "temporal": {
                "peak_risk": 42.0,
                "peak_valid_at": (now + timedelta(hours=26)).isoformat(),
                "time_to_peak_hours": 26.0,
                "dangerous_window": "None",
                "persistence": "ISOLATED",
                "escalation_trend": "NONE",
                "nighttime_recovery": "ADEQUATE_RECOVERY",
                "nighttime_min_temp": 20.5,
            },
            "historical": {
                "anomaly": "+0.8°C",
                "baseline_mean": 32.0,
                "historical_extreme": 37.0,
                "classification": "NEAR_NORMAL",
                "historical_note": "Normal summer temperatures for Deccan plateau elevation.",
            },
            "explainability": {
                "primary_drivers": ["Moderate Air Temperature"],
                "secondary_drivers": ["Good Nighttime Thermal Discharge"],
                "contextual_notes": "Deccan altitude provides comfortable nighttime cooling.",
            },
            "action": {
                "citizen_recommendations": [
                    "Standard summer fluid intake recommended.",
                ],
                "authority_recommendations": [
                    "Routine public monitoring.",
                ],
                "health_recommendations": [
                    "Standard operational preparedness.",
                ],
            },
            "alert": {
                "alert_level": "ADVISORY",
                "alert_status": "ACTIVE",
                "priority": "LOW",
                "reason": "Moderate heat risk within expected summer limits.",
            },
        },
        "02_011": {
            "identity": {
                "district_id": "02_011",
                "district_name": "Shimla",
                "state_id": "02",
                "state_name": "Himachal Pradesh",
                "latitude": 31.1048,
                "longitude": 77.1734,
            },
            "risk": {
                "resq_score": 18.5,
                "risk_level": "LOW",
                "confidence": "HIGH",
                "priority": "LOW",
            },
            "thermal": {
                "temperature": 22.4,
                "relative_humidity": 40.0,
                "wind_speed": 4.5,
                "apparent_temperature": 21.8,
                "heat_index": 22.0,
                "wbgt": 17.5,
                "utci": 21.0,
                "mrt": 25.0,
            },
            "temporal": {
                "peak_risk": 22.0,
                "peak_valid_at": (now + timedelta(hours=28)).isoformat(),
                "time_to_peak_hours": 28.0,
                "dangerous_window": "None",
                "persistence": "NONE",
                "escalation_trend": "NONE",
                "nighttime_recovery": "ADEQUATE_RECOVERY",
                "nighttime_min_temp": 14.0,
            },
            "historical": {
                "anomaly": "-0.5°C",
                "baseline_mean": 22.9,
                "historical_extreme": 28.0,
                "classification": "NEAR_NORMAL",
                "historical_note": "Cool mountain conditions.",
            },
            "explainability": {
                "primary_drivers": ["Mountain Elevation Relief"],
                "secondary_drivers": ["Cool Air Mass"],
                "contextual_notes": "High elevation prevents thermal accumulation.",
            },
            "action": {
                "citizen_recommendations": ["No heat precautions necessary."],
                "authority_recommendations": ["Routine monitoring."],
                "health_recommendations": ["No special measures required."],
            },
            "alert": {
                "alert_level": "NONE",
                "alert_status": "RESOLVED",
                "priority": "LOW",
                "reason": "Low risk band (0-24).",
            },
        },
    }

    return details[district_id]


def get_demo_forecast(district_id: str) -> Optional[Dict[str, Any]]:
    """Generate a deterministic 120-hour forecast time series for a district."""
    summaries = {d["district_id"]: d for d in get_demo_districts()}
    if district_id not in summaries:
        return None

    base_summary = summaries[district_id]
    base_resq = base_summary["resq_score"]
    now = get_demo_timestamp_now()

    forecast_points = []

    for h in range(120):
        valid_at = now + timedelta(hours=h)
        # Diurnal temperature cycle
        diurnal_factor = 0.5 * (1.0 + math.sin((h - 6) * (2 * math.pi / 24)))
        
        temp_delta = diurnal_factor * 8.0 - 3.0
        resq_delta = diurnal_factor * 12.0 - 4.0

        current_resq = max(0.0, min(100.0, round(base_resq + resq_delta, 1)))
        
        # Map score to band
        if current_resq >= 85.0:
            risk_class = "EXTREME"
        elif current_resq >= 70.0:
            risk_class = "VERY_HIGH"
        elif current_resq >= 50.0:
            risk_class = "HIGH"
        elif current_resq >= 25.0:
            risk_class = "MODERATE"
        else:
            risk_class = "LOW"

        base_temp = 22.0 if base_resq < 25 else (32.0 if base_resq < 50 else (36.0 if base_resq < 70 else 42.0))
        temp = round(base_temp + temp_delta, 1)

        forecast_points.append({
            "valid_time": valid_at.isoformat(),
            "forecast_valid_at": valid_at.isoformat(),
            "retrieved_at": now.isoformat(),
            "lineage_type": "RETRIEVAL",
            "temperature": temp,
            "relative_humidity": 45.0,
            "wind_speed": 3.0,
            "apparent_temperature": round(temp + 3.2, 1),
            "utci": round(temp - 1.5, 1),
            "wbgt": round(temp * 0.72, 1),
            "heat_index": round(temp + 2.5, 1),
            "resq_score": current_resq,
            "risk_class": risk_class,
            "confidence": "HIGH",
        })

    return {
        "district_id": district_id,
        "district_name": base_summary["district_name"],
        "state_name": base_summary["state_name"],
        "total_points": len(forecast_points),
        "forecast_hours": 120,
        "retrieved_at": now.isoformat(),
        "sequence": forecast_points,
    }


def get_demo_alerts() -> List[Dict[str, Any]]:
    """Return active structured operational alerts matching AlertEngine output format."""
    now = get_demo_timestamp_now()

    return [
        {
            "alert_id": "ALT-NAGPUR-EXTREME",
            "district_id": "27_505",
            "district_name": "Nagpur",
            "state_id": "27",
            "state_name": "Maharashtra",
            "alert_level": "SEVERE_WARNING",
            "priority": "CRITICAL",
            "status": "ESCALATED",
            "reason": "Extreme heat risk score (91.0/100) with multi-day persistence and severe nighttime heat trapping.",
            "triggers": [
                {"type": "ABSOLUTE_HEAT_RISK", "detail": "RESQ score 91.0 in EXTREME band"},
                {"type": "PERSISTENCE", "detail": "18 consecutive hours of dangerous UTCI/WBGT"},
                {"type": "POOR_NIGHTTIME_RECOVERY", "detail": "Nighttime temperature remains above 29.5°C"},
            ],
            "primary_drivers": ["Record High Air Temperature (46.2°C)", "Nighttime Heat Trap"],
            "valid_from": now.isoformat(),
            "valid_until": (now + timedelta(hours=36)).isoformat(),
            "confidence": "HIGH",
            "recommended_actions": [
                "Mandatory workplace shutdown during peak hours (10:00 - 17:00).",
                "Deploy emergency water tankers to unserved areas.",
                "Prepare district hospitals for heatstroke surge.",
            ],
        },
        {
            "alert_id": "ALT-DELHI-WARNING",
            "district_id": "07_001",
            "district_name": "Delhi",
            "state_id": "07",
            "state_name": "Delhi",
            "alert_level": "WARNING",
            "priority": "HIGH",
            "status": "ACTIVE",
            "reason": "Rapid escalation to VERY_HIGH risk band (78.5/100) within 4 hours.",
            "triggers": [
                {"type": "RAPID_ESCALATION", "detail": "Score jumped by +14 points in 6 hours"},
                {"type": "HISTORICAL_ABNORMALITY", "detail": "+4.8°C above May baseline"},
            ],
            "primary_drivers": ["High Solar Radiation", "Stagnant Air Dispersion"],
            "valid_from": now.isoformat(),
            "valid_until": (now + timedelta(hours=24)).isoformat(),
            "confidence": "HIGH",
            "recommended_actions": [
                "Open municipal cooling centers and shaded rest stops.",
                "Advise citizens to avoid direct sun exposure 11:00 - 16:00.",
            ],
        },
        {
            "alert_id": "ALT-MUMBAI-WATCH",
            "district_id": "27_518",
            "district_name": "Mumbai",
            "state_id": "27",
            "state_name": "Maharashtra",
            "alert_level": "WATCH",
            "priority": "MEDIUM",
            "status": "ACTIVE",
            "reason": "High relative humidity (78%) elevating apparent heat index.",
            "triggers": [
                {"type": "REINFORCING_SIGNALS", "detail": "High relative humidity amplifying apparent temperature"},
            ],
            "primary_drivers": ["Extreme Humidity", "High Apparent Heat Index"],
            "valid_from": now.isoformat(),
            "valid_until": (now + timedelta(hours=24)).isoformat(),
            "confidence": "HIGH",
            "recommended_actions": [
                "Issue coastal heat stress warnings for commuters.",
                "Ensure hydration points at major transport hubs.",
            ],
        },
    ]


def get_demo_dashboard_summary() -> Dict[str, Any]:
    """Return state/national dashboard high-level overview."""
    districts = get_demo_districts()
    alerts = get_demo_alerts()
    now = get_demo_timestamp_now()

    counts = {
        "LOW": sum(1 for d in districts if d["risk_level"] == "LOW"),
        "MODERATE": sum(1 for d in districts if d["risk_level"] == "MODERATE"),
        "HIGH": sum(1 for d in districts if d["risk_level"] == "HIGH"),
        "VERY_HIGH": sum(1 for d in districts if d["risk_level"] == "VERY_HIGH"),
        "EXTREME": sum(1 for d in districts if d["risk_level"] == "EXTREME"),
    }

    hotspots = sorted(districts, key=lambda d: d["resq_score"], reverse=True)[:3]

    return {
        "system_status": "OPERATIONAL",
        "demo_mode": True,
        "updated_at": now.isoformat(),
        "total_districts_monitored": len(districts),
        "analyzed_districts_count": len(districts),
        "risk_distribution": counts,
        "active_alert_counts": {
            "CRITICAL": sum(1 for a in alerts if a["priority"] == "CRITICAL"),
            "HIGH": sum(1 for a in alerts if a["priority"] == "HIGH"),
            "MEDIUM": sum(1 for a in alerts if a["priority"] == "MEDIUM"),
            "LOW": sum(1 for a in alerts if a["priority"] == "LOW"),
        },
        "top_hotspots": hotspots,
        "freshness": "FRESH",
    }
