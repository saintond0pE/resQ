"""
Forecast Verification & Uncertainty Engine (Chapter 2, Unit 5).

Provides a reusable framework for:
1. Forecast Error & Verification Foundation: Comparing forecast values against reference observations.
2. Lead-Time Aware Verification: Associating error with retrieval lead-time buckets.
3. Standard Error Metrics: Signed error, absolute error, MAE, bias, and RMSE (excluding misleading percentage error for temperature °C).
4. Deterministic Forecast-Reference Matching: Spatial, temporal, and metric matching.
5. Forecast Revision & Consistency: Comparing successive forecast retrievals for the same valid timestamp.
6. Risk-Specific Revision: Tracking predicted risk score changes and risk-class transitions.
7. Uncertainty Framework & Evidence-Based Confidence Classification: Combining verification error, revision magnitude, sample count, lead time, and spatial agreement into an evidence-based confidence rating.
8. District Verification Compatibility: Synthesizing verification context across sampled points.

IMPORTANT ARCHITECTURAL & SCIENTIFIC PRINCIPLES:
- RESQ_SCORE remains unchanged (0-100 universal operational score). Forecast confidence is supporting intelligence.
- Forecast confidence is evidence-based classification, NOT a probability claim.
- Missing reference data results in explicit UNAVAILABLE states without assuming zero error.
- Open-Meteo retrieval snapshots are retrieval lineage, NOT NWP model initialization time.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from math import sqrt
from statistics import median
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from forecast import (
    LOCATION_PRECISION,
    ForecastPointRecord,
    ForecastSnapshot,
    compute_forecast_horizon_hours,
    parse_utc_datetime,
)
from temporal import AnalysisConfidence


VERIFICATION_VERSION = "1.0.0"

# Lead-time bucket boundaries (hours)
LEAD_TIME_0_12H_MAX = 12.0
LEAD_TIME_12_24H_MAX = 24.0
LEAD_TIME_24_48H_MAX = 48.0
LEAD_TIME_48_72H_MAX = 72.0

# Centralized Revision Thresholds (°C for temperature)
TEMP_REVISION_STABLE_MAX = 0.5
TEMP_REVISION_MINOR_MAX = 1.5
TEMP_REVISION_MODERATE_MAX = 3.0

# Matching Tolerances
DEFAULT_TEMPORAL_TOLERANCE = timedelta(minutes=30)
DEFAULT_SPATIAL_TOLERANCE_DEG = 0.2


class ReferenceDataType(str, Enum):
    """Data provenance for reference / observation data."""
    STATION_OBSERVATION = "STATION_OBSERVATION"
    VALIDATED_WEATHER_OBSERVATION = "VALIDATED_WEATHER_OBSERVATION"
    TRUSTED_REFERENCE_DATASET = "TRUSTED_REFERENCE_DATASET"
    REANALYSIS_REFERENCE = "REANALYSIS_REFERENCE"
    UNAVAILABLE = "UNAVAILABLE"


class MatchingStatus(str, Enum):
    """Deterministic matching status between forecast and reference."""
    EXACT = "EXACT"
    TEMPORALLY_TOLERANT = "TEMPORALLY_TOLERANT"
    SPATIALLY_TOLERANT = "SPATIALLY_TOLERANT"
    TEMPORAL_MISMATCH = "TEMPORAL_MISMATCH"
    SPATIAL_MISMATCH = "SPATIAL_MISMATCH"
    METRIC_MISMATCH = "METRIC_MISMATCH"
    UNAVAILABLE = "UNAVAILABLE"


class LeadTimeBucket(str, Enum):
    """Lead-time classification for forecast verification."""
    LEAD_0_12H = "0-12h"
    LEAD_12_24H = "12-24h"
    LEAD_24_48H = "24-48h"
    LEAD_48_72H = "48-72h"
    LEAD_72H_PLUS = "72h+"
    UNKNOWN = "UNKNOWN"


class RevisionClassification(str, Enum):
    """Classification of forecast revision magnitude across retrievals."""
    STABLE = "STABLE"
    MINOR_REVISION = "MINOR_REVISION"
    MODERATE_REVISION = "MODERATE_REVISION"
    LARGE_REVISION = "LARGE_REVISION"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class SampleSufficiency(str, Enum):
    """Sample size sufficiency for statistical verification."""
    ZERO_SAMPLES = "ZERO_SAMPLES"
    INSUFFICIENT_SAMPLES = "INSUFFICIENT_SAMPLES"  # 1-4 samples
    MODERATE_SAMPLES = "MODERATE_SAMPLES"          # 5-19 samples
    SUFFICIENT_SAMPLES = "SUFFICIENT_SAMPLES"      # >= 20 samples


@dataclass
class ReferenceObservation:
    """A validated observation / reference weather value."""
    metric: str
    value: float
    observed_at: datetime
    latitude: float
    longitude: float
    source: ReferenceDataType = ReferenceDataType.VALIDATED_WEATHER_OBSERVATION
    source_name: Optional[str] = None
    station_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metric": self.metric,
            "value": self.value,
            "observed_at": self.observed_at.isoformat() if isinstance(self.observed_at, datetime) else self.observed_at,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "source": self.source.value if isinstance(self.source, Enum) else str(self.source),
            "source_name": self.source_name,
            "station_id": self.station_id,
        }


@dataclass
class ForecastVerificationRecord:
    """Pairwise comparison between one forecast value and a matched reference observation."""
    forecast_valid_at: Optional[datetime]
    forecast_retrieved_at: Optional[datetime]
    lead_time_hours: Optional[float]
    lead_time_bucket: LeadTimeBucket
    latitude: float
    longitude: float
    metric: str
    forecast_value: float
    reference_value: float
    signed_error: float     # forecast_value - reference_value
    absolute_error: float   # |forecast_value - reference_value|
    matching_status: MatchingStatus
    percentage_error: Optional[float] = None  # None for temperature (°C)
    forecast_source: Optional[str] = None
    reference_source: ReferenceDataType = ReferenceDataType.UNAVAILABLE
    reference_source_name: Optional[str] = None
    spatial_separation_deg: Optional[float] = None
    temporal_difference_seconds: Optional[float] = None
    provenance: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "forecast_valid_at": self.forecast_valid_at.isoformat() if isinstance(self.forecast_valid_at, datetime) else self.forecast_valid_at,
            "forecast_retrieved_at": self.forecast_retrieved_at.isoformat() if isinstance(self.forecast_retrieved_at, datetime) else self.forecast_retrieved_at,
            "lead_time_hours": round(self.lead_time_hours, 2) if self.lead_time_hours is not None else None,
            "lead_time_bucket": self.lead_time_bucket.value if isinstance(self.lead_time_bucket, Enum) else str(self.lead_time_bucket),
            "latitude": self.latitude,
            "longitude": self.longitude,
            "metric": self.metric,
            "forecast_value": round(self.forecast_value, 2),
            "reference_value": round(self.reference_value, 2),
            "signed_error": round(self.signed_error, 2),
            "absolute_error": round(self.absolute_error, 2),
            "percentage_error": round(self.percentage_error, 2) if self.percentage_error is not None else None,
            "matching_status": self.matching_status.value if isinstance(self.matching_status, Enum) else str(self.matching_status),
            "forecast_source": self.forecast_source,
            "reference_source": self.reference_source.value if isinstance(self.reference_source, Enum) else str(self.reference_source),
            "provenance": self.provenance,
        }


@dataclass
class VerificationMetricsSummary:
    """Aggregated statistical error metrics for a collection of paired verification records."""
    metric: str
    lead_time_bucket: LeadTimeBucket
    sample_count: int
    sample_sufficiency: SampleSufficiency
    mean_signed_error: Optional[float] = None  # Bias
    mean_absolute_error: Optional[float] = None # MAE
    root_mean_squared_error: Optional[float] = None # RMSE
    min_absolute_error: Optional[float] = None
    max_absolute_error: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metric": self.metric,
            "lead_time_bucket": self.lead_time_bucket.value if isinstance(self.lead_time_bucket, Enum) else str(self.lead_time_bucket),
            "sample_count": self.sample_count,
            "sample_sufficiency": self.sample_sufficiency.value if isinstance(self.sample_sufficiency, Enum) else str(self.sample_sufficiency),
            "mean_signed_error": round(self.mean_signed_error, 2) if self.mean_signed_error is not None else None,
            "mean_absolute_error": round(self.mean_absolute_error, 2) if self.mean_absolute_error is not None else None,
            "root_mean_squared_error": round(self.root_mean_squared_error, 2) if self.root_mean_squared_error is not None else None,
            "min_absolute_error": round(self.min_absolute_error, 2) if self.min_absolute_error is not None else None,
            "max_absolute_error": round(self.max_absolute_error, 2) if self.max_absolute_error is not None else None,
        }


@dataclass
class ForecastRevisionSummary:
    """Summary of forecast revisions across successive retrieval snapshots for the same valid timestamp."""
    forecast_valid_at: Optional[datetime]
    latitude: float
    longitude: float
    metric: str
    snapshot_count: int
    earliest_retrieved_at: Optional[datetime]
    latest_retrieved_at: Optional[datetime]
    earliest_value: Optional[float]
    latest_value: Optional[float]
    signed_revision: Optional[float]     # latest_value - earliest_value
    absolute_revision: Optional[float]   # |latest_value - earliest_value|
    classification: RevisionClassification
    previous_risk_class: Optional[str] = None
    latest_risk_class: Optional[str] = None
    risk_class_transition: Optional[str] = None
    risk_score_change: Optional[float] = None
    escalation_direction: Optional[str] = None # ESCALATION, DE_ESCALATION, NO_CHANGE

    def to_dict(self) -> Dict[str, Any]:
        return {
            "forecast_valid_at": self.forecast_valid_at.isoformat() if isinstance(self.forecast_valid_at, datetime) else self.forecast_valid_at,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "metric": self.metric,
            "snapshot_count": self.snapshot_count,
            "earliest_retrieved_at": self.earliest_retrieved_at.isoformat() if isinstance(self.earliest_retrieved_at, datetime) else self.earliest_retrieved_at,
            "latest_retrieved_at": self.latest_retrieved_at.isoformat() if isinstance(self.latest_retrieved_at, datetime) else self.latest_retrieved_at,
            "earliest_value": round(self.earliest_value, 2) if self.earliest_value is not None else None,
            "latest_value": round(self.latest_value, 2) if self.latest_value is not None else None,
            "signed_revision": round(self.signed_revision, 2) if self.signed_revision is not None else None,
            "absolute_revision": round(self.absolute_revision, 2) if self.absolute_revision is not None else None,
            "classification": self.classification.value if isinstance(self.classification, Enum) else str(self.classification),
            "previous_risk_class": self.previous_risk_class,
            "latest_risk_class": self.latest_risk_class,
            "risk_class_transition": self.risk_class_transition,
            "risk_score_change": round(self.risk_score_change, 2) if self.risk_score_change is not None else None,
            "escalation_direction": self.escalation_direction,
        }


@dataclass
class PointVerificationContext:
    """Point-level forecast reliability and uncertainty evaluation context."""
    forecast_valid_at: Optional[datetime]
    latitude: float
    longitude: float
    district_id: Optional[str]
    forecast_confidence: AnalysisConfidence
    verification_record: Optional[ForecastVerificationRecord] = None
    revision_summary: Optional[ForecastRevisionSummary] = None
    metrics_summary: Optional[VerificationMetricsSummary] = None
    uncertainty_signals: Dict[str, Any] = field(default_factory=dict)
    explanation_drivers: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "forecast_valid_at": self.forecast_valid_at.isoformat() if isinstance(self.forecast_valid_at, datetime) else self.forecast_valid_at,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "district_id": self.district_id,
            "forecast_confidence": self.forecast_confidence.value if isinstance(self.forecast_confidence, Enum) else str(self.forecast_confidence),
            "verification_record": self.verification_record.to_dict() if self.verification_record else None,
            "revision_summary": self.revision_summary.to_dict() if self.revision_summary else None,
            "metrics_summary": self.metrics_summary.to_dict() if self.metrics_summary else None,
            "uncertainty_signals": self.uncertainty_signals,
            "explanation_drivers": self.explanation_drivers,
        }


@dataclass
class DistrictVerificationContext:
    """District-level aggregated verification and uncertainty context."""
    district_id: Optional[str]
    district_name: Optional[str]
    state_id: Optional[str]
    state_name: Optional[str]
    sampled_points_count: int
    verified_points_count: int
    unverified_points_count: int
    representative_mae: Optional[float]
    max_mae: Optional[float]
    point_agreement: str  # CONSISTENT, MODERATE_VARIATION, HIGH_VARIATION, INSUFFICIENT_DATA
    district_verification_confidence: AnalysisConfidence
    explanation_drivers: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "district_id": self.district_id,
            "district_name": self.district_name,
            "state_id": self.state_id,
            "state_name": self.state_name,
            "sampled_points_count": self.sampled_points_count,
            "verified_points_count": self.verified_points_count,
            "unverified_points_count": self.unverified_points_count,
            "representative_mae": round(self.representative_mae, 2) if self.representative_mae is not None else None,
            "max_mae": round(self.max_mae, 2) if self.max_mae is not None else None,
            "point_agreement": self.point_agreement,
            "district_verification_confidence": self.district_verification_confidence.value if isinstance(self.district_verification_confidence, Enum) else str(self.district_verification_confidence),
            "explanation_drivers": self.explanation_drivers,
        }


# =====================================================================
# UTILITY HELPER FUNCTIONS
# =====================================================================

def classify_lead_time_bucket(lead_time_hours: Optional[float]) -> LeadTimeBucket:
    """Assigns lead time in hours to a lead-time bucket."""
    if lead_time_hours is None:
        return LeadTimeBucket.UNKNOWN
    # Negative lead time means valid time is before retrieval (historical forecast point)
    lead = max(0.0, float(lead_time_hours))
    if lead < LEAD_TIME_0_12H_MAX:
        return LeadTimeBucket.LEAD_0_12H
    elif lead < LEAD_TIME_12_24H_MAX:
        return LeadTimeBucket.LEAD_12_24H
    elif lead < LEAD_TIME_24_48H_MAX:
        return LeadTimeBucket.LEAD_24_48H
    elif lead < LEAD_TIME_48_72H_MAX:
        return LeadTimeBucket.LEAD_48_72H
    else:
        return LeadTimeBucket.LEAD_72H_PLUS


def classify_revision_magnitude(
    metric: str,
    abs_revision: float,
) -> RevisionClassification:
    """Classifies revision magnitude using documented threshold rules."""
    if metric.lower() in ("temperature", "air_temperature", "apparent_temperature", "dew_point"):
        if abs_revision < TEMP_REVISION_STABLE_MAX:
            return RevisionClassification.STABLE
        elif abs_revision < TEMP_REVISION_MINOR_MAX:
            return RevisionClassification.MINOR_REVISION
        elif abs_revision < TEMP_REVISION_MODERATE_MAX:
            return RevisionClassification.MODERATE_REVISION
        else:
            return RevisionClassification.LARGE_REVISION

    # Default fallback for other variables (e.g. relative humidity %)
    if abs_revision < 2.0:
        return RevisionClassification.STABLE
    elif abs_revision < 5.0:
        return RevisionClassification.MINOR_REVISION
    elif abs_revision < 10.0:
        return RevisionClassification.MODERATE_REVISION
    else:
        return RevisionClassification.LARGE_REVISION


def evaluate_sample_sufficiency(sample_count: int) -> SampleSufficiency:
    """Evaluates statistical sample size sufficiency."""
    if sample_count <= 0:
        return SampleSufficiency.ZERO_SAMPLES
    elif sample_count < 5:
        return SampleSufficiency.INSUFFICIENT_SAMPLES
    elif sample_count < 20:
        return SampleSufficiency.MODERATE_SAMPLES
    else:
        return SampleSufficiency.SUFFICIENT_SAMPLES


# =====================================================================
# MATCHING & VERIFICATION ENGINE
# =====================================================================

class VerificationMatcher:
    """Deterministic forecast-to-reference observation matching engine."""

    @staticmethod
    def match_forecast_to_reference(
        forecast_record: ForecastPointRecord,
        reference_observations: Sequence[ReferenceObservation],
        metric: str = "temperature",
        temporal_tolerance: timedelta = DEFAULT_TEMPORAL_TOLERANCE,
        spatial_tolerance_deg: float = DEFAULT_SPATIAL_TOLERANCE_DEG,
    ) -> ForecastVerificationRecord:
        """Matches a forecast record against a set of reference observations."""
        valid_at = parse_utc_datetime(forecast_record.forecast_valid_at)
        retrieved_at = parse_utc_datetime(forecast_record.retrieved_at)
        f_lat = forecast_record.returned_latitude
        f_lon = forecast_record.returned_longitude

        if f_lat is None or f_lon is None:
            f_lat = forecast_record.requested_latitude or 0.0
            f_lon = forecast_record.requested_longitude or 0.0

        lead_time = compute_forecast_horizon_hours(retrieved_at, valid_at)
        lead_bucket = classify_lead_time_bucket(lead_time)

        # Extract forecast metric value
        forecast_value: Optional[float] = None
        if forecast_record.weather:
            if hasattr(forecast_record.weather, "model_dump"):
                w_dict = forecast_record.weather.model_dump()
            elif isinstance(forecast_record.weather, dict):
                w_dict = forecast_record.weather
            else:
                w_dict = {}
            forecast_value = w_dict.get(metric)
            if forecast_value is None and metric == "temperature":
                forecast_value = w_dict.get("air_temperature")

        if forecast_value is None or valid_at is None:
            return ForecastVerificationRecord(
                forecast_valid_at=valid_at,
                forecast_retrieved_at=retrieved_at,
                lead_time_hours=lead_time,
                lead_time_bucket=lead_bucket,
                latitude=f_lat,
                longitude=f_lon,
                metric=metric,
                forecast_value=0.0,
                reference_value=0.0,
                signed_error=0.0,
                absolute_error=0.0,
                matching_status=MatchingStatus.UNAVAILABLE,
                forecast_source=forecast_record.source,
                reference_source=ReferenceDataType.UNAVAILABLE,
                provenance={"error": "Forecast value or valid timestamp unavailable"},
            )

        # Search candidate reference observations
        best_ref: Optional[ReferenceObservation] = None
        best_match_status = MatchingStatus.UNAVAILABLE
        min_spatial_sep = float("inf")
        min_temporal_diff = float("inf")

        for ref in reference_observations:
            if ref.metric.lower() != metric.lower():
                continue

            ref_dt = parse_utc_datetime(ref.observed_at)
            if ref_dt is None:
                continue

            # Calculate spatial & temporal differences
            time_diff_sec = abs((valid_at - ref_dt).total_seconds())
            spatial_diff_deg = sqrt((f_lat - ref.latitude) ** 2 + (f_lon - ref.longitude) ** 2)

            if time_diff_sec <= temporal_tolerance.total_seconds() and spatial_diff_deg <= spatial_tolerance_deg:
                if spatial_diff_deg < min_spatial_sep or (spatial_diff_deg == min_spatial_sep and time_diff_sec < min_temporal_diff):
                    min_spatial_sep = spatial_diff_deg
                    min_temporal_diff = time_diff_sec
                    best_ref = ref

                    if spatial_diff_deg == 0.0 and time_diff_sec == 0.0:
                        best_match_status = MatchingStatus.EXACT
                    elif time_diff_sec > 0 and spatial_diff_deg == 0.0:
                        best_match_status = MatchingStatus.TEMPORALLY_TOLERANT
                    elif spatial_diff_deg > 0 and time_diff_sec == 0.0:
                        best_match_status = MatchingStatus.SPATIALLY_TOLERANT
                    else:
                        best_match_status = MatchingStatus.TEMPORALLY_TOLERANT

        if best_ref is None:
            return ForecastVerificationRecord(
                forecast_valid_at=valid_at,
                forecast_retrieved_at=retrieved_at,
                lead_time_hours=lead_time,
                lead_time_bucket=lead_bucket,
                latitude=f_lat,
                longitude=f_lon,
                metric=metric,
                forecast_value=forecast_value,
                reference_value=0.0,
                signed_error=0.0,
                absolute_error=0.0,
                matching_status=MatchingStatus.UNAVAILABLE,
                forecast_source=forecast_record.source,
                reference_source=ReferenceDataType.UNAVAILABLE,
                provenance={"matching": "No reference observation found within tolerance"},
            )

        signed_err = forecast_value - best_ref.value
        abs_err = abs(signed_err)

        # Percentage error calculation (explicitly omitted for temperature °C)
        pct_err: Optional[float] = None
        if metric.lower() not in ("temperature", "air_temperature", "apparent_temperature", "dew_point"):
            if best_ref.value != 0:
                pct_err = (abs_err / abs(best_ref.value)) * 100.0

        provenance = {
            "forecast_source": forecast_record.source or "UNKNOWN",
            "forecast_provenance": "MODEL_DERIVED",
            "reference_source": best_ref.source.value if isinstance(best_ref.source, Enum) else str(best_ref.source),
            "reference_name": best_ref.source_name or "UNKNOWN",
            "matching_status": best_match_status.value,
        }

        return ForecastVerificationRecord(
            forecast_valid_at=valid_at,
            forecast_retrieved_at=retrieved_at,
            lead_time_hours=lead_time,
            lead_time_bucket=lead_bucket,
            latitude=f_lat,
            longitude=f_lon,
            metric=metric,
            forecast_value=forecast_value,
            reference_value=best_ref.value,
            signed_error=signed_err,
            absolute_error=abs_err,
            percentage_error=pct_err,
            matching_status=best_match_status,
            forecast_source=forecast_record.source,
            reference_source=best_ref.source,
            reference_source_name=best_ref.source_name,
            spatial_separation_deg=min_spatial_sep,
            temporal_difference_seconds=min_temporal_diff,
            provenance=provenance,
        )


# =====================================================================
# AGGREGATE ERROR METRICS EVALUATOR
# =====================================================================

def calculate_verification_metrics(
    verification_records: Sequence[ForecastVerificationRecord],
    metric: str = "temperature",
    lead_time_bucket: LeadTimeBucket = LeadTimeBucket.UNKNOWN,
) -> VerificationMetricsSummary:
    """Calculates aggregate statistical error metrics (MAE, Bias, RMSE)."""
    valid_records = [
        r for r in verification_records
        if r.matching_status != MatchingStatus.UNAVAILABLE and r.metric.lower() == metric.lower()
    ]
    count = len(valid_records)
    sufficiency = evaluate_sample_sufficiency(count)

    if count == 0:
        return VerificationMetricsSummary(
            metric=metric,
            lead_time_bucket=lead_time_bucket,
            sample_count=0,
            sample_sufficiency=SampleSufficiency.ZERO_SAMPLES,
        )

    signed_errors = [r.signed_error for r in valid_records]
    abs_errors = [r.absolute_error for r in valid_records]

    bias = sum(signed_errors) / count
    mae = sum(abs_errors) / count
    rmse = sqrt(sum(e ** 2 for e in signed_errors) / count)
    min_mae = min(abs_errors)
    max_mae = max(abs_errors)

    return VerificationMetricsSummary(
        metric=metric,
        lead_time_bucket=lead_time_bucket,
        sample_count=count,
        sample_sufficiency=sufficiency,
        mean_signed_error=bias,
        mean_absolute_error=mae,
        root_mean_squared_error=rmse,
        min_absolute_error=min_mae,
        max_absolute_error=max_mae,
    )


# =====================================================================
# FORECAST REVISION ANALYZER
# =====================================================================

class ForecastRevisionAnalyzer:
    """Analyzes successive forecast retrievals for the same valid timestamp to evaluate revision consistency."""

    @staticmethod
    def analyze_revision(
        point_records: Sequence[ForecastPointRecord],
        metric: str = "temperature",
    ) -> ForecastRevisionSummary:
        """Analyzes forecast revision across chronological retrieval snapshots."""
        valid_records = []
        for p in point_records:
            if p.forecast_valid_at is not None and p.retrieved_at is not None:
                valid_records.append(p)

        if not valid_records:
            return ForecastRevisionSummary(
                forecast_valid_at=None,
                latitude=0.0,
                longitude=0.0,
                metric=metric,
                snapshot_count=0,
                earliest_retrieved_at=None,
                latest_retrieved_at=None,
                earliest_value=None,
                latest_value=None,
                signed_revision=None,
                absolute_revision=None,
                classification=RevisionClassification.INSUFFICIENT_DATA,
            )

        # Sort by retrieved_at chronological order
        sorted_records = sorted(valid_records, key=lambda p: parse_utc_datetime(p.retrieved_at) or datetime.min.replace(tzinfo=timezone.utc))
        earliest_p = sorted_records[0]
        latest_p = sorted_records[-1]

        valid_at = parse_utc_datetime(latest_p.forecast_valid_at)
        lat = latest_p.returned_latitude or latest_p.requested_latitude or 0.0
        lon = latest_p.returned_longitude or latest_p.requested_longitude or 0.0

        def _get_val(rec: ForecastPointRecord) -> Optional[float]:
            if rec.weather:
                w_dict = rec.weather.model_dump() if hasattr(rec.weather, "model_dump") else (rec.weather if isinstance(rec.weather, dict) else {})
                v = w_dict.get(metric)
                if v is None and metric == "temperature":
                    v = w_dict.get("air_temperature")
                return v
            return None

        earliest_val = _get_val(earliest_p)
        latest_val = _get_val(latest_p)

        if earliest_val is None or latest_val is None or len(sorted_records) < 2:
            return ForecastRevisionSummary(
                forecast_valid_at=valid_at,
                latitude=lat,
                longitude=lon,
                metric=metric,
                snapshot_count=len(sorted_records),
                earliest_retrieved_at=parse_utc_datetime(earliest_p.retrieved_at),
                latest_retrieved_at=parse_utc_datetime(latest_p.retrieved_at),
                earliest_value=earliest_val,
                latest_value=latest_val,
                signed_revision=0.0 if earliest_val == latest_val else None,
                absolute_revision=0.0 if earliest_val == latest_val else None,
                classification=RevisionClassification.STABLE if len(sorted_records) == 1 else RevisionClassification.INSUFFICIENT_DATA,
            )

        signed_rev = latest_val - earliest_val
        abs_rev = abs(signed_rev)
        classification = classify_revision_magnitude(metric, abs_rev)

        # Track risk class transition if risk_result exists
        prev_risk_class: Optional[str] = None
        latest_risk_class: Optional[str] = None
        transition_str: Optional[str] = None
        risk_score_diff: Optional[float] = None
        escalation_dir: Optional[str] = None

        if earliest_p.risk_result and latest_p.risk_result:
            r_earliest = earliest_p.risk_result if isinstance(earliest_p.risk_result, dict) else (earliest_p.risk_result.to_dict() if hasattr(earliest_p.risk_result, "to_dict") else {})
            r_latest = latest_p.risk_result if isinstance(latest_p.risk_result, dict) else (latest_p.risk_result.to_dict() if hasattr(latest_p.risk_result, "to_dict") else {})

            prev_risk_class = r_earliest.get("risk_category") or r_earliest.get("risk_class")
            latest_risk_class = r_latest.get("risk_category") or r_latest.get("risk_class")
            
            s_prev = r_earliest.get("human_heat_risk_score") or r_earliest.get("risk_score")
            s_latest = r_latest.get("human_heat_risk_score") or r_latest.get("risk_score")

            if prev_risk_class and latest_risk_class:
                transition_str = f"{prev_risk_class} -> {latest_risk_class}"
            if s_prev is not None and s_latest is not None:
                risk_score_diff = float(s_latest) - float(s_prev)
                if risk_score_diff > 2.0:
                    escalation_dir = "ESCALATION"
                elif risk_score_diff < -2.0:
                    escalation_dir = "DE_ESCALATION"
                else:
                    escalation_dir = "NO_CHANGE"

        return ForecastRevisionSummary(
            forecast_valid_at=valid_at,
            latitude=lat,
            longitude=lon,
            metric=metric,
            snapshot_count=len(sorted_records),
            earliest_retrieved_at=parse_utc_datetime(earliest_p.retrieved_at),
            latest_retrieved_at=parse_utc_datetime(latest_p.retrieved_at),
            earliest_value=earliest_val,
            latest_value=latest_val,
            signed_revision=signed_rev,
            absolute_revision=abs_rev,
            classification=classification,
            previous_risk_class=prev_risk_class,
            latest_risk_class=latest_risk_class,
            risk_class_transition=transition_str,
            risk_score_change=risk_score_diff,
            escalation_direction=escalation_dir,
        )


# =====================================================================
# UNCERTAINTY FRAMEWORK & EVIDENCE-BASED CONFIDENCE ENGINE
# =====================================================================

class ForecastUncertaintyEngine:
    """Synthesizes error, revision magnitude, sample count, lead time, and spatial agreement into an evidence-based confidence classification."""

    @staticmethod
    def evaluate_point_uncertainty(
        verification_record: Optional[ForecastVerificationRecord] = None,
        revision_summary: Optional[ForecastRevisionSummary] = None,
        metrics_summary: Optional[VerificationMetricsSummary] = None,
        lead_time_hours: Optional[float] = None,
        district_id: Optional[str] = None,
    ) -> PointVerificationContext:
        """Evaluates forecast confidence and structures decision-support explanation drivers."""
        drivers: List[str] = []
        signals: Dict[str, Any] = {}

        confidence_score = 3  # Start at HIGH (3=HIGH, 2=MODERATE, 1=LOW, 0=INSUFFICIENT)

        # 1. Historical verification error check
        if metrics_summary and metrics_summary.sample_count > 0:
            signals["historical_mae"] = metrics_summary.mean_absolute_error
            signals["verification_sample_count"] = metrics_summary.sample_count
            signals["sample_sufficiency"] = metrics_summary.sample_sufficiency.value

            if metrics_summary.sample_sufficiency == SampleSufficiency.INSUFFICIENT_SAMPLES:
                drivers.append(f"Verification confidence limited: sparse historical sample count ({metrics_summary.sample_count})")
                confidence_score = min(confidence_score, 2)
            elif metrics_summary.mean_absolute_error is not None:
                mae = metrics_summary.mean_absolute_error
                drivers.append(f"Historical {metrics_summary.lead_time_bucket.value} MAE is {mae:.1f}°C across {metrics_summary.sample_count} samples")
                if mae >= 3.0:
                    confidence_score = min(confidence_score, 1)
                elif mae >= 1.5:
                    confidence_score = min(confidence_score, 2)
        else:
            signals["historical_verification"] = "UNAVAILABLE"
            drivers.append("Historical verification reference data unavailable for this location")
            confidence_score = min(confidence_score, 2)  # Cap at MODERATE if no historical verification

        # 2. Revision magnitude check
        if revision_summary and revision_summary.snapshot_count >= 2:
            signals["revision_classification"] = revision_summary.classification.value
            signals["absolute_revision"] = revision_summary.absolute_revision

            if revision_summary.classification == RevisionClassification.LARGE_REVISION:
                drivers.append(f"Forecast confidence degraded: large recent revision ({revision_summary.signed_revision:+.1f}°C)")
                confidence_score = min(confidence_score, 1)
            elif revision_summary.classification == RevisionClassification.MODERATE_REVISION:
                drivers.append(f"Recent forecast revision detected ({revision_summary.signed_revision:+.1f}°C)")
                confidence_score = min(confidence_score, 2)
            elif revision_summary.classification == RevisionClassification.STABLE:
                drivers.append(f"Forecast retrievals show consistent stability across {revision_summary.snapshot_count} snapshots")

            if revision_summary.risk_class_transition and revision_summary.risk_class_transition.split(" -> ")[0] != revision_summary.risk_class_transition.split(" -> ")[1]:
                drivers.append(f"Predicted heat-risk class shifted from {revision_summary.risk_class_transition}")

        # 3. Forecast lead time check
        if lead_time_hours is not None:
            signals["lead_time_hours"] = lead_time_hours
            if lead_time_hours > 72.0:
                drivers.append(f"Extended forecast horizon ({lead_time_hours:.0f}h) increases uncertainty")
                confidence_score = min(confidence_score, 2)

        # Final confidence classification mapping
        rank_to_confidence = {
            0: AnalysisConfidence.INSUFFICIENT,
            1: AnalysisConfidence.LOW,
            2: AnalysisConfidence.MODERATE,
            3: AnalysisConfidence.HIGH,
        }
        final_conf = rank_to_confidence.get(confidence_score, AnalysisConfidence.MODERATE)

        valid_at = verification_record.forecast_valid_at if verification_record else (revision_summary.forecast_valid_at if revision_summary else None)
        lat = verification_record.latitude if verification_record else (revision_summary.latitude if revision_summary else 0.0)
        lon = verification_record.longitude if verification_record else (revision_summary.longitude if revision_summary else 0.0)

        return PointVerificationContext(
            forecast_valid_at=valid_at,
            latitude=lat,
            longitude=lon,
            district_id=district_id,
            forecast_confidence=final_conf,
            verification_record=verification_record,
            revision_summary=revision_summary,
            metrics_summary=metrics_summary,
            uncertainty_signals=signals,
            explanation_drivers=drivers,
        )

    @staticmethod
    def aggregate_district_verification(
        point_contexts: Sequence[PointVerificationContext],
        district_id: Optional[str] = None,
        district_name: Optional[str] = None,
        state_id: Optional[str] = None,
        state_name: Optional[str] = None,
    ) -> DistrictVerificationContext:
        """Aggregates point-level verification contexts into a district-level summary."""
        total_points = len(point_contexts)
        if total_points == 0:
            return DistrictVerificationContext(
                district_id=district_id,
                district_name=district_name,
                state_id=state_id,
                state_name=state_name,
                sampled_points_count=0,
                verified_points_count=0,
                unverified_points_count=0,
                representative_mae=None,
                max_mae=None,
                point_agreement="INSUFFICIENT_DATA",
                district_verification_confidence=AnalysisConfidence.INSUFFICIENT,
                explanation_drivers=["No sampled points provided for district verification aggregation"],
            )

        verified_points = [p for p in point_contexts if p.verification_record and p.verification_record.matching_status != MatchingStatus.UNAVAILABLE]
        verified_cnt = len(verified_points)
        unverified_cnt = total_points - verified_cnt

        drivers: List[str] = []
        maes = [p.verification_record.absolute_error for p in verified_points if p.verification_record]

        rep_mae: Optional[float] = None
        max_mae: Optional[float] = None
        if maes:
            rep_mae = float(median(maes))
            max_mae = max(maes)
            drivers.append(f"Historical verification across {verified_cnt}/{total_points} sampled points shows median MAE of {rep_mae:.1f}°C")

        if unverified_cnt > 0:
            drivers.append(f"Reference observations unavailable for {unverified_cnt} sampled points")

        # Point agreement
        conf_ranks = {
            AnalysisConfidence.INSUFFICIENT: 0,
            AnalysisConfidence.LOW: 1,
            AnalysisConfidence.MODERATE: 2,
            AnalysisConfidence.HIGH: 3,
        }
        point_confs = [conf_ranks[p.forecast_confidence] for p in point_contexts]
        avg_conf_rank = sum(point_confs) / len(point_confs)

        if total_points == 1 or verified_cnt <= 1:
            district_conf = AnalysisConfidence.LOW
            agreement = "CONSISTENT"
        elif avg_conf_rank >= 2.5:
            district_conf = AnalysisConfidence.HIGH
            agreement = "CONSISTENT"
        elif avg_conf_rank >= 1.5:
            district_conf = AnalysisConfidence.MODERATE
            agreement = "MODERATE_VARIATION"
        else:
            district_conf = AnalysisConfidence.LOW
            agreement = "HIGH_VARIATION"

        return DistrictVerificationContext(
            district_id=district_id,
            district_name=district_name,
            state_id=state_id,
            state_name=state_name,
            sampled_points_count=total_points,
            verified_points_count=verified_cnt,
            unverified_points_count=unverified_cnt,
            representative_mae=rep_mae,
            max_mae=max_mae,
            point_agreement=agreement,
            district_verification_confidence=district_conf,
            explanation_drivers=drivers,
        )
