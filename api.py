"""
FastAPI REST Interface & Read API (Chapter 3, Unit 2).

Performance Architecture Principle:
INGEST / PROCESS ONCE → STORE RESULTS → SERVE MANY READ REQUESTS

Normal user-facing GET endpoints read precomputed stored results from LatestStateDB
and NEVER execute external weather calls or full pipeline processing synchronously.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from fastapi import FastAPI, HTTPException, BackgroundTasks, status
from pydantic import BaseModel

from database import (
    get_db_session,
    get_latest_pipeline_run,
    get_latest_precomputed_state,
    init_db,
)
from pipeline import resQPipeline
from scheduler import PipelineScheduler

app = FastAPI(
    title="resQ Heatwave Early Warning System API",
    version="0.3.0",
    description="Automated Data Pipeline & Fast Read API"
)

# Global instances
pipeline_instance = resQPipeline()
scheduler_instance = PipelineScheduler(pipeline=pipeline_instance)


@app.on_event("startup")
def startup_event():
    init_db()


class RunPipelineRequest(BaseModel):
    locations: Optional[List[tuple[float, float]]] = None
    forecast_hours: int = 120
    use_production_boundaries: bool = True


@app.post("/api/pipeline/run", status_code=status.HTTP_202_ACCEPTED)
def trigger_pipeline_run(request: RunPipelineRequest = None):
    """
    Trigger a pipeline run manually or programmatically.
    """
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
    """
    Inspect latest pipeline run status and weather source health.
    """
    with get_db_session() as session:
        latest_run = get_latest_pipeline_run(session)
    
    return {
        "latest_run": latest_run,
        "source_health": pipeline_instance.get_source_health(),
    }


@app.get("/api/districts/latest")
def get_latest_district_assessments():
    """
    FAST READ ENDPOINT: Serves precomputed district assessments.
    Does NOT call external weather APIs or perform heavy processing.
    """
    with get_db_session() as session:
        state = get_latest_precomputed_state("district_assessments", session)
    if not state:
        return {"status": "UNAVAILABLE", "message": "No precomputed district assessments available.", "data": {}}
    return state


@app.get("/api/alerts/latest")
def get_latest_operational_alerts():
    """
    FAST READ ENDPOINT: Serves precomputed operational alerts.
    Does NOT call external weather APIs or perform heavy processing.
    """
    with get_db_session() as session:
        state = get_latest_precomputed_state("operational_alerts", session)
    if not state:
        return {"status": "UNAVAILABLE", "message": "No precomputed operational alerts available.", "data": []}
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
