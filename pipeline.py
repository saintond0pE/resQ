"""
Automated Data Pipeline & Orchestration (Chapter 3, Unit 2).

Coordinates the end-to-end intelligence pipeline:
Weather Retrieval → Validation → Normalization → Spatial Association →
Thermal Analysis → Human Risk → Decision Support → Temporal Analysis →
District Aggregation → Climatology Context → Forecast Verification →
Alert Evaluation → Persistence.
"""
from __future__ import annotations

import asyncio
import logging
import random
import string
import threading
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from config import settings
from database import (
    get_db_session,
    get_latest_precomputed_state,
    init_db,
    save_latest_precomputed_state,
    save_pipeline_run,
)
from models import (
    CanonicalWeatherRecord,
    FreshnessStatus,
    PipelineRunResult,
    PipelineRunStatus,
)
from openmeteo_client import OpenMeteoClient
from ingestion import WeatherIngestionPipeline
from spatial import SpatialAssociation, get_spatial_registry
from forecast import build_forecast_point, assess_forecast_sequence
from temporal import TemporalAnalysisEngine
from district_aggregation import DistrictAggregationEngine, DistrictForecastAssessment
from climatology import ClimatologyAnalysisEngine, InMemoryClimatologyStore
from verification import ForecastUncertaintyEngine
from alerts import AlertEngine, OperationalAlert, AlertLevel

logger = logging.getLogger(__name__)


def classify_freshness(retrieved_at: Optional[datetime], current_time: Optional[datetime] = None) -> FreshnessStatus:
    """
    Classify data freshness against centralized thresholds in config.py.
    """
    if retrieved_at is None:
        return FreshnessStatus.UNAVAILABLE
    
    if current_time is None:
        current_time = datetime.now(timezone.utc)

    # Ensure timezone awareness
    if retrieved_at.tzinfo is None:
        retrieved_at = retrieved_at.replace(tzinfo=timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)

    age_hours = (current_time - retrieved_at).total_seconds() / 3600.0
    if age_hours < 0:
        # Future timestamp or clock drift
        return FreshnessStatus.FRESH

    if age_hours <= settings.FRESH_THRESHOLD_HOURS:
        return FreshnessStatus.FRESH
    elif age_hours <= settings.STALE_THRESHOLD_HOURS:
        return FreshnessStatus.AGING
    else:
        return FreshnessStatus.STALE


class SourceHealthTracker:
    """Tracks source API health metrics in a lightweight, thread-safe manner."""

    def __init__(self, source_name: str = "open-meteo"):
        self.source_name = source_name
        self.last_success_at: Optional[datetime] = None
        self.last_failure_at: Optional[datetime] = None
        self.consecutive_failures: int = 0
        self.last_latency_ms: Optional[float] = None
        self.rate_limit_events: int = 0
        self.total_requests: int = 0
        self.total_errors: int = 0
        self._lock = threading.Lock()

    def record_success(self, latency_ms: Optional[float] = None):
        with self._lock:
            self.last_success_at = datetime.now(timezone.utc)
            self.consecutive_failures = 0
            if latency_ms is not None:
                self.last_latency_ms = latency_ms
            self.total_requests += 1

    def record_failure(self, is_rate_limit: bool = False):
        with self._lock:
            self.last_failure_at = datetime.now(timezone.utc)
            self.consecutive_failures += 1
            self.total_errors += 1
            self.total_requests += 1
            if is_rate_limit:
                self.rate_limit_events += 1

    def to_dict(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "source_name": self.source_name,
                "last_success_at": self.last_success_at.isoformat() if self.last_success_at else None,
                "last_failure_at": self.last_failure_at.isoformat() if self.last_failure_at else None,
                "consecutive_failures": self.consecutive_failures,
                "last_latency_ms": self.last_latency_ms,
                "rate_limit_events": self.rate_limit_events,
                "total_requests": self.total_requests,
                "total_errors": self.total_errors,
            }


