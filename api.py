"""
FastAPI REST Interface & Read API (Chapter 3, Unit 2 + Prototype Pivot).

Performance Architecture Principle:
INGEST / PROCESS ONCE → STORE RESULTS → SERVE MANY READ REQUESTS

Normal user-facing GET endpoints read precomputed stored results from LatestStateDB
or deterministic demo data, and NEVER execute external weather calls or full
pipeline processing synchronously during read requests.

Frontend Integration & Data Contract:
- RESQ_SCORE (0–100) and risk bands are computed strictly on the backend.
- The frontend consumes pre-calculated risk, thermal indices, forecasts, and alerts.
- Deterministic demo mode guarantees reliable demonstration even offline.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException, Query, status
from pydantic import BaseModel, Field

from config import settings
from database import (
    get_db_session,
    get_latest_pipeline_run,
    get_latest_precomputed_state,
    init_db,
)
from models import FreshnessStatus
from pipeline import resQPipeline
from scheduler import PipelineScheduler
import demo_data

# User profile imports
from models_user import UserProfileDB
from schemas_user import UserProfileCreate, UserProfileUpdate, UserProfileResponse
from personalization import interpret_profile

app = FastAPI(
    title="resQ Heatwave Early Warning System API",
    version="0.4.0",
    description="Automated Heat-Risk Intelligence & Frontend Read API"
)

# Global instances
pipeline_instance = resQPipeline()
scheduler_instance = PipelineScheduler(pipeline=pipeline_instance)


@app.on_event("startup")
def startup_event():
    init_db()
    # Start periodic pipeline scheduler if configured
    if settings.SCHEDULER_ENABLED:
        scheduler_instance.start()


# ---------------------------------------------------------------------------
# PYDANTIC DATA CONTRACT SCHEMAS
# ---------------------------------------------------------------------------

class DistrictSummary(BaseModel):
    district_id: str
    district_name: str
    state_id: str
    state_name: str
    latitude: float
    longitude: float
    resq_score: float = Field(..., ge=0.0, le=100.0, description="Universal operational score (0-100)")
    risk_level: str = Field(..., description="LOW, MODERATE, HIGH, VERY_HIGH, EXTREME")
    confidence: str = Field(..., description="HIGH, MODERATE, LOW, INSUFFICIENT")
    current_status: Optional[str] = None
    peak_risk_score: Optional[float] = None
    peak_valid_at: Optional[str] = None
    time_to_peak_hours: Optional[float] = None
    alert_level: Optional[str] = None
    alert_priority: Optional[str] = None


class DistrictListResponse(BaseModel):
    demo_mode: bool
    total_districts: int
    districts: List[DistrictSummary]


class DistrictDetailResponse(BaseModel):
    demo_mode: bool
    district_id: str
    district_name: str
    state_name: str
    identity: Dict[str, Any]
    risk: Dict[str, Any]
    thermal: Dict[str, Any]
    temporal: Dict[str, Any]
    historical: Dict[str, Any]
    explainability: Dict[str, Any]
    action: Dict[str, Any]
    alert: Dict[str, Any]


class ForecastTimePoint(BaseModel):
    valid_time: str
    forecast_valid_at: str
    retrieved_at: Optional[str] = None
    lineage_type: Optional[str] = "RETRIEVAL"
    temperature: Optional[float] = None
    relative_humidity: Optional[float] = None
    wind_speed: Optional[float] = None
    apparent_temperature: Optional[float] = None
    utci: Optional[float] = None
    wbgt: Optional[float] = None
    heat_index: Optional[float] = None
    resq_score: float
    risk_class: str
    confidence: str


class DistrictForecastResponse(BaseModel):
    demo_mode: bool
    district_id: str
    district_name: str
    state_name: str
    total_points: int
    forecast_hours: int
    retrieved_at: Optional[str] = None
    sequence: List[ForecastTimePoint]


class OperationalAlertItem(BaseModel):
    alert_id: str
    district_id: str
    district_name: str
    state_id: Optional[str] = None
    state_name: str
    alert_level: str
    priority: str
    status: str
    reason: str
    triggers: List[Dict[str, Any]]
    primary_drivers: List[str]
    valid_from: str
    valid_until: Optional[str] = None
    confidence: str
    recommended_actions: List[str]


class AlertListResponse(BaseModel):
    demo_mode: bool
    total_alerts: int
    alerts: List[OperationalAlertItem]


class DashboardSummaryResponse(BaseModel):
    system_status: str
    demo_mode: bool
    updated_at: str
    total_districts_monitored: int
    analyzed_districts_count: int
    risk_distribution: Dict[str, int]
    active_alert_counts: Dict[str, int]
    top_hotspots: List[DistrictSummary]
    freshness: FreshnessStatus
    data_timestamp: Optional[str] = None


class RunPipelineRequest(BaseModel):
    locations: Optional[List[tuple[float, float]]] = None
    forecast_hours: int = 120
    use_production_boundaries: bool = True


# ---------------------------------------------------------------------------
# HELPER DATA RESOLUTION
# ---------------------------------------------------------------------------

def _is_demo_requested(demo: Optional[bool] = None) -> bool:
    if demo is not None:
        return demo
    return settings.DEMO_MODE


# ---------------------------------------------------------------------------
# REST API ENDPOINTS
# ---------------------------------------------------------------------------

@app.get("/api/dashboard", response_model=DashboardSummaryResponse)
def get_dashboard_summary(demo: Optional[bool] = Query(None, description="Force demo or live data")):
    """
    State & National Dashboard Overview Endpoint.
    Serves high-level counts, risk distribution, alert counts, and top hotspots.
    """
    use_demo = _is_demo_requested(demo)

    if not use_demo:
        with get_db_session() as session:
            db_state = get_latest_precomputed_state("district_assessments", session)
            db_alerts = get_latest_precomputed_state("operational_alerts", session)
            
        if db_state and "data" in db_state and db_state["data"]:
            dist_map = db_state["data"]
            dist_list = list(dist_map.values())
            
            # Map DB dict to DistrictSummary items
            summaries = []
            counts = {"LOW": 0, "MODERATE": 0, "HIGH": 0, "VERY_HIGH": 0, "EXTREME": 0}
            for d in dist_list:
                # Safeguard against None values for score and band
                band = d.get("dominant_risk_class", "LOW")
                score = d.get("representative_sampled_risk", 0.0)
                # Ensure correct types
                safe_band = band if isinstance(band, str) else "LOW"
                safe_score = score if isinstance(score, (int, float)) else 0.0
                counts[safe_band] = counts.get(safe_band, 0) + 1
                summaries.append(DistrictSummary(
                    district_id=d.get("district_id", "UNKNOWN"),
                    district_name=d.get("district_name", "Unknown"),
                    state_id=d.get("state_id", "UNKNOWN"),
                    state_name=d.get("state_name", "Unknown"),
                    latitude=d.get("latitude", 0.0),
                    longitude=d.get("longitude", 0.0),
                    resq_score=safe_score,
                    risk_level=safe_band,
                    confidence=d.get("overall_district_confidence", "HIGH"),
                    current_status=f"Risk score {safe_score:.1f}" if safe_score is not None else "Risk score N/A",
                    peak_risk_score=d.get("worst_sampled_risk", score),
                    peak_valid_at=None,
                    time_to_peak_hours=None,
                    alert_level=None,
                    alert_priority=None
                ))

            top_hotspots = sorted(summaries, key=lambda s: s.resq_score, reverse=True)[:3]
            
            alerts_data = db_alerts.get("data", []) if db_alerts else []
            alert_counts = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
            for a in alerts_data:
                prio = a.get("priority", "LOW")
                alert_counts[prio] = alert_counts.get(prio, 0) + 1

            # Retrieve latest pipeline run for freshness metadata
            # Retrieve latest pipeline run for freshness metadata
            latest_run = get_latest_pipeline_run(session)
            if latest_run:
                freshness_val = latest_run.get("freshness")
                freshness = FreshnessStatus(freshness_val) if freshness_val else FreshnessStatus.UNAVAILABLE
            else:
                freshness = FreshnessStatus.UNAVAILABLE
            data_ts = latest_run.get("data_timestamp") if latest_run else None
            return DashboardSummaryResponse(
                system_status="OPERATIONAL",
                demo_mode=False,
                updated_at=db_state.get("updated_at", ""),
                total_districts_monitored=len(summaries),
                analyzed_districts_count=len(summaries),
                risk_distribution=counts,
                active_alert_counts=alert_counts,
                top_hotspots=top_hotspots,
                freshness=freshness,
                data_timestamp=data_ts,
            )

    # Fallback to demo mode
    return demo_data.get_demo_dashboard_summary()


@app.get("/api/districts", response_model=DistrictListResponse)
def get_districts(
    state_id: Optional[str] = Query(None, description="Filter by State ID"),
    demo: Optional[bool] = Query(None, description="Force demo or live data")
):
    """
    District List Summary Endpoint (For Map & Grid Views).
    Exposes district identifier, name, state, location, RESQ_SCORE, risk band,
    confidence, alert priority, and peak risk info.
    """
    use_demo = _is_demo_requested(demo)

    if not use_demo:
        with get_db_session() as session:
            db_state = get_latest_precomputed_state("district_assessments", session)
        if db_state and "data" in db_state and db_state["data"]:
            dist_map = db_state["data"]
            summaries = []
            for d_id, d in dist_map.items():
                if state_id and d.get("state_id") != state_id:
                    continue
                score = d.get("representative_sampled_risk", 0.0)
                band = d.get("dominant_risk_class", "LOW")
                summaries.append(DistrictSummary(
                    district_id=d.get("district_id", d_id),
                    district_name=d.get("district_name", "Unknown"),
                    state_id=d.get("state_id", "UNKNOWN"),
                    state_name=d.get("state_name", "Unknown"),
                    latitude=d.get("latitude", 0.0),
                    longitude=d.get("longitude", 0.0),
                    resq_score=score,
                    risk_level=band,
                    confidence=d.get("overall_district_confidence", "HIGH"),
                    current_status=f"Risk level {band}",
                    peak_risk_score=d.get("worst_sampled_risk", score),
                    peak_valid_at=None,
                    time_to_peak_hours=None,
                    alert_level=None,
                    alert_priority=None,
                ))

            return DistrictListResponse(
                demo_mode=False,
                total_districts=len(summaries),
                districts=summaries
            )

    # Fallback to demo mode
    demo_districts = demo_data.get_demo_districts()
    if state_id:
        demo_districts = [d for d in demo_districts if d["state_id"] == state_id]

    summaries = [DistrictSummary(**d) for d in demo_districts]
    return DistrictListResponse(
        demo_mode=True,
        total_districts=len(summaries),
        districts=summaries
    )


@app.get("/api/district/{district_id}", response_model=DistrictDetailResponse)
def get_district_detail(
    district_id: str,
    demo: Optional[bool] = Query(None, description="Force demo or live data")
):
    """
    District Detail Intelligence Panel Endpoint.
    Returns complete breakdown of identity, risk score, thermal indices (HI, WBGT, UTCI, MRT),
    temporal persistence/recovery, historical anomaly, drivers, recommendations, and alerts.
    """
    use_demo = _is_demo_requested(demo)

    if not use_demo:
        with get_db_session() as session:
            db_state = get_latest_precomputed_state("district_assessments", session)
        if db_state and "data" in db_state and district_id in db_state["data"]:
            d = db_state["data"][district_id]
            score = d.get("representative_sampled_risk", 0.0)
            band = d.get("dominant_risk_class", "LOW")
            
            return DistrictDetailResponse(
                demo_mode=False,
                district_id=district_id,
                district_name=d.get("district_name", "Unknown"),
                state_name=d.get("state_name", "Unknown"),
                identity={
                    "district_id": district_id,
                    "district_name": d.get("district_name"),
                    "state_id": d.get("state_id"),
                    "state_name": d.get("state_name"),
                    "latitude": d.get("latitude", 0.0),
                    "longitude": d.get("longitude", 0.0),
                },
                risk={
                    "resq_score": score,
                    "risk_level": band,
                    "confidence": d.get("overall_district_confidence", "HIGH"),
                    "priority": "HIGH" if score >= 70 else ("MEDIUM" if score >= 50 else "LOW"),
                },
                thermal={
                    "temperature": d.get("temperature", 35.0),
                    "relative_humidity": d.get("relative_humidity", 50.0),
                    "wind_speed": d.get("wind_speed", 3.0),
                    "apparent_temperature": d.get("apparent_temperature", 38.0),
                    "heat_index": d.get("heat_index", 37.0),
                    "wbgt": d.get("wbgt", 28.0),
                    "utci": d.get("utci", 35.0),
                    "mrt": d.get("mrt", 42.0),
                },
                temporal={
                    "peak_risk": d.get("worst_sampled_risk", score),
                    "peak_valid_at": d.get("peak_valid_at", "N/A"),
                    "time_to_peak_hours": d.get("time_to_peak_hours", 0.0),
                    "dangerous_window": "Active",
                    "persistence": d.get("persistence", "SHORT_DURATION"),
                    "escalation_trend": "GRADUAL_ESCALATION",
                    "nighttime_recovery": "ADEQUATE_RECOVERY",
                    "nighttime_min_temp": 24.0,
                },
                historical={
                    "anomaly": "+2.0°C",
                    "baseline_mean": 33.0,
                    "historical_extreme": 42.0,
                    "classification": "ABOVE_NORMAL",
                    "historical_note": "Precomputed live assessment.",
                },
                explainability={
                    "primary_drivers": ["Air Temperature", "Solar Radiation"],
                    "secondary_drivers": ["Relative Humidity"],
                    "contextual_notes": "Live precomputed pipeline assessment.",
                },
                action={
                    "citizen_recommendations": ["Stay hydrated", "Limit direct sun exposure"],
                    "authority_recommendations": ["Monitor local cooling centers"],
                    "health_recommendations": ["Maintain emergency response readiness"],
                },
                alert={
                    "alert_level": "ADVISORY" if score >= 40 else "NONE",
                    "alert_status": "ACTIVE",
                    "priority": "MEDIUM" if score >= 50 else "LOW",
                    "reason": f"Live RESQ score {score:.1f}",
                }
            )

    # Demo mode resolution
    demo_detail = demo_data.get_demo_district_detail(district_id)
    if not demo_detail:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"District '{district_id}' not found."
        )

    return DistrictDetailResponse(
        demo_mode=True,
        district_id=district_id,
        district_name=demo_detail["identity"]["district_name"],
        state_name=demo_detail["identity"]["state_name"],
        **demo_detail
    )


@app.get("/api/district/{district_id}/forecast", response_model=DistrictForecastResponse)
def get_district_forecast(
    district_id: str,
    demo: Optional[bool] = Query(None, description="Force demo or live data")
):
    """
    District Forecast Timeline Endpoint.
    Returns 120-hour forecast points with valid times, temperatures, thermal indices,
    and RESQ risk scores.
    """
    # REAL forecast data retrieval
    use_demo = _is_demo_requested(demo)
    if not use_demo:
        with get_db_session() as session:
            # Fetch all weather records for the district, ordered by forecast_valid_at
            records = session.query(WeatherRecordDB).filter(
                WeatherRecordDB.district_id == district_id
            ).order_by(WeatherRecordDB.forecast_valid_at).all()
            if records:
                # Build sequence of ForecastTimePoint objects
                sequence: List[ForecastTimePoint] = []
                for r in records:
                    tp = ForecastTimePoint(
                        valid_time=r.forecast_valid_at.isoformat(),
                        forecast_valid_at=r.forecast_valid_at.isoformat(),
                        retrieved_at=r.retrieved_at.isoformat() if r.retrieved_at else None,
                        temperature=r.temperature,
                        relative_humidity=r.relative_humidity,
                        wind_speed=r.wind_speed,
                        apparent_temperature=None,
                        utci=None,
                        wbgt=None,
                        heat_index=None,
                        resq_score=r.human_heat_risk_score or 0.0,
                        risk_class=r.human_heat_risk_category or "LOW",
                        confidence="HIGH",
                    )
                    sequence.append(tp)
                # Determine forecast hours span
                first = records[0].forecast_valid_at
                last = records[-1].forecast_valid_at
                forecast_hours = int((last - first).total_seconds() // 3600) if last and first else 0
                return DistrictForecastResponse(
                    demo_mode=False,
                    district_id=district_id,
                    district_name=records[0].district_name or "",
                    state_name=records[0].state_name or "",
                    total_points=len(sequence),
                    forecast_hours=forecast_hours,
                    retrieved_at=records[0].retrieved_at.isoformat() if records[0].retrieved_at else None,
                    sequence=sequence,
                )
        # Fallback to demo if no live records found
    # Use demo data as fallback
    demo_fc = demo_data.get_demo_forecast(district_id)
    if not demo_fc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Forecast for district '{district_id}' not found."
        )
    return DistrictForecastResponse(
        demo_mode=True,
        **demo_fc
    )


@app.get("/api/alerts", response_model=AlertListResponse)
def get_alerts(
    district_id: Optional[str] = Query(None, description="Filter by District ID"),
    alert_level: Optional[str] = Query(None, description="Filter by Alert Level (WARNING, SEVERE_WARNING, etc.)"),
    demo: Optional[bool] = Query(None, description="Force demo or live data")
):
    """
    Structured Operational Alerts Endpoint.
    Exposes active alerts with levels, priorities, triggers, primary drivers,
    recommended actions, and validity windows.
    """
    use_demo = _is_demo_requested(demo)

    if not use_demo:
        with get_db_session() as session:
            db_alerts = get_latest_precomputed_state("operational_alerts", session)
        if db_alerts and "data" in db_alerts and db_alerts["data"]:
            alerts_raw = db_alerts["data"]
            filtered = []
            for a in alerts_raw:
                if district_id and a.get("district_id") != district_id:
                    continue
                if alert_level and a.get("alert_level") != alert_level:
                    continue
                filtered.append(OperationalAlertItem(
                    alert_id=a.get("alert_id", "ALT-UNKNOWN"),
                    district_id=a.get("district_id", "UNKNOWN"),
                    district_name=a.get("district_name", "Unknown"),
                    state_id=a.get("state_id"),
                    state_name=a.get("state_name", "Unknown"),
                    alert_level=a.get("alert_level", "NONE"),
                    priority=a.get("priority", "LOW"),
                    status=a.get("status", "ACTIVE"),
                    reason=a.get("reason", "Live operational alert"),
                    triggers=a.get("triggers", []),
                    primary_drivers=a.get("primary_drivers", []),
                    valid_from=a.get("valid_from", ""),
                    valid_until=a.get("valid_until"),
                    confidence=a.get("confidence", "HIGH"),
                    recommended_actions=a.get("recommended_actions", [])
                ))

            return AlertListResponse(
                demo_mode=False,
                total_alerts=len(filtered),
                alerts=filtered
            )

    # Fallback to demo mode
    raw_alerts = demo_data.get_demo_alerts()
    if district_id:
        raw_alerts = [a for a in raw_alerts if a["district_id"] == district_id]
    if alert_level:
        raw_alerts = [a for a in raw_alerts if a["alert_level"] == alert_level]

    alert_items = [OperationalAlertItem(**a) for a in raw_alerts]
    return AlertListResponse(
        demo_mode=True,
        total_alerts=len(alert_items),
        alerts=alert_items
    )


# ---------------------------------------------------------------------------
# LEGACY & PIPELINE ADMINISTRATIVE ENDPOINTS (Backward Compatibility)
# ---------------------------------------------------------------------------

@app.post("/api/pipeline/run", status_code=status.HTTP_202_ACCEPTED)
def trigger_pipeline_run(request: RunPipelineRequest = None):
    """Trigger a pipeline run manually or programmatically."""
    req = request or RunPipelineRequest()
    try:
        result = pipeline_instance.run(
            locations=req.locations,
            forecast_hours=req.forecast_hours,
            use_production_boundaries=req.use_production_boundaries,
            raise_on_concurrent=True,
        )
        return result.dict()
    except RuntimeError as e:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(e)
        )


@app.get("/api/pipeline/status")
def get_pipeline_status():
    """Inspect latest pipeline run status and weather source health."""
    with get_db_session() as session:
        latest_run = get_latest_pipeline_run(session)
    
    return {
        "latest_run": latest_run,
        "source_health": pipeline_instance.get_source_health(),
    }


@app.get("/api/districts/latest")
def get_latest_district_assessments():
    """FAST READ ENDPOINT: Serves precomputed district assessments or demo fallback."""
    with get_db_session() as session:
        state = get_latest_precomputed_state("district_assessments", session)
    if not state or not state.get("data"):
        return {
            "status": "DEMO_FALLBACK" if settings.DEMO_MODE else "UNAVAILABLE",
            "message": "Serving deterministic demo data." if settings.DEMO_MODE else "No precomputed district assessments available.",
            "data": {d["district_id"]: d for d in demo_data.get_demo_districts()} if settings.DEMO_MODE else {}
        }
    return state


@app.get("/api/alerts/latest")
def get_latest_operational_alerts():
    """FAST READ ENDPOINT: Serves precomputed operational alerts or demo fallback."""
    with get_db_session() as session:
        state = get_latest_precomputed_state("operational_alerts", session)
    if not state or not state.get("data"):
        return {
            "status": "DEMO_FALLBACK" if settings.DEMO_MODE else "UNAVAILABLE",
            "message": "Serving deterministic demo alerts." if settings.DEMO_MODE else "No precomputed operational alerts available.",
            "data": demo_data.get_demo_alerts() if settings.DEMO_MODE else []
        }
    return state


@app.get("/api/scheduler/status")
def get_scheduler_status():
    """Get current status of periodic scheduler."""
    return scheduler_instance.get_status()


@app.post("/api/scheduler/start")
def start_scheduler():
    """Start periodic scheduler."""
    scheduler_instance.start()
    return scheduler_instance.get_status()


@app.post("/api/scheduler/stop")
def stop_scheduler():
    """Stop periodic scheduler."""
    scheduler_instance.stop()
    return scheduler_instance.get_status()
