"""
State-Level Spatial Intelligence & Coverage Aggregation (Chapter 2, Unit 6).

Aggregates district-level heat-risk intelligence to the State/UT administrative level.
Answers:
- Which districts in a state are experiencing the highest heat risk?
- How many sampled districts are affected and how widespread is elevated risk?
- What is the overall state-level risk context and which districts are driving it?
- How much of the state is represented by available data (geographic coverage)
  vs how confident are we in that picture (confidence)?

IMPORTANT SCIENTIFIC & ARCHITECTURAL PRINCIPLES:
- RESQ_SCORE remains unchanged (0-100 universal operational score). State aggregation
  contextualizes and summarizes district-level intelligence without creating a competing score.
- State-level risk metrics are computed STRICTLY over analyzed districts.
- Unavailable districts are explicitly marked UNAVAILABLE and NEVER treated as zero/low risk.
- Geographic coverage is a data availability metric, NOT accuracy or forecast confidence.
- Population-weighted score is computed ONLY if valid positive population is available
  for all analyzed districts; otherwise falls back to unweighted median.
- Does NOT claim state-wide coverage unless all districts are analyzed.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from statistics import median
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from spatial import District, SpatialRegistry, get_spatial_registry
from district_aggregation import DistrictForecastAssessment


STATE_AGGREGATION_VERSION = "1.0.0"

# Risk threshold constants (aligned with project's RiskCategory: LOW < 25, MODERATE < 50, HIGH < 70, VERY_HIGH < 85, EXTREME >= 85)
RISK_THRESHOLD_HIGH = 50.0
RISK_THRESHOLD_VERY_HIGH = 70.0
RISK_THRESHOLD_EXTREME = 85.0


class DistrictAvailability(str, Enum):
    """Availability status of district-level analysis."""
    ANALYZED = "ANALYZED"
    UNAVAILABLE = "UNAVAILABLE"
    INVALID = "INVALID"
    OUTSIDE_COVERAGE = "OUTSIDE_COVERAGE"


class SpatialPattern(str, Enum):
    """Broad state-wide spatial pattern of heat risk across analyzed districts."""
    NO_DATA = "NO_DATA"
    ISOLATED_HOTSPOT = "ISOLATED_HOTSPOT"
    WIDESPREAD_ELEVATED_RISK = "WIDESPREAD_ELEVATED_RISK"
    CLUSTERED_HIGH_RISK = "CLUSTERED_HIGH_RISK"
    MIXED_CONDITIONS = "MIXED_CONDITIONS"
    GENERALLY_LOW_RISK = "GENERALLY_LOW_RISK"


def _risk_category_from_score(score: Optional[float]) -> Optional[str]:
    """Assigns standard risk category from a 0-100 RESQ_SCORE."""
    if score is None:
        return None
    if score < 25.0:
        return "LOW"
    elif score < 50.0:
        return "MODERATE"
    elif score < 70.0:
        return "HIGH"
    elif score < 85.0:
        return "VERY_HIGH"
    else:
        return "EXTREME"


@dataclass
class DistrictAnalysisInput:
    """Standardized district result consumed by the state aggregation engine."""
    district_id: str
    state_id: str
    district_name: Optional[str] = None
    state_name: Optional[str] = None
    resq_score: Optional[float] = None
    risk_category: Optional[str] = None
    availability: DistrictAvailability = DistrictAvailability.ANALYZED
    point_count: int = 0
    spatial_confidence: Optional[str] = None
    temporal_confidence: Optional[str] = None
    forecast_confidence: Optional[str] = None
    historical_confidence: Optional[str] = None
    historical_above_normal: Optional[bool] = None
    historical_anomaly: Optional[float] = None
    is_rising_risk: bool = False
    is_rapidly_rising_risk: bool = False
    has_persistent_event: bool = False
    has_dangerous_window: bool = False
    has_poor_nighttime_recovery: bool = False
    population: Optional[float] = None
    primary_drivers: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        # Auto-compute risk category from score if not provided
        if self.resq_score is not None and not self.risk_category:
            self.risk_category = _risk_category_from_score(self.resq_score)
        # If score is None and availability is ANALYZED, mark as UNAVAILABLE or INVALID
        if self.resq_score is None and self.availability == DistrictAvailability.ANALYZED:
            self.availability = DistrictAvailability.UNAVAILABLE

    def to_dict(self) -> Dict[str, Any]:
        return {
            "district_id": self.district_id,
            "district_name": self.district_name,
            "state_id": self.state_id,
            "state_name": self.state_name,
            "resq_score": round(self.resq_score, 1) if self.resq_score is not None else None,
            "risk_category": self.risk_category,
            "availability": self.availability.value,
            "point_count": self.point_count,
            "spatial_confidence": self.spatial_confidence,
            "temporal_confidence": self.temporal_confidence,
            "forecast_confidence": self.forecast_confidence,
            "historical_confidence": self.historical_confidence,
            "historical_above_normal": self.historical_above_normal,
            "historical_anomaly": round(self.historical_anomaly, 2) if self.historical_anomaly is not None else None,
            "is_rising_risk": self.is_rising_risk,
            "is_rapidly_rising_risk": self.is_rapidly_rising_risk,
            "has_persistent_event": self.has_persistent_event,
            "has_dangerous_window": self.has_dangerous_window,
            "has_poor_nighttime_recovery": self.has_poor_nighttime_recovery,
            "population": self.population,
            "primary_drivers": self.primary_drivers,
            "metadata": self.metadata,
        }


@dataclass
class CoverageMetrics:
    """Geographic data coverage metrics for the state. NOT confidence or accuracy."""
    total_districts: int
    analyzed_districts: int
    unavailable_districts: int
    invalid_districts: int
    coverage_ratio: float
    coverage_percentage: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_districts": self.total_districts,
            "analyzed_districts": self.analyzed_districts,
            "unavailable_districts": self.unavailable_districts,
            "invalid_districts": self.invalid_districts,
            "coverage_ratio": round(self.coverage_ratio, 4),
            "coverage_percentage": round(self.coverage_percentage, 1),
            "note": (
                "District data coverage represents the fraction of districts with evaluated data. "
                "It is NOT forecast accuracy or statistical confidence."
            ),
        }


@dataclass
class StateRiskDistribution:
    """Count of analyzed districts across risk bands."""
    low_count: int = 0
    moderate_count: int = 0
    high_count: int = 0
    very_high_count: int = 0
    extreme_count: int = 0

    def to_dict(self) -> Dict[str, int]:
        return {
            "low_count": self.low_count,
            "moderate_count": self.moderate_count,
            "high_count": self.high_count,
            "very_high_count": self.very_high_count,
            "extreme_count": self.extreme_count,
        }


@dataclass
class StateRiskSummary:
    """Statistical summary of RESQ scores across analyzed districts."""
    representative_resq_score: Optional[float]
    representative_score_method: str  # "POPULATION_WEIGHTED" or "DISTRICT_MEDIAN_UNWEIGHTED" or "NO_DATA"
    maximum_resq_score: Optional[float]
    median_resq_score: Optional[float]
    minimum_resq_score: Optional[float]
    mean_resq_score: Optional[float]
    score_spread: Optional[float]
    is_population_weighted: bool
    population_weighting_note: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "representative_resq_score": round(self.representative_resq_score, 1) if self.representative_resq_score is not None else None,
            "representative_score_method": self.representative_score_method,
            "maximum_resq_score": round(self.maximum_resq_score, 1) if self.maximum_resq_score is not None else None,
            "median_resq_score": round(self.median_resq_score, 1) if self.median_resq_score is not None else None,
            "minimum_resq_score": round(self.minimum_resq_score, 1) if self.minimum_resq_score is not None else None,
            "mean_resq_score": round(self.mean_resq_score, 1) if self.mean_resq_score is not None else None,
            "score_spread": round(self.score_spread, 1) if self.score_spread is not None else None,
            "is_population_weighted": self.is_population_weighted,
            "population_weighting_note": self.population_weighting_note,
        }


@dataclass
class StateSeverity:
    """State-level severity indicators based on district conditions."""
    high_plus_count: int
    high_plus_fraction: Optional[float]
    very_high_plus_count: int
    very_high_plus_fraction: Optional[float]
    extreme_count: int
    extreme_fraction: Optional[float]
    population_exposed_high_plus: Optional[float] = None
    population_exposed_very_high_plus: Optional[float] = None
    population_exposed_extreme: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "high_plus_count": self.high_plus_count,
            "high_plus_fraction": round(self.high_plus_fraction, 4) if self.high_plus_fraction is not None else None,
            "very_high_plus_count": self.very_high_plus_count,
            "very_high_plus_fraction": round(self.very_high_plus_fraction, 4) if self.very_high_plus_fraction is not None else None,
            "extreme_count": self.extreme_count,
            "extreme_fraction": round(self.extreme_fraction, 4) if self.extreme_fraction is not None else None,
            "population_exposed_high_plus": self.population_exposed_high_plus,
            "population_exposed_very_high_plus": self.population_exposed_very_high_plus,
            "population_exposed_extreme": self.population_exposed_extreme,
        }


@dataclass
class StateTemporalSummary:
    """Summary of temporal risk evolution across analyzed districts."""
    rising_count: int = 0
    rapidly_rising_count: int = 0
    persistent_event_count: int = 0
    dangerous_window_count: int = 0
    poor_nighttime_recovery_count: int = 0

    def to_dict(self) -> Dict[str, int]:
        return {
            "rising_count": self.rising_count,
            "rapidly_rising_count": self.rapidly_rising_count,
            "persistent_event_count": self.persistent_event_count,
            "dangerous_window_count": self.dangerous_window_count,
            "poor_nighttime_recovery_count": self.poor_nighttime_recovery_count,
        }


@dataclass
class StateHistoricalSummary:
    """Summary of historical climatology anomalies across analyzed districts."""
    above_normal_count: int = 0
    historical_context_available_count: int = 0
    above_normal_fraction: Optional[float] = None
    strongest_anomaly: Optional[float] = None
    representative_anomaly: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "above_normal_count": self.above_normal_count,
            "historical_context_available_count": self.historical_context_available_count,
            "above_normal_fraction": round(self.above_normal_fraction, 4) if self.above_normal_fraction is not None else None,
            "strongest_anomaly": round(self.strongest_anomaly, 2) if self.strongest_anomaly is not None else None,
            "representative_anomaly": round(self.representative_anomaly, 2) if self.representative_anomaly is not None else None,
        }


@dataclass
class StateForecastConfidenceSummary:
    """Distribution of forecast verification confidence across analyzed districts."""
    high_confidence_count: int = 0
    moderate_confidence_count: int = 0
    low_confidence_count: int = 0
    insufficient_confidence_count: int = 0

    def to_dict(self) -> Dict[str, int]:
        return {
            "high_confidence_count": self.high_confidence_count,
            "moderate_confidence_count": self.moderate_confidence_count,
            "low_confidence_count": self.low_confidence_count,
            "insufficient_confidence_count": self.insufficient_confidence_count,
        }


@dataclass
class StateAggregationResult:
    """Comprehensive state-level spatial intelligence and coverage aggregation result."""
    state_id: str
    state_name: str
    analysis_timestamp: datetime
    coverage: CoverageMetrics
    risk_distribution: StateRiskDistribution
    risk_summary: StateRiskSummary
    severity: StateSeverity
    spatial_pattern: SpatialPattern
    hotspots: List[DistrictAnalysisInput]
    temporal: StateTemporalSummary
    historical: StateHistoricalSummary
    forecast_confidence: StateForecastConfidenceSummary
    component_confidences: Dict[str, str]
    explanation_drivers: List[str]
    all_district_statuses: Dict[str, str]
    aggregation_version: str = STATE_AGGREGATION_VERSION

    def to_dict(self) -> Dict[str, Any]:
        return {
            "state_id": self.state_id,
            "state_name": self.state_name,
            "analysis_timestamp": self.analysis_timestamp.isoformat(),
            "coverage": self.coverage.to_dict(),
            "risk_distribution": self.risk_distribution.to_dict(),
            "risk_summary": self.risk_summary.to_dict(),
            "severity": self.severity.to_dict(),
            "spatial_pattern": self.spatial_pattern.value,
            "hotspots": [h.to_dict() for h in self.hotspots],
            "temporal": self.temporal.to_dict(),
            "historical": self.historical.to_dict(),
            "forecast_confidence": self.forecast_confidence.to_dict(),
            "component_confidences": self.component_confidences,
            "explanation_drivers": self.explanation_drivers,
            "all_district_statuses": self.all_district_statuses,
            "aggregation_version": self.aggregation_version,
        }


# =====================================================================
# ADAPTER UTILITIES FOR DOWNSTREAM & CROSS-MODULE INTEGRATION
# =====================================================================

def adapter_from_district_forecast_assessment(
    assessment: DistrictForecastAssessment,
    population: Optional[float] = None,
) -> DistrictAnalysisInput:
    """Adapts a Unit 3 DistrictForecastAssessment into a DistrictAnalysisInput for state aggregation."""
    resq = assessment.representative_sampled_risk
    if resq is None:
        resq = assessment.maximum_sampled_risk

    avail = (
        DistrictAvailability.ANALYZED
        if assessment.valid_points_used > 0 and resq is not None
        else DistrictAvailability.UNAVAILABLE
    )

    drivers = list(assessment.primary_findings)
    has_event = assessment.heat_event is not None
    is_rising = False
    is_rapid = False
    if assessment.heat_event and assessment.heat_event.escalation_status:
        esc = assessment.heat_event.escalation_status.upper()
        if "RAPID" in esc or "SEVERE" in esc:
            is_rapid = True
            is_rising = True
        elif "GRADUAL" in esc:
            is_rising = True

    has_poor_night = False
    if assessment.worst_nighttime_recovery:
        rec = assessment.worst_nighttime_recovery.upper()
        if "POOR" in rec or "FAILURE" in rec:
            has_poor_night = True

    return DistrictAnalysisInput(
        district_id=assessment.district_id or "unknown",
        state_id=assessment.state_id or "unknown",
        district_name=assessment.district_name,
        state_name=assessment.state_name,
        resq_score=resq,
        risk_category=assessment.dominant_risk_class,
        availability=avail,
        point_count=assessment.valid_points_used,
        spatial_confidence=(
            assessment.spatial_representation_confidence.value
            if hasattr(assessment.spatial_representation_confidence, "value")
            else str(assessment.spatial_representation_confidence)
        ),
        temporal_confidence=assessment.temporal_confidence_summary,
        forecast_confidence=None,
        is_rising_risk=is_rising,
        is_rapidly_rising_risk=is_rapid,
        has_persistent_event=has_event,
        has_dangerous_window=assessment.any_point_dangerous,
        has_poor_nighttime_recovery=has_poor_night,
        population=population,
        primary_drivers=drivers,
    )


# =====================================================================
# STATE AGGREGATION ENGINE
# =====================================================================

class StateAggregationEngine:
    """Core aggregation engine for State-level heat-risk spatial intelligence."""

    def __init__(self, registry: Optional[SpatialRegistry] = None):
        self.registry = registry or get_spatial_registry()

    @staticmethod
    def _evaluate_spatial_pattern(
        total_analyzed: int,
        high_plus_count: int,
        very_high_plus_count: int,
        score_spread: Optional[float],
    ) -> SpatialPattern:
        """Deterministically evaluates broad state spatial pattern across analyzed districts."""
        if total_analyzed == 0:
            return SpatialPattern.NO_DATA

        high_plus_frac = high_plus_count / total_analyzed

        if high_plus_count == 0:
            return SpatialPattern.GENERALLY_LOW_RISK
        elif high_plus_frac >= 0.50:
            return SpatialPattern.WIDESPREAD_ELEVATED_RISK
        elif high_plus_count >= 3 or high_plus_frac >= 0.30:
            return SpatialPattern.CLUSTERED_HIGH_RISK
        elif high_plus_count <= 2 and high_plus_frac <= 0.20:
            return SpatialPattern.ISOLATED_HOTSPOT
        elif score_spread is not None and score_spread >= 30.0:
            return SpatialPattern.MIXED_CONDITIONS
        else:
            return SpatialPattern.MIXED_CONDITIONS

    def aggregate(
        self,
        state_id: str,
        district_inputs: Sequence[Union[DistrictAnalysisInput, Dict[str, Any]]],
        state_name: Optional[str] = None,
        analysis_timestamp: Optional[datetime] = None,
        top_hotspots_limit: int = 5,
        expected_total_districts: Optional[int] = None,
    ) -> StateAggregationResult:
        """
        Aggregates district-level results for a specific state.

        Args:
            state_id: Administrative ID of the state/UT
            district_inputs: Collection of DistrictAnalysisInput objects or equivalent dictionaries
            state_name: Optional explicit state name (inferred from registry if omitted)
            analysis_timestamp: Optional evaluation timestamp (defaults to UTC now)
            top_hotspots_limit: Number of top districts to include in hotspot list
            expected_total_districts: Optional manual override of state's total district count
        """
        now = analysis_timestamp or datetime.now(timezone.utc)

        # 1. Resolve State Identity and Known Districts from Registry
        known_registry_districts: List[District] = []
        if self.registry:
            try:
                known_registry_districts = self.registry.get_districts_in_state(state_id)
            except Exception:
                known_registry_districts = []

        resolved_state_name = state_name
        if not resolved_state_name and known_registry_districts:
            resolved_state_name = known_registry_districts[0].state_name

        # 2. Normalize and Validate District Inputs
        parsed_inputs: List[DistrictAnalysisInput] = []
        for item in district_inputs:
            if isinstance(item, DistrictAnalysisInput):
                parsed = item
            elif isinstance(item, dict):
                parsed = DistrictAnalysisInput(
                    district_id=str(item.get("district_id", "")),
                    state_id=str(item.get("state_id", "")),
                    district_name=item.get("district_name"),
                    state_name=item.get("state_name"),
                    resq_score=item.get("resq_score"),
                    risk_category=item.get("risk_category"),
                    availability=DistrictAvailability(item.get("availability", "ANALYZED")),
                    point_count=int(item.get("point_count", 0)),
                    spatial_confidence=item.get("spatial_confidence"),
                    temporal_confidence=item.get("temporal_confidence"),
                    forecast_confidence=item.get("forecast_confidence"),
                    historical_confidence=item.get("historical_confidence"),
                    historical_above_normal=item.get("historical_above_normal"),
                    historical_anomaly=item.get("historical_anomaly"),
                    is_rising_risk=bool(item.get("is_rising_risk", False)),
                    is_rapidly_rising_risk=bool(item.get("is_rapidly_rising_risk", False)),
                    has_persistent_event=bool(item.get("has_persistent_event", False)),
                    has_dangerous_window=bool(item.get("has_dangerous_window", False)),
                    has_poor_nighttime_recovery=bool(item.get("has_poor_nighttime_recovery", False)),
                    population=item.get("population"),
                    primary_drivers=list(item.get("primary_drivers", [])),
                    metadata=dict(item.get("metadata", {})),
                )
            else:
                # Malformed item
                continue

            # State ID check: Mismatched state districts are tagged as INVALID or OUTSIDE_COVERAGE
            if parsed.state_id != state_id:
                parsed.availability = DistrictAvailability.OUTSIDE_COVERAGE
            parsed_inputs.append(parsed)

        # 3. Deduplicate Inputs Deterministically (by district_id)
        # Ties broken by keeping the entry with higher resq_score, or latest
        deduped: Dict[str, DistrictAnalysisInput] = {}
        for item in parsed_inputs:
            did = item.district_id
            if did not in deduped:
                deduped[did] = item
            else:
                existing = deduped[did]
                # If existing is unavailable but new is analyzed, take new
                if existing.availability != DistrictAvailability.ANALYZED and item.availability == DistrictAvailability.ANALYZED:
                    deduped[did] = item
                elif existing.availability == DistrictAvailability.ANALYZED and item.availability == DistrictAvailability.ANALYZED:
                    # Deterministic tie-break: take higher score
                    s_new = item.resq_score or 0.0
                    s_old = existing.resq_score or 0.0
                    if s_new > s_old:
                        deduped[did] = item

        # 4. Integrate Known Districts from Registry (detecting missing districts)
        all_district_statuses: Dict[str, str] = {}
        known_district_ids = {d.district_id: d for d in known_registry_districts}

        for did, item in deduped.items():
            if item.availability == DistrictAvailability.OUTSIDE_COVERAGE:
                all_district_statuses[did] = DistrictAvailability.OUTSIDE_COVERAGE.value
            elif item.availability == DistrictAvailability.INVALID:
                all_district_statuses[did] = DistrictAvailability.INVALID.value
            elif item.availability == DistrictAvailability.UNAVAILABLE:
                all_district_statuses[did] = DistrictAvailability.UNAVAILABLE.value
            else:
                all_district_statuses[did] = DistrictAvailability.ANALYZED.value

        # Any registered district in state not provided is explicitly UNAVAILABLE
        for reg_d in known_registry_districts:
            if reg_d.district_id not in deduped:
                all_district_statuses[reg_d.district_id] = DistrictAvailability.UNAVAILABLE.value
                deduped[reg_d.district_id] = DistrictAnalysisInput(
                    district_id=reg_d.district_id,
                    state_id=state_id,
                    district_name=reg_d.district_name,
                    state_name=reg_d.state_name,
                    resq_score=None,
                    availability=DistrictAvailability.UNAVAILABLE,
                )

        # Total districts in state
        if expected_total_districts is not None and expected_total_districts > 0:
            total_districts_count = expected_total_districts
        elif known_registry_districts:
            total_districts_count = len(known_registry_districts)
        else:
            total_districts_count = len([d for d in deduped.values() if d.availability != DistrictAvailability.OUTSIDE_COVERAGE])

        # Filter out OUTSIDE_COVERAGE items from state calculations
        state_district_items = [d for d in deduped.values() if d.availability != DistrictAvailability.OUTSIDE_COVERAGE]

        analyzed_items = [
            d for d in state_district_items
            if d.availability == DistrictAvailability.ANALYZED and d.resq_score is not None
        ]
        analyzed_count = len(analyzed_items)
        invalid_count = len([d for d in state_district_items if d.availability == DistrictAvailability.INVALID])
        unavailable_count = total_districts_count - analyzed_count - invalid_count
        if unavailable_count < 0:
            unavailable_count = len([d for d in state_district_items if d.availability == DistrictAvailability.UNAVAILABLE])

        cov_ratio = analyzed_count / total_districts_count if total_districts_count > 0 else 0.0
        cov_pct = cov_ratio * 100.0

        coverage = CoverageMetrics(
            total_districts=total_districts_count,
            analyzed_districts=analyzed_count,
            unavailable_districts=max(0, unavailable_districts_count if "unavailable_districts_count" in locals() else unavailable_count),
            invalid_districts=invalid_count,
            coverage_ratio=cov_ratio,
            coverage_percentage=cov_pct,
        )

        # 5. Risk Distribution
        risk_dist = StateRiskDistribution()
        for item in analyzed_items:
            cat = item.risk_category or _risk_category_from_score(item.resq_score)
            if cat == "LOW":
                risk_dist.low_count += 1
            elif cat == "MODERATE":
                risk_dist.moderate_count += 1
            elif cat == "HIGH":
                risk_dist.high_count += 1
            elif cat == "VERY_HIGH":
                risk_dist.very_high_count += 1
            elif cat == "EXTREME":
                risk_dist.extreme_count += 1

        # 6. Statistical Summaries (Missing districts NEVER participate as zero!)
        if analyzed_count > 0:
            scores = [d.resq_score for d in analyzed_items if d.resq_score is not None]
            max_score = max(scores)
            min_score = min(scores)
            med_score = float(median(scores))
            mean_score = float(sum(scores) / len(scores))
            spread = max_score - min_score

            # Population weighting check
            # Only use population weighting if ALL analyzed districts have valid positive population
            valid_populations = [
                d.population for d in analyzed_items
                if d.population is not None and d.population > 0
            ]
            has_full_population = (len(valid_populations) == analyzed_count)

            if has_full_population:
                total_pop = sum(valid_populations)
                weighted_sum = sum(
                    (d.resq_score * d.population)
                    for d in analyzed_items
                    if d.resq_score is not None and d.population is not None
                )
                representative_score = weighted_sum / total_pop if total_pop > 0 else med_score
                rep_method = "POPULATION_WEIGHTED"
                is_weighted = True
                pop_note = "Representative score is weighted by valid district population data."
            else:
                representative_score = med_score
                rep_method = "DISTRICT_MEDIAN_UNWEIGHTED"
                is_weighted = False
                pop_note = (
                    "District population data incomplete or absent across analyzed districts; "
                    "representative score is the unweighted district median."
                )
        else:
            max_score = None
            min_score = None
            med_score = None
            mean_score = None
            spread = None
            representative_score = None
            rep_method = "NO_DATA"
            is_weighted = False
            pop_note = "No analyzed district data available."

        risk_summary = StateRiskSummary(
            representative_resq_score=representative_score,
            representative_score_method=rep_method,
            maximum_resq_score=max_score,
            median_resq_score=med_score,
            minimum_resq_score=min_score,
            mean_resq_score=mean_score,
            score_spread=spread,
            is_population_weighted=is_weighted,
            population_weighting_note=pop_note,
        )

        # 7. Severity Fractions & Exposed Population
        high_plus_cnt = risk_dist.high_count + risk_dist.very_high_count + risk_dist.extreme_count
        very_high_plus_cnt = risk_dist.very_high_count + risk_dist.extreme_count
        extreme_cnt = risk_dist.extreme_count

        pop_high_plus: Optional[float] = None
        pop_very_high_plus: Optional[float] = None
        pop_extreme: Optional[float] = None

        # Calculate exposed population if population data is present
        pop_items = [d for d in analyzed_items if d.population is not None and d.population > 0]
        if pop_items:
            pop_high_plus = sum(d.population for d in pop_items if (d.resq_score or 0.0) >= RISK_THRESHOLD_HIGH)
            pop_very_high_plus = sum(d.population for d in pop_items if (d.resq_score or 0.0) >= RISK_THRESHOLD_VERY_HIGH)
            pop_extreme = sum(d.population for d in pop_items if (d.resq_score or 0.0) >= RISK_THRESHOLD_EXTREME)

        severity = StateSeverity(
            high_plus_count=high_plus_cnt,
            high_plus_fraction=high_plus_cnt / analyzed_count if analyzed_count > 0 else None,
            very_high_plus_count=very_high_plus_cnt,
            very_high_plus_fraction=very_high_plus_cnt / analyzed_count if analyzed_count > 0 else None,
            extreme_count=extreme_cnt,
            extreme_fraction=extreme_cnt / analyzed_count if analyzed_count > 0 else None,
            population_exposed_high_plus=pop_high_plus,
            population_exposed_very_high_plus=pop_very_high_plus,
            population_exposed_extreme=pop_extreme,
        )

        # 8. Spatial Pattern
        spatial_pattern = self._evaluate_spatial_pattern(
            total_analyzed=analyzed_count,
            high_plus_count=high_plus_cnt,
            very_high_plus_count=very_high_plus_cnt,
            score_spread=spread,
        )

        # 9. Hotspot Identification (Ranked Districts)
        # Deterministic sorting: Descending by resq_score, then ascending by district_name / district_id for tie-breaking
        sorted_districts = sorted(
            analyzed_items,
            key=lambda d: (-1.0 * (d.resq_score or 0.0), d.district_name or d.district_id),
        )
        hotspots = sorted_districts[:top_hotspots_limit]

        # 10. State-Level Temporal Indicators
        temporal_summary = StateTemporalSummary(
            rising_count=len([d for d in analyzed_items if d.is_rising_risk]),
            rapidly_rising_count=len([d for d in analyzed_items if d.is_rapidly_rising_risk]),
            persistent_event_count=len([d for d in analyzed_items if d.has_persistent_event]),
            dangerous_window_count=len([d for d in analyzed_items if d.has_dangerous_window]),
            poor_nighttime_recovery_count=len([d for d in analyzed_items if d.has_poor_nighttime_recovery]),
        )

        # 11. State-Level Historical Anomaly Context
        hist_avail = [d for d in analyzed_items if d.historical_above_normal is not None or d.historical_anomaly is not None]
        hist_above = [d for d in hist_avail if d.historical_above_normal is True]
        hist_anomalies = [d.historical_anomaly for d in hist_avail if d.historical_anomaly is not None]

        historical_summary = StateHistoricalSummary(
            above_normal_count=len(hist_above),
            historical_context_available_count=len(hist_avail),
            above_normal_fraction=len(hist_above) / len(hist_avail) if len(hist_avail) > 0 else None,
            strongest_anomaly=max(hist_anomalies) if hist_anomalies else None,
            representative_anomaly=float(median(hist_anomalies)) if hist_anomalies else None,
        )

        # 12. State-Level Forecast Confidence Distribution
        conf_dist = StateForecastConfidenceSummary()
        for item in analyzed_items:
            fc = (item.forecast_confidence or "").upper()
            if "HIGH" in fc:
                conf_dist.high_confidence_count += 1
            elif "MODERATE" in fc:
                conf_dist.moderate_confidence_count += 1
            elif "LOW" in fc:
                conf_dist.low_confidence_count += 1
            else:
                conf_dist.insufficient_confidence_count += 1

        # Component confidences (preserving separate dimensions)
        spatial_conf = "HIGH" if cov_pct >= 75.0 else ("MODERATE" if cov_pct >= 40.0 else ("LOW" if cov_pct > 0 else "INSUFFICIENT"))
        temporal_conf = "HIGH" if temporal_summary.persistent_event_count > 0 or analyzed_count >= 5 else ("MODERATE" if analyzed_count > 0 else "INSUFFICIENT")
        fc_conf = "HIGH" if conf_dist.high_confidence_count > conf_dist.moderate_confidence_count and conf_dist.high_confidence_count > 0 else ("MODERATE" if (conf_dist.high_confidence_count + conf_dist.moderate_confidence_count) > 0 else "LOW")
        hist_conf = "HIGH" if historical_summary.historical_context_available_count >= analyzed_count and analyzed_count > 0 else ("MODERATE" if historical_summary.historical_context_available_count > 0 else "INSUFFICIENT")

        component_confs = {
            "spatial_coverage_confidence": spatial_conf,
            "temporal_confidence": temporal_conf,
            "forecast_verification_confidence": fc_conf,
            "historical_anomaly_confidence": hist_conf,
        }

        # 13. Explanations & Decision Drivers
        drivers: List[str] = []
        state_label = resolved_state_name or state_id
        drivers.append(f"{analyzed_count} of {total_districts_count} districts analyzed in {state_label} ({cov_pct:.1f}% coverage)")

        if analyzed_count > 0:
            if representative_score is not None:
                drivers.append(f"State representative RESQ_SCORE: {representative_score:.1f} ({rep_method})")
            if max_score is not None and hotspots:
                top_d = hotspots[0]
                drivers.append(f"Peak district risk: {max_score:.1f} in {top_d.district_name or top_d.district_id} ({top_d.risk_category or 'EVALUATED'})")
            if high_plus_cnt > 0:
                drivers.append(f"{high_plus_cnt} district(s) exhibit HIGH or greater risk ({severity.high_plus_fraction * 100.0:.1f}% of analyzed districts)")
            if temporal_summary.rapidly_rising_count > 0:
                drivers.append(f"{temporal_summary.rapidly_rising_count} district(s) experiencing rapidly escalating risk")
            if historical_summary.above_normal_count > 0:
                drivers.append(f"{historical_summary.above_normal_count} district(s) above historical seasonal baseline")
        else:
            drivers.append("No analyzed district weather or risk data available for this state")

        if coverage.unavailable_districts > 0:
            drivers.append(f"{coverage.unavailable_districts} district(s) currently unavailable / unanalyzed")

        return StateAggregationResult(
            state_id=state_id,
            state_name=resolved_state_name or state_id,
            analysis_timestamp=now,
            coverage=coverage,
            risk_distribution=risk_dist,
            risk_summary=risk_summary,
            severity=severity,
            spatial_pattern=spatial_pattern,
            hotspots=hotspots,
            temporal=temporal_summary,
            historical=historical_summary,
            forecast_confidence=conf_dist,
            component_confidences=component_confs,
            explanation_drivers=drivers,
            all_district_statuses=all_district_statuses,
        )
