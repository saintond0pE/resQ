"""
District-level forecast aggregation (Chapter 2, Unit 3).

Combines multiple POINT-LEVEL ForecastTemporalAssessment records that belong
to the same district. This is sampled-point synthesis, not a grid or area-coverage
model.

CRITICAL SCIENTIFIC RULE:
A single weather forecast point does not represent an entire district.
Coverage labels describe sampling availability, not percent geographic coverage.

PIPELINE DECISION:
Do not auto-run this engine from ingest_location(). Current ingestion fetches one
weather point per request. ingest_location_batch can retrieve several coordinates
but does not systematically sample a district. Callers must supply multiple
point-level temporal assessments explicitly.

DATABASE DECISION:
In-memory structured aggregation only. No new SQLite tables. Persistence would
imply operational multi-point sampling that this repository does not yet perform.

AGGREGATION STRATEGY (numeric scores, not averaged categories):
- maximum_sampled_risk  = max peak risk among unique sampled locations
  ("worst observed sampled point")
- representative_sampled_risk = median peak risk
  ("representative sampled condition")
- minimum_sampled_risk  = min peak risk
- risk_spread           = max - min
- dominant_risk_class   = most frequent peak-risk class; ties broken by severity

COVERAGE THRESHOLDS (unique rounded locations among valid points):
- NO_COVERAGE:         0 unique locations
- SINGLE_POINT:        1 unique location
- SPARSE_MULTI_POINT:  2 or 3 unique locations
- MULTI_POINT:         4 or more unique locations

SINGLE_POINT never receives HIGH spatial representation confidence.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from statistics import median
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from forecast import FORECAST_LINEAGE_TYPE_RETRIEVAL, LOCATION_PRECISION, parse_utc_datetime
from temporal import (
    AnalysisConfidence,
    DangerousWindow,
    ForecastTemporalAssessment,
    HeatEvent,
    NighttimeRecovery,
    PersistenceCategory,
)


AGGREGATION_VERSION = "1.0.0"
WEATHER_PROVENANCE = "MODEL_DERIVED"

# Unique location counts → coverage_status
SPARSE_MULTI_POINT_MIN = 2
SPARSE_MULTI_POINT_MAX = 3
MULTI_POINT_MIN = 4

# Point-agreement thresholds (peak risk score 0-100; peak times use forecast_valid_at)
AGREEMENT_CONSISTENT_SPREAD_MAX = 10.0
AGREEMENT_MODERATE_SPREAD_MAX = 25.0
AGREEMENT_CONSISTENT_CLASS_MAX = 2
AGREEMENT_MODERATE_CLASS_MAX = 3
AGREEMENT_CONSISTENT_PEAK_HOURS_MAX = 3.0

# Widespread danger: at least this many unique locations dangerous at the same valid hour
WIDESPREAD_MIN_CONCURRENT_POINTS = 2
WIDESPREAD_MIN_AFFECTED_FRACTION = 0.5

_RISK_CLASS_RANK = {
    "LOW": 1,
    "MODERATE": 2,
    "HIGH": 3,
    "VERY_HIGH": 4,
    "EXTREME": 5,
}

_CONFIDENCE_RANK = {
    AnalysisConfidence.INSUFFICIENT: 0,
    AnalysisConfidence.LOW: 1,
    AnalysisConfidence.MODERATE: 2,
    AnalysisConfidence.HIGH: 3,
}

_NIGHT_RANK = {
    NighttimeRecovery.INSUFFICIENT_DATA: 0,
    NighttimeRecovery.ADEQUATE_RECOVERY: 1,
    NighttimeRecovery.LIMITED_RECOVERY: 2,
    NighttimeRecovery.POOR_RECOVERY: 3,
    NighttimeRecovery.SEVERE_RECOVERY_FAILURE: 4,
}

_PERSISTENCE_RANK = {
    PersistenceCategory.INSUFFICIENT_DATA: 0,
    PersistenceCategory.ISOLATED: 1,
    PersistenceCategory.SHORT_DURATION: 2,
    PersistenceCategory.EXTENDED: 3,
    PersistenceCategory.MULTI_DAY: 4,
    PersistenceCategory.PROLONGED: 5,
}


class CoverageStatus(str, Enum):
    """Sampling availability. Not percent area of the district."""
    NO_COVERAGE = "NO_COVERAGE"
    SINGLE_POINT = "SINGLE_POINT"
    SPARSE_MULTI_POINT = "SPARSE_MULTI_POINT"
    MULTI_POINT = "MULTI_POINT"


class SpatialRepresentationConfidence(str, Enum):
    INSUFFICIENT = "INSUFFICIENT"
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"


class PointAgreement(str, Enum):
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    CONSISTENT = "CONSISTENT"
    MODERATE_VARIATION = "MODERATE_VARIATION"
    HIGH_VARIATION = "HIGH_VARIATION"


class DistrictConfidence(str, Enum):
    INSUFFICIENT = "INSUFFICIENT"
    LOW = "LOW"
    MODERATE = "MODERATE"
    HIGH = "HIGH"


class AggregationValidity(str, Enum):
    VALID = "VALID"
    MIXED_DISTRICT_IDENTITY = "MIXED_DISTRICT_IDENTITY"
    NO_VALID_POINTS = "NO_VALID_POINTS"


def location_key(latitude: Optional[float], longitude: Optional[float]) -> Optional[Tuple[float, float]]:
    if latitude is None or longitude is None:
        return None
    return (round(float(latitude), LOCATION_PRECISION), round(float(longitude), LOCATION_PRECISION))


def coverage_status_for_unique_count(unique_locations: int) -> CoverageStatus:
    if unique_locations <= 0:
        return CoverageStatus.NO_COVERAGE
    if unique_locations == 1:
        return CoverageStatus.SINGLE_POINT
    if unique_locations <= SPARSE_MULTI_POINT_MAX:
        return CoverageStatus.SPARSE_MULTI_POINT
    return CoverageStatus.MULTI_POINT


def _risk_class_from_score(score: Optional[float]) -> Optional[str]:
    if score is None:
        return None
    if score < 25.0:
        return "LOW"
    if score < 50.0:
        return "MODERATE"
    if score < 70.0:
        return "HIGH"
    if score < 85.0:
        return "VERY_HIGH"
    return "EXTREME"


def _dt_iso(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value)


def _window_hours(window: DangerousWindow) -> List[datetime]:
    start = parse_utc_datetime(window.start_time)
    end = parse_utc_datetime(window.end_time)
    if start is None or end is None:
        return []
    hours: List[datetime] = []
    cursor = start
    while cursor <= end:
        hours.append(cursor)
        cursor = cursor + timedelta(hours=1)
    return hours


@dataclass
class PointContribution:
    """One unique sampled location used in aggregation."""
    latitude: float
    longitude: float
    district_id: Optional[str]
    forecast_snapshot_id: Optional[str]
    retrieved_at: Optional[datetime]
    forecast_lineage_type: str
    analysis_confidence: AnalysisConfidence
    peak_risk_score: Optional[float]
    peak_risk_class: Optional[str]
    peak_risk_time: Optional[datetime]
    dangerous_hours: float
    max_consecutive_dangerous_hours: float
    persistence_category: PersistenceCategory
    nighttime_recovery: NighttimeRecovery
    hottest_night_minimum: Optional[float]
    dangerous_windows: List[DangerousWindow]
    heat_events: List[HeatEvent]
    weather_provenance: str = WEATHER_PROVENANCE


@dataclass
class DistrictHeatEvent:
    start_time: Optional[datetime] = None
    peak_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    duration_hours: Optional[float] = None
    peak_risk_score: Optional[float] = None
    peak_risk_category: Optional[str] = None
    sampled_point_participation: int = 0
    sampled_point_participation_fraction: Optional[float] = None
    escalation_status: Optional[str] = None
    nighttime_recovery: Optional[str] = None
    persistence_category: Optional[str] = None
    spatial_consistency: Optional[str] = None
    sampling_note: str = (
        "Synthesized from available sampled forecast points; not a full geographic district observation."
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "start_time": _dt_iso(self.start_time),
            "peak_time": _dt_iso(self.peak_time),
            "end_time": _dt_iso(self.end_time),
            "duration_hours": self.duration_hours,
            "peak_risk_score": self.peak_risk_score,
            "peak_risk_category": self.peak_risk_category,
            "sampled_point_participation": self.sampled_point_participation,
            "sampled_point_participation_fraction": self.sampled_point_participation_fraction,
            "escalation_status": self.escalation_status,
            "nighttime_recovery": self.nighttime_recovery,
            "persistence_category": self.persistence_category,
            "spatial_consistency": self.spatial_consistency,
            "sampling_note": self.sampling_note,
        }


@dataclass
class DistrictForecastAssessment:
    """District-level synthesis of sampled point-level temporal assessments."""

    district_id: Optional[str] = None
    district_name: Optional[str] = None
    state_id: Optional[str] = None
    state_name: Optional[str] = None

    aggregation_validity: AggregationValidity = AggregationValidity.NO_VALID_POINTS
    total_points_received: int = 0
    valid_points_used: int = 0
    invalid_points_excluded: int = 0
    unique_point_locations: int = 0
    coverage_status: CoverageStatus = CoverageStatus.NO_COVERAGE

    maximum_sampled_risk: Optional[float] = None
    representative_sampled_risk: Optional[float] = None
    minimum_sampled_risk: Optional[float] = None
    risk_spread: Optional[float] = None
    dominant_risk_class: Optional[str] = None

    point_agreement: PointAgreement = PointAgreement.INSUFFICIENT_DATA
    variation_summary: str = ""

    highest_peak_value: Optional[float] = None
    highest_peak_time: Optional[datetime] = None
    earliest_peak_time: Optional[datetime] = None
    latest_peak_time: Optional[datetime] = None
    peak_timing_spread_hours: Optional[float] = None

    any_point_dangerous: bool = False
    widespread_dangerous: bool = False
    uncertain_spatial_extent: bool = True
    earliest_dangerous_window_start: Optional[datetime] = None
    latest_dangerous_window_end: Optional[datetime] = None
    simultaneous_dangerous_hours: float = 0.0
    max_concurrent_dangerous_points: int = 0

    worst_persistence_hours: Optional[float] = None
    representative_persistence_hours: Optional[float] = None
    worst_persistence_category: Optional[str] = None
    affected_point_count: int = 0
    persistence_claim: str = ""

    worst_nighttime_recovery: Optional[str] = None
    representative_nighttime_recovery: Optional[str] = None
    nighttime_agreement: Optional[str] = None
    representative_hottest_night_minimum: Optional[float] = None

    heat_event: Optional[DistrictHeatEvent] = None

    temporal_confidence_summary: Optional[str] = None
    spatial_representation_confidence: SpatialRepresentationConfidence = (
        SpatialRepresentationConfidence.INSUFFICIENT
    )
    overall_district_confidence: DistrictConfidence = DistrictConfidence.INSUFFICIENT

    primary_findings: List[str] = field(default_factory=list)
    limitations: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    weather_provenance: str = WEATHER_PROVENANCE
    forecast_lineage_type: str = FORECAST_LINEAGE_TYPE_RETRIEVAL
    forecast_snapshot_ids: List[str] = field(default_factory=list)
    retrieved_at_values: List[str] = field(default_factory=list)
    sources: List[str] = field(default_factory=list)
    aggregation_version: str = AGGREGATION_VERSION
    calculated_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "identity": {
                "district_id": self.district_id,
                "district_name": self.district_name,
                "state_id": self.state_id,
                "state_name": self.state_name,
                "aggregation_validity": self.aggregation_validity.value,
            },
            "coverage": {
                "total_points_received": self.total_points_received,
                "valid_points_used": self.valid_points_used,
                "invalid_points_excluded": self.invalid_points_excluded,
                "unique_point_locations": self.unique_point_locations,
                "coverage_status": self.coverage_status.value,
                "coverage_definition": (
                    "Sampling availability of forecast points. "
                    "Not a geographic area percentage of the district."
                ),
            },
            "risk": {
                "maximum_sampled_risk": self.maximum_sampled_risk,
                "representative_sampled_risk": self.representative_sampled_risk,
                "minimum_sampled_risk": self.minimum_sampled_risk,
                "risk_spread": self.risk_spread,
                "dominant_risk_class": self.dominant_risk_class,
                "maximum_sampled_risk_meaning": "worst observed sampled point",
                "representative_sampled_risk_meaning": "median peak risk among unique sampled locations",
            },
            "spatial_consistency": {
                "point_agreement": self.point_agreement.value,
                "variation_summary": self.variation_summary,
            },
            "peak": {
                "highest_peak_value": self.highest_peak_value,
                "highest_peak_time": _dt_iso(self.highest_peak_time),
                "earliest_peak_time": _dt_iso(self.earliest_peak_time),
                "latest_peak_time": _dt_iso(self.latest_peak_time),
                "peak_timing_spread_hours": self.peak_timing_spread_hours,
                "time_field": "forecast_valid_at",
            },
            "danger": {
                "any_point_dangerous": self.any_point_dangerous,
                "widespread_dangerous": self.widespread_dangerous,
                "uncertain_spatial_extent": self.uncertain_spatial_extent,
                "earliest_dangerous_window_start": _dt_iso(self.earliest_dangerous_window_start),
                "latest_dangerous_window_end": _dt_iso(self.latest_dangerous_window_end),
                "simultaneous_dangerous_hours": self.simultaneous_dangerous_hours,
                "max_concurrent_dangerous_points": self.max_concurrent_dangerous_points,
            },
            "persistence": {
                "worst_persistence_hours": self.worst_persistence_hours,
                "representative_persistence_hours": self.representative_persistence_hours,
                "worst_persistence_category": self.worst_persistence_category,
                "affected_point_count": self.affected_point_count,
                "persistence_claim": self.persistence_claim,
            },
            "nighttime": {
                "worst_recovery": self.worst_nighttime_recovery,
                "representative_recovery": self.representative_nighttime_recovery,
                "agreement": self.nighttime_agreement,
                "representative_hottest_night_minimum": self.representative_hottest_night_minimum,
                "timezone_note": "IST (UTC+5:30) nighttime window 22:00-06:00; environmental analysis only",
            },
            "heat_event": self.heat_event.to_dict() if self.heat_event else None,
            "confidence": {
                "temporal_confidence_summary": self.temporal_confidence_summary,
                "spatial_representation_confidence": self.spatial_representation_confidence.value,
                "overall_district_confidence": self.overall_district_confidence.value,
            },
            "explainability": {
                "primary_findings": self.primary_findings,
                "limitations": self.limitations,
                "warnings": self.warnings,
            },
            "metadata": {
                "weather_provenance": self.weather_provenance,
                "forecast_lineage_type": self.forecast_lineage_type,
                "forecast_snapshot_ids": self.forecast_snapshot_ids,
                "retrieved_at_values": self.retrieved_at_values,
                "sources": self.sources,
                "aggregation_version": self.aggregation_version,
                "calculated_at": _dt_iso(self.calculated_at),
            },
        }


class DistrictAggregationEngine:
    """Aggregate point-level temporal assessments for one district."""

    @classmethod
    def aggregate(
        cls,
        assessments: Sequence[ForecastTemporalAssessment],
        *,
        district_id: Optional[str] = None,
        district_name: Optional[str] = None,
        state_id: Optional[str] = None,
        state_name: Optional[str] = None,
    ) -> DistrictForecastAssessment:
        now = datetime.now(timezone.utc)
        received = list(assessments)
        result = DistrictForecastAssessment(
            district_id=district_id,
            district_name=district_name,
            state_id=state_id,
            state_name=state_name,
            total_points_received=len(received),
            calculated_at=now,
            weather_provenance=WEATHER_PROVENANCE,
            forecast_lineage_type=FORECAST_LINEAGE_TYPE_RETRIEVAL,
        )

        district_ids = {a.district_id for a in received if a.district_id}
        if district_id:
            conflicting = {did for did in district_ids if did != district_id}
            if conflicting:
                return cls._invalid_mixed(result, received, extra_ids=conflicting)
        elif len(district_ids) > 1:
            return cls._invalid_mixed(result, received, extra_ids=district_ids)

        inferred_id = district_id or (next(iter(district_ids)) if len(district_ids) == 1 else None)
        result.district_id = inferred_id

        valid_raw: List[ForecastTemporalAssessment] = []
        excluded = 0
        for assessment in received:
            if not cls._is_valid_point(assessment, inferred_id):
                excluded += 1
                continue
            valid_raw.append(assessment)

        result.invalid_points_excluded = excluded
        unique_map = cls._collapse_unique_locations(valid_raw)
        contributions = list(unique_map.values())
        result.valid_points_used = len(contributions)
        result.unique_point_locations = len(contributions)
        result.coverage_status = coverage_status_for_unique_count(len(contributions))

        identity_source = valid_raw[0] if valid_raw else None
        if identity_source is not None:
            result.district_name = district_name or identity_source.district_name
            result.state_id = state_id or identity_source.state_id
            result.state_name = state_name or identity_source.state_name
            if result.district_id is None:
                result.district_id = identity_source.district_id

        result.forecast_snapshot_ids = sorted(
            {c.forecast_snapshot_id for c in contributions if c.forecast_snapshot_id}
        )
        result.retrieved_at_values = sorted(
            {
                iso
                for iso in (_dt_iso(c.retrieved_at) for c in contributions)
                if iso is not None
            }
        )
        result.sources = sorted({a.source for a in valid_raw if a.source})

        if not contributions:
            result.aggregation_validity = AggregationValidity.NO_VALID_POINTS
            result.uncertain_spatial_extent = True
            result.spatial_representation_confidence = SpatialRepresentationConfidence.INSUFFICIENT
            result.overall_district_confidence = DistrictConfidence.INSUFFICIENT
            result.temporal_confidence_summary = "INSUFFICIENT"
            cls._attach_explanations(result, contributions)
            return result

        result.aggregation_validity = AggregationValidity.VALID
        cls._aggregate_risk(result, contributions)
        cls._aggregate_agreement(result, contributions)
        cls._aggregate_peaks(result, contributions)
        cls._aggregate_danger(result, contributions)
        cls._aggregate_persistence(result, contributions)
        cls._aggregate_nighttime(result, contributions)
        cls._aggregate_heat_event(result, contributions)
        cls._aggregate_confidence(result, contributions)
        cls._attach_explanations(result, contributions)
        return result

    @classmethod
    def _invalid_mixed(
        cls,
        result: DistrictForecastAssessment,
        received: Sequence[ForecastTemporalAssessment],
        extra_ids: Iterable[str],
    ) -> DistrictForecastAssessment:
        result.aggregation_validity = AggregationValidity.MIXED_DISTRICT_IDENTITY
        result.valid_points_used = 0
        result.invalid_points_excluded = len(received)
        result.unique_point_locations = 0
        result.coverage_status = CoverageStatus.NO_COVERAGE
        result.uncertain_spatial_extent = True
        result.spatial_representation_confidence = SpatialRepresentationConfidence.INSUFFICIENT
        result.overall_district_confidence = DistrictConfidence.INSUFFICIENT
        result.warnings.append(
            "Points contain conflicting district identities and were not merged: "
            + ", ".join(sorted(str(x) for x in extra_ids))
        )
        result.limitations.append(
            "District aggregation requires a single district_id. Mixed identities are rejected."
        )
        result.primary_findings.append(
            "Aggregation is invalid because sampled points belong to more than one district."
        )
        return result

    @classmethod
    def _is_valid_point(
        cls,
        assessment: ForecastTemporalAssessment,
        expected_district_id: Optional[str],
    ) -> bool:
        if assessment.analysis_confidence == AnalysisConfidence.INSUFFICIENT:
            return False
        if location_key(assessment.latitude, assessment.longitude) is None:
            return False
        if expected_district_id and assessment.district_id and assessment.district_id != expected_district_id:
            return False
        if expected_district_id and not assessment.district_id:
            return False
        if not expected_district_id and not assessment.district_id:
            return False
        return True

    @classmethod
    def _collapse_unique_locations(
        cls,
        assessments: Sequence[ForecastTemporalAssessment],
    ) -> Dict[Tuple[float, float], PointContribution]:
        grouped: Dict[Tuple[float, float], List[ForecastTemporalAssessment]] = {}
        for assessment in assessments:
            key = location_key(assessment.latitude, assessment.longitude)
            if key is None:
                continue
            grouped.setdefault(key, []).append(assessment)

        unique: Dict[Tuple[float, float], PointContribution] = {}
        for key, group in grouped.items():
            chosen = max(
                group,
                key=lambda a: (
                    (a.peak_risk.peak_value if a.peak_risk and a.peak_risk.peak_value is not None else -1.0),
                    a.retrieved_at or datetime.min.replace(tzinfo=timezone.utc),
                ),
            )
            peak_score = chosen.peak_risk.peak_value if chosen.peak_risk else None
            peak_class = chosen.peak_risk.category if chosen.peak_risk else _risk_class_from_score(peak_score)
            peak_time = chosen.peak_risk.peak_time if chosen.peak_risk else None
            unique[key] = PointContribution(
                latitude=key[0],
                longitude=key[1],
                district_id=chosen.district_id,
                forecast_snapshot_id=chosen.forecast_snapshot_id,
                retrieved_at=chosen.retrieved_at,
                forecast_lineage_type=chosen.forecast_lineage_type or FORECAST_LINEAGE_TYPE_RETRIEVAL,
                analysis_confidence=chosen.analysis_confidence,
                peak_risk_score=peak_score,
                peak_risk_class=peak_class,
                peak_risk_time=parse_utc_datetime(peak_time) if peak_time else None,
                dangerous_hours=float(chosen.dangerous_hours or 0),
                max_consecutive_dangerous_hours=float(chosen.max_consecutive_dangerous_hours or 0),
                persistence_category=chosen.persistence_category,
                nighttime_recovery=chosen.nighttime_analysis.assessment,
                hottest_night_minimum=chosen.nighttime_analysis.hottest_night_minimum,
                dangerous_windows=list(chosen.dangerous_windows or []),
                heat_events=list(chosen.detected_events or []),
            )
        return unique

    @classmethod
    def _aggregate_risk(
        cls,
        result: DistrictForecastAssessment,
        contributions: Sequence[PointContribution],
    ) -> None:
        scores = [c.peak_risk_score for c in contributions if c.peak_risk_score is not None]
        if not scores:
            return
        result.maximum_sampled_risk = max(scores)
        result.minimum_sampled_risk = min(scores)
        result.representative_sampled_risk = float(median(scores))
        result.risk_spread = result.maximum_sampled_risk - result.minimum_sampled_risk

        classes = [c.peak_risk_class or _risk_class_from_score(c.peak_risk_score) for c in contributions]
        classes = [c for c in classes if c]
        if classes:
            counts: Dict[str, int] = {}
            for name in classes:
                counts[name] = counts.get(name, 0) + 1
            result.dominant_risk_class = max(
                counts.keys(),
                key=lambda name: (counts[name], _RISK_CLASS_RANK.get(name, 0)),
            )

    @classmethod
    def _aggregate_agreement(
        cls,
        result: DistrictForecastAssessment,
        contributions: Sequence[PointContribution],
    ) -> None:
        scored = [c for c in contributions if c.peak_risk_score is not None]
        if len(contributions) < 2 or len(scored) < 2:
            result.point_agreement = PointAgreement.INSUFFICIENT_DATA
            result.variation_summary = (
                "Insufficient unique sampled locations to assess point agreement."
            )
            return

        spread = result.risk_spread if result.risk_spread is not None else 0.0
        classes = {c.peak_risk_class or _risk_class_from_score(c.peak_risk_score) for c in scored}
        classes.discard(None)
        times = [c.peak_risk_time for c in scored if c.peak_risk_time is not None]
        peak_spread = None
        if len(times) >= 2:
            peak_spread = (max(times) - min(times)).total_seconds() / 3600.0

        class_count = len(classes)
        timing_ok = peak_spread is None or peak_spread <= AGREEMENT_CONSISTENT_PEAK_HOURS_MAX

        if (
            spread <= AGREEMENT_CONSISTENT_SPREAD_MAX
            and class_count <= AGREEMENT_CONSISTENT_CLASS_MAX
            and timing_ok
        ):
            result.point_agreement = PointAgreement.CONSISTENT
            result.variation_summary = (
                f"Sampled forecast points agree: peak-risk spread {spread:.1f}, "
                f"{class_count} risk class(es)."
            )
        elif (
            spread <= AGREEMENT_MODERATE_SPREAD_MAX
            and class_count <= AGREEMENT_MODERATE_CLASS_MAX
        ):
            result.point_agreement = PointAgreement.MODERATE_VARIATION
            result.variation_summary = (
                f"Moderate variation across sampled forecast points: "
                f"peak-risk spread {spread:.1f}, {class_count} risk class(es)."
            )
        else:
            result.point_agreement = PointAgreement.HIGH_VARIATION
            result.variation_summary = (
                f"High variation across sampled forecast points: "
                f"peak-risk spread {spread:.1f}, {class_count} risk class(es)."
            )
        if peak_spread is not None:
            result.variation_summary += f" Peak timing spread {peak_spread:.1f} hours (forecast_valid_at)."

    @classmethod
    def _aggregate_peaks(
        cls,
        result: DistrictForecastAssessment,
        contributions: Sequence[PointContribution],
    ) -> None:
        peaked = [c for c in contributions if c.peak_risk_score is not None]
        if not peaked:
            return
        highest = max(peaked, key=lambda c: c.peak_risk_score or -1.0)
        result.highest_peak_value = highest.peak_risk_score
        result.highest_peak_time = highest.peak_risk_time
        times = [c.peak_risk_time for c in peaked if c.peak_risk_time is not None]
        if times:
            result.earliest_peak_time = min(times)
            result.latest_peak_time = max(times)
            result.peak_timing_spread_hours = (
                (result.latest_peak_time - result.earliest_peak_time).total_seconds() / 3600.0
            )

    @classmethod
    def _aggregate_danger(
        cls,
        result: DistrictForecastAssessment,
        contributions: Sequence[PointContribution],
    ) -> None:
        dangerous = [c for c in contributions if c.dangerous_hours > 0 or c.dangerous_windows]
        result.any_point_dangerous = len(dangerous) > 0
        result.affected_point_count = len(dangerous)

        starts = []
        ends = []
        hour_counts: Dict[datetime, int] = {}
        for contrib in dangerous:
            for window in contrib.dangerous_windows:
                if window.start_time:
                    starts.append(parse_utc_datetime(window.start_time))
                if window.end_time:
                    ends.append(parse_utc_datetime(window.end_time))
                for hour in _window_hours(window):
                    hour_counts[hour] = hour_counts.get(hour, 0) + 1

        starts = [s for s in starts if s]
        ends = [e for e in ends if e]
        if starts:
            result.earliest_dangerous_window_start = min(starts)
        if ends:
            result.latest_dangerous_window_end = max(ends)

        simultaneous = [hour for hour, count in hour_counts.items() if count >= WIDESPREAD_MIN_CONCURRENT_POINTS]
        result.simultaneous_dangerous_hours = float(len(simultaneous))
        result.max_concurrent_dangerous_points = max(hour_counts.values(), default=0)

        unique_n = len(contributions)
        affected_fraction = (len(dangerous) / unique_n) if unique_n else 0.0
        result.widespread_dangerous = (
            unique_n >= SPARSE_MULTI_POINT_MIN
            and result.max_concurrent_dangerous_points >= WIDESPREAD_MIN_CONCURRENT_POINTS
            and affected_fraction >= WIDESPREAD_MIN_AFFECTED_FRACTION
            and len(simultaneous) > 0
        )

        result.uncertain_spatial_extent = (
            result.coverage_status in {
                CoverageStatus.NO_COVERAGE,
                CoverageStatus.SINGLE_POINT,
                CoverageStatus.SPARSE_MULTI_POINT,
            }
            or result.point_agreement == PointAgreement.HIGH_VARIATION
        )

    @classmethod
    def _aggregate_persistence(
        cls,
        result: DistrictForecastAssessment,
        contributions: Sequence[PointContribution],
    ) -> None:
        hours = [c.max_consecutive_dangerous_hours for c in contributions]
        if hours:
            result.worst_persistence_hours = max(hours)
            result.representative_persistence_hours = float(median(hours))
        worst_cat = max(
            contributions,
            key=lambda c: _PERSISTENCE_RANK.get(c.persistence_category, 0),
        )
        result.worst_persistence_category = worst_cat.persistence_category.value

        affected = result.affected_point_count
        unique_n = len(contributions)
        if unique_n <= 1:
            result.persistence_claim = (
                "Persistence describes the single sampled forecast location only; "
                "it is not a district-wide persistence claim."
            )
        elif affected == 0:
            result.persistence_claim = "No sampled forecast location showed dangerous-hour persistence."
        elif affected < unique_n:
            result.persistence_claim = (
                f"{affected} of {unique_n} sampled locations showed dangerous persistence; "
                "this is not converted into a whole-district prolonged-heat claim."
            )
        else:
            result.persistence_claim = (
                f"All {unique_n} sampled locations showed dangerous persistence. "
                "This remains a sampled-point finding, not complete district coverage."
            )

    @classmethod
    def _aggregate_nighttime(
        cls,
        result: DistrictForecastAssessment,
        contributions: Sequence[PointContribution],
    ) -> None:
        usable = [
            c for c in contributions
            if c.nighttime_recovery != NighttimeRecovery.INSUFFICIENT_DATA
        ]
        pool = usable or list(contributions)
        worst = max(pool, key=lambda c: _NIGHT_RANK.get(c.nighttime_recovery, 0))
        result.worst_nighttime_recovery = worst.nighttime_recovery.value

        minima = [c.hottest_night_minimum for c in usable if c.hottest_night_minimum is not None]
        if minima:
            result.representative_hottest_night_minimum = float(median(minima))
        assessments = [c.nighttime_recovery for c in usable]
        if assessments:
            counts: Dict[NighttimeRecovery, int] = {}
            for item in assessments:
                counts[item] = counts.get(item, 0) + 1
            result.representative_nighttime_recovery = max(
                counts.keys(),
                key=lambda name: (counts[name], _NIGHT_RANK.get(name, 0)),
            ).value
            unique_assessments = set(assessments)
            if len(unique_assessments) <= 1:
                result.nighttime_agreement = PointAgreement.CONSISTENT.value
            elif len(unique_assessments) == 2:
                result.nighttime_agreement = PointAgreement.MODERATE_VARIATION.value
            else:
                result.nighttime_agreement = PointAgreement.HIGH_VARIATION.value
        else:
            result.representative_nighttime_recovery = NighttimeRecovery.INSUFFICIENT_DATA.value
            result.nighttime_agreement = PointAgreement.INSUFFICIENT_DATA.value

    @classmethod
    def _aggregate_heat_event(
        cls,
        result: DistrictForecastAssessment,
        contributions: Sequence[PointContribution],
    ) -> None:
        events: List[HeatEvent] = []
        participating = 0
        for contrib in contributions:
            if contrib.heat_events:
                participating += 1
                events.extend(contrib.heat_events)
        if not events:
            return
        starts = [e.start_time for e in events if e.start_time]
        ends = [e.end_time for e in events if e.end_time]
        peak_event = max(
            events,
            key=lambda e: e.peak_risk_score if e.peak_risk_score is not None else -1.0,
        )
        duration = None
        if starts and ends:
            duration = (max(ends) - min(starts)).total_seconds() / 3600.0
        unique_n = len(contributions)
        result.heat_event = DistrictHeatEvent(
            start_time=min(starts) if starts else None,
            peak_time=peak_event.peak_time,
            end_time=max(ends) if ends else None,
            duration_hours=duration,
            peak_risk_score=peak_event.peak_risk_score,
            peak_risk_category=peak_event.peak_risk_category,
            sampled_point_participation=participating,
            sampled_point_participation_fraction=(participating / unique_n) if unique_n else None,
            escalation_status=peak_event.escalation_status.value if peak_event.escalation_status else None,
            nighttime_recovery=result.worst_nighttime_recovery,
            persistence_category=result.worst_persistence_category,
            spatial_consistency=result.point_agreement.value,
        )

    @classmethod
    def _aggregate_confidence(
        cls,
        result: DistrictForecastAssessment,
        contributions: Sequence[PointContribution],
    ) -> None:
        temporal_values = [c.analysis_confidence for c in contributions]
        lowest = min(temporal_values, key=lambda c: _CONFIDENCE_RANK.get(c, 0))
        highest = max(temporal_values, key=lambda c: _CONFIDENCE_RANK.get(c, 0))
        if lowest == highest:
            result.temporal_confidence_summary = lowest.value
        else:
            result.temporal_confidence_summary = f"{lowest.value}_TO_{highest.value}"

        unique_n = len(contributions)
        agreement = result.point_agreement
        coverage = result.coverage_status

        if unique_n <= 0:
            spatial = SpatialRepresentationConfidence.INSUFFICIENT
        elif unique_n == 1:
            spatial = SpatialRepresentationConfidence.LOW
        elif unique_n <= SPARSE_MULTI_POINT_MAX:
            if agreement == PointAgreement.HIGH_VARIATION:
                spatial = SpatialRepresentationConfidence.LOW
            else:
                spatial = SpatialRepresentationConfidence.MODERATE
        else:
            if agreement == PointAgreement.CONSISTENT and _CONFIDENCE_RANK[lowest] >= _CONFIDENCE_RANK[AnalysisConfidence.MODERATE]:
                spatial = SpatialRepresentationConfidence.HIGH
            else:
                spatial = SpatialRepresentationConfidence.MODERATE

        result.spatial_representation_confidence = spatial

        # High temporal confidence cannot compensate for poor spatial coverage.
        if spatial == SpatialRepresentationConfidence.INSUFFICIENT:
            overall = DistrictConfidence.INSUFFICIENT
        elif coverage == CoverageStatus.SINGLE_POINT:
            overall = DistrictConfidence.LOW
        elif spatial == SpatialRepresentationConfidence.LOW:
            overall = DistrictConfidence.LOW
        elif spatial == SpatialRepresentationConfidence.MODERATE:
            overall = DistrictConfidence.MODERATE
        elif lowest == AnalysisConfidence.LOW:
            overall = DistrictConfidence.MODERATE
        else:
            overall = DistrictConfidence.HIGH

        result.overall_district_confidence = overall

    @classmethod
    def _attach_explanations(
        cls,
        result: DistrictForecastAssessment,
        contributions: Sequence[PointContribution],
    ) -> None:
        n_unique = result.unique_point_locations
        findings: List[str] = []
        limitations: List[str] = list(result.limitations)
        warnings: List[str] = list(result.warnings)

        findings.append(
            f"Assessment used {result.valid_points_used} valid sampled location(s) "
            f"from {result.total_points_received} received point assessment(s); "
            f"{result.invalid_points_excluded} excluded."
        )

        if result.coverage_status == CoverageStatus.NO_COVERAGE:
            findings.append("No valid sampled forecast locations were available for this district.")
        elif result.coverage_status == CoverageStatus.SINGLE_POINT:
            findings.append(
                "Assessment is based on one sampled forecast location and should not be interpreted "
                "as complete district-wide spatial coverage."
            )
        elif result.coverage_status == CoverageStatus.SPARSE_MULTI_POINT:
            findings.append(
                f"{n_unique} sampled forecast locations provide sparse multi-point sampling, "
                "not complete district-wide spatial coverage."
            )
        else:
            findings.append(
                f"{n_unique} sampled forecast locations provide multi-point sampling. "
                "This still is not a grid or area-coverage estimate."
            )

        if result.point_agreement == PointAgreement.HIGH_VARIATION:
            findings.append(result.variation_summary or "Sampled forecast points show high variation.")
        elif result.point_agreement == PointAgreement.CONSISTENT and n_unique >= 2:
            findings.append(result.variation_summary)
        elif result.point_agreement == PointAgreement.MODERATE_VARIATION:
            findings.append(result.variation_summary)

        if result.any_point_dangerous and result.coverage_status == CoverageStatus.SINGLE_POINT:
            findings.append(
                "Dangerous conditions were detected at the single sampled location; "
                "district-wide dangerous heat is not claimed."
            )
        elif result.widespread_dangerous:
            findings.append(
                f"{result.max_concurrent_dangerous_points} sampled points show overlapping dangerous "
                f"forecast windows ({result.simultaneous_dangerous_hours:.0f} simultaneous hour(s))."
            )
        elif result.any_point_dangerous:
            findings.append(
                "At least one sampled forecast location is dangerous; overlapping multi-point "
                "danger is not established."
            )

        if result.aggregation_validity == AggregationValidity.MIXED_DISTRICT_IDENTITY:
            findings.append("Points were not silently merged across districts.")

        limitations.append(
            "Weather inputs are MODEL_DERIVED forecast values, not station observations."
        )
        limitations.append(
            "Forecast lineage is RETRIEVAL lineage, not meteorological model-run identity."
        )
        limitations.append(
            "No grid sampling system exists; unique_point_locations is a count of sampled "
            "model points, not percent geographic coverage."
        )
        limitations.append(
            "Peak and danger times use forecast_valid_at. retrieved_at is retrieval time only."
        )
        limitations.append(
            "Nighttime recovery is IST environmental cooling analysis, not physiological monitoring."
        )
        if result.uncertain_spatial_extent:
            limitations.append(
                "District-wide spatial extent is uncertain given current sampled-point coverage."
            )
        if result.persistence_claim:
            limitations.append(result.persistence_claim)

        if result.spatial_representation_confidence != SpatialRepresentationConfidence.HIGH:
            warnings.append(
                "Spatial representation confidence is limited by sampled-point coverage; "
                "high point-level temporal confidence does not imply district-wide coverage."
            )
        if result.coverage_status == CoverageStatus.SINGLE_POINT:
            warnings.append("SINGLE_POINT coverage cannot receive HIGH spatial representation confidence.")

        result.primary_findings = [item for item in findings if item]
        result.limitations = limitations
        result.warnings = warnings


def group_assessments_by_district(
    assessments: Sequence[ForecastTemporalAssessment],
) -> Dict[str, List[ForecastTemporalAssessment]]:
    """Group point assessments by district_id. Assessments without district_id are omitted."""
    grouped: Dict[str, List[ForecastTemporalAssessment]] = {}
    for assessment in assessments:
        if not assessment.district_id:
            continue
        grouped.setdefault(assessment.district_id, []).append(assessment)
    return grouped