class resQPipeline:
    """
    Main orchestration engine for resQ Heatwave Early Warning System.

    Coordinates modules while maintaining production safety, retry handling,
    data freshness, alert safety, and non-overlapping execution.
    """

    _run_lock = threading.Lock()
    _source_health = SourceHealthTracker("open-meteo")

    def __init__(self):
        self.ingestion = WeatherIngestionPipeline(
            enable_spatial=True,
            use_production_boundaries=True,
            enable_chapter1_analytics=True
        )
        self.temporal_engine = TemporalAnalysisEngine()
        self.district_aggregation_engine = DistrictAggregationEngine()
        self.climatology_store = InMemoryClimatologyStore()
        self.climatology_engine = ClimatologyAnalysisEngine(self.climatology_store)
        self.uncertainty_engine = ForecastUncertaintyEngine()
        self.alert_engine = AlertEngine()

    @classmethod
    def get_source_health(cls) -> Dict[str, Any]:
        return cls._source_health.to_dict()

    def run(
        self,
        locations: Optional[List[Tuple[float, float]]] = None,
        forecast_hours: int = 120,
        use_production_boundaries: bool = True,
        raise_on_concurrent: bool = True,
    ) -> PipelineRunResult:
        """
        Execute an automated pipeline run.

        Args:
            locations: List of (latitude, longitude) tuples. Defaults to settings.DEFAULT_PIPELINE_LOCATIONS.
            forecast_hours: Number of forecast hours to retrieve.
            use_production_boundaries: Whether to use real Indian district boundaries.
            raise_on_concurrent: If True, raises RuntimeError if another run is in progress.

        Returns:
            PipelineRunResult contract detailing run diagnostics and results.
        """
        # Concurrency guard
        acquired = self._run_lock.acquire(blocking=False)
        if not acquired:
            msg = "Pipeline execution already in progress."
            if raise_on_concurrent:
                raise RuntimeError(msg)
            start_time = datetime.now(timezone.utc)
            return PipelineRunResult(
                run_id=f"RUN-CONFLICT-{start_time.strftime('%Y%m%d%H%M%S')}",
                started_at=start_time,
                completed_at=start_time,
                status=PipelineRunStatus.FAILED,
                errors=[msg],
                freshness=FreshnessStatus.UNAVAILABLE,
                source_health=self.get_source_health()
            )

        try:
            return self._execute_pipeline(
                locations=locations,
                forecast_hours=forecast_hours,
                use_production_boundaries=use_production_boundaries
            )
        finally:
            self._run_lock.release()

    def _execute_pipeline(
        self,
        locations: Optional[List[Tuple[float, float]]],
        forecast_hours: int,
        use_production_boundaries: bool
    ) -> PipelineRunResult:
        start_time = datetime.now(timezone.utc)
        rand_str = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
        run_id = f"RUN-{start_time.strftime('%Y%m%d-%H%M%S')}-{rand_str}"

        # Initialize DB
        init_db()

        # Deduplicate requested locations (Section 6)
        raw_locations = locations or settings.DEFAULT_PIPELINE_LOCATIONS
        unique_locations = list(dict.fromkeys(raw_locations))

        warnings: List[str] = []
        errors: List[str] = []

        if len(unique_locations) < len(raw_locations):
            warnings.append(f"Deduplicated requested locations from {len(raw_locations)} to {len(unique_locations)}.")

        # Ensure spatial pipeline config matches run parameters
        self.ingestion.use_production_boundaries = use_production_boundaries
        self.ingestion.enable_spatial = True
        self.ingestion._ensure_spatial_initialized()

        # Ingestion step with retries & point-level failure isolation
        processed_location_records: Dict[Tuple[float, float], List[CanonicalWeatherRecord]] = {}
        points_processed = 0
        points_failed = 0

        for lat, lon in unique_locations:
            records = self._fetch_location_with_retry(lat, lon, forecast_hours, warnings, errors)
            if records:
                processed_location_records[(lat, lon)] = records
                points_processed += 1
            else:
                points_failed += 1

        # Evaluate foundational failure (Section 4)
        if points_processed == 0:
            completed_time = datetime.now(timezone.utc)
            duration = (completed_time - start_time).total_seconds()
            errors.append("Critical failure: 0 weather locations were successfully retrieved/processed.")

            failed_result = PipelineRunResult(
                run_id=run_id,
                started_at=start_time,
                completed_at=completed_time,
                status=PipelineRunStatus.FAILED,
                source="open-meteo",
                points_requested=len(unique_locations),
                points_processed=0,
                points_failed=points_failed,
                districts_processed=0,
                alerts_generated=0,
                warnings=warnings,
                errors=errors,
                duration_seconds=duration,
                data_timestamp=None,
                forecast_valid_range=None,
                freshness=FreshnessStatus.UNAVAILABLE,
                source_health=self.get_source_health()
            )

            # Persist failed run summary WITHOUT overwriting valid precomputed state (Section 16)
            with get_db_session() as session:
                save_pipeline_run(failed_result.dict(), session)

            return failed_result

        # Determine data timestamp & freshness (Section 8)
        all_canonical_records: List[CanonicalWeatherRecord] = []
        for recs in processed_location_records.values():
            all_canonical_records.extend(recs)

        latest_retrieved_at = max((r.retrieved_at for r in all_canonical_records), default=start_time)
        freshness = classify_freshness(latest_retrieved_at, start_time)

        min_valid = min((r.forecast_valid_at for r in all_canonical_records), default=start_time)
        max_valid = max((r.forecast_valid_at for r in all_canonical_records), default=start_time)
        valid_range = {
            "start": min_valid.isoformat(),
            "end": max_valid.isoformat()
        }

        # Step 8-12: Downstream Intelligence (District Aggregation, Climatology, Verification, Alerts)
        # Group records by district ID
        district_point_records: Dict[str, Dict[Tuple[float, float], List[CanonicalWeatherRecord]]] = {}
        district_names: Dict[str, str] = {}
        state_ids: Dict[str, str] = {}
        state_names: Dict[str, str] = {}

        registry = get_spatial_registry()

        for (lat, lon), recs in processed_location_records.items():
            if not recs:
                continue
            first_rec = recs[0]
            # Perform spatial lookup
            model_lat = first_rec.metadata.returned_location.latitude
            model_lon = first_rec.metadata.returned_location.longitude
            assoc = registry.find_district_for_point(model_lat, model_lon)
            d_id = assoc.district_id or "UNASSIGNED"
            
            if d_id not in district_point_records:
                district_point_records[d_id] = {}
                district_names[d_id] = assoc.district_name or "Unknown District"
                state_ids[d_id] = assoc.state_id or "UNKNOWN"
                state_names[d_id] = assoc.state_name or "Unknown State"

            district_point_records[d_id][(model_lat, model_lon)] = recs

        # Process point temporal assessments & district aggregations
        district_assessments: Dict[str, DistrictForecastAssessment] = {}

        for d_id, point_map in district_point_records.items():
            if d_id == "UNASSIGNED":
                continue

            point_temporal_assessments = []
            for (plat, plon), p_recs in point_map.items():
                p_recs_sorted = sorted(p_recs, key=lambda r: r.forecast_valid_at)
                forecast_points = [build_forecast_point(r) for r in p_recs_sorted]
                sequence = assess_forecast_sequence(forecast_points)
                t_assessment = self.temporal_engine.analyze_sequence(sequence)
                point_temporal_assessments.append(t_assessment)

            if point_temporal_assessments:
                d_assessment = self.district_aggregation_engine.aggregate(
                    assessments=point_temporal_assessments,
                    district_id=d_id,
                    district_name=district_names[d_id],
                    state_id=state_ids[d_id],
                    state_name=state_names[d_id]
                )
                district_assessments[d_id] = d_assessment

        # Step 17: Alert Safety Evaluation
        alerts_generated = 0
        generated_alerts: List[OperationalAlert] = []
        suppress_alerts = (freshness == FreshnessStatus.STALE or freshness == FreshnessStatus.UNAVAILABLE)

        if suppress_alerts:
            warnings.append(f"Alert generation suppressed: Data freshness is {freshness.value}.")
        else:
            for d_id, d_assessment in district_assessments.items():
                # Get historical context
                hist_context = self.climatology_engine.aggregate_district_context(
                    [],
                    district_id=d_id,
                    district_name=d_assessment.district_name,
                    state_id=d_assessment.state_id,
                    state_name=d_assessment.state_name,
                )
                
                # Get verification context
                verif_context = self.uncertainty_engine.aggregate_district_verification(
                    [],
                    district_id=d_id,
                    district_name=d_assessment.district_name,
                    state_id=d_assessment.state_id,
                    state_name=d_assessment.state_name,
                )

                op_alert = self.alert_engine.evaluate_district(
                    district_assessment=d_assessment,
                    historical_context=hist_context,
                    verification_context=verif_context
                )

                if op_alert and op_alert.alert_level != AlertLevel.NONE:
                    generated_alerts.append(op_alert)
                    alerts_generated += 1

        # Complete Run Status Determination
        status = PipelineRunStatus.SUCCESS
        if points_failed > 0:
            status = PipelineRunStatus.PARTIAL_SUCCESS

        completed_time = datetime.now(timezone.utc)
        duration = (completed_time - start_time).total_seconds()

        run_result = PipelineRunResult(
            run_id=run_id,
            started_at=start_time,
            completed_at=completed_time,
            status=status,
            source="open-meteo",
            points_requested=len(unique_locations),
            points_processed=points_processed,
            points_failed=points_failed,
            districts_processed=len(district_assessments),
            alerts_generated=alerts_generated,
            warnings=warnings,
            errors=errors,
            duration_seconds=duration,
            data_timestamp=latest_retrieved_at,
            forecast_valid_range=valid_range,
            freshness=freshness,
            source_health=self.get_source_health()
        )

        # Step 13 & 16: Persistence & Latest State Update
        with get_db_session() as session:
            # Save pipeline run record
            save_pipeline_run(run_result.dict(), session)

            # Store precomputed state for fast read serving (Section 11/12)
            precomputed_districts = {
                d_id: {
                    "district_id": d.district_id,
                    "district_name": d.district_name,
                    "state_id": d.state_id,
                    "state_name": d.state_name,
                    "representative_sampled_risk": d.representative_sampled_risk,
                    "worst_sampled_risk": d.maximum_sampled_risk,
                    "dominant_risk_class": d.dominant_risk_class,
                    "widespread_dangerous": d.widespread_dangerous,
                    "coverage_status": d.coverage_status.value if hasattr(d.coverage_status, 'value') else str(d.coverage_status),
                    "overall_district_confidence": d.overall_district_confidence.value if hasattr(d.overall_district_confidence, 'value') else str(d.overall_district_confidence),
                }
                for d_id, d in district_assessments.items()
            }

            precomputed_alerts = [a.to_dict() for a in generated_alerts]

            save_latest_precomputed_state("district_assessments", run_id, precomputed_districts, completed_time, session)
            save_latest_precomputed_state("operational_alerts", run_id, precomputed_alerts, completed_time, session)
            save_latest_precomputed_state("pipeline_run_summary", run_id, run_result.dict(), completed_time, session)

        return run_result

    def _fetch_location_with_retry(
        self,
        latitude: float,
        longitude: float,
        forecast_hours: int,
        warnings: List[str],
        errors: List[str]
    ) -> Optional[List[CanonicalWeatherRecord]]:
        """Fetch weather data for a single location with bounded exponential backoff retry."""
        max_retries = settings.PIPELINE_MAX_RETRIES
        initial_backoff = settings.PIPELINE_RETRY_INITIAL_BACKOFF
        factor = settings.PIPELINE_RETRY_BACKOFF_FACTOR

        for attempt in range(1, max_retries + 1):
            t0 = time.time()
            try:
                # Handle event loop for async method call
                res = self.ingestion.ingest_location(latitude, longitude, forecast_hours)
                if asyncio.iscoroutine(res) or hasattr(res, "__await__"):
                    try:
                        loop = asyncio.get_event_loop()
                    except RuntimeError:
                        loop = asyncio.new_event_loop()
                        asyncio.set_event_loop(loop)

                    if loop.is_running():
                        import nest_asyncio
                        nest_asyncio.apply()

                    records, _ = loop.run_until_complete(res)
                else:
                    records, _ = res

                latency_ms = (time.time() - t0) * 1000.0
                self._source_health.record_success(latency_ms)
                return records
            except Exception as e:
                err_msg = str(e)
                is_rate_limit = ("429" in err_msg or "rate limit" in err_msg.lower())
                self._source_health.record_failure(is_rate_limit=is_rate_limit)

                # Deterministic errors (e.g. invalid coordinates) shouldn't retry
                if "invalid coordinate" in err_msg.lower() or "400" in err_msg:
                    errors.append(f"Point ({latitude}, {longitude}) failed deterministically: {err_msg}")
                    return None

                if attempt == max_retries:
                    errors.append(f"Point ({latitude}, {longitude}) failed after {max_retries} attempts: {err_msg}")
                    return None

                backoff = initial_backoff * (factor ** (attempt - 1))
                warnings.append(f"Point ({latitude}, {longitude}) retry {attempt}/{max_retries} after error: {err_msg}. Backing off {backoff:.2f}s.")
                time.sleep(backoff)

        return None
