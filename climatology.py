"""
Historical Climatology & Anomaly Context Engine (Chapter 2, Unit 4).

Provides a reusable historical climatology and anomaly analysis layer that evaluates:
1. What conditions are historically normal for a location and time of year.
2. How different current/forecast conditions are from historical baselines.
3. Whether anomalies are meaningful.
4. Historical extremeness (above seasonal normal, unusually hot, near extreme, extreme exceeded).
5. Confidence in historical comparisons.
6. Clear, decision-support-ready drivers.

IMPORTANT ARCHITECTURAL & SCIENTIFIC PRINCIPLES:
- RESQ_SCORE remains unchanged (0-100 universal operational score). Historical context is an additional driver.
- Absolute heat severity (e.g. 42°C in May vs 35°C in December) is separate from historical unusualness.
- Missing historical data results in explicit UNAVAILABLE / low-confidence states without fake data replacement.
- Z-score standardized anomalies are calculated ONLY when historical standard deviation is present.
- Record-breaking / extreme claims require empirical historical maxima/percentile data.
- District historical context synthesizes available sampled points without claiming full area coverage.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from math import isfinite
from statistics import median
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

from forecast import LOCATION_PRECISION, parse_utc_datetime
from temporal import AnalysisConfidence


CLIMATOLOGY_VERSION = "1.0.0"

# Air Temperature Thresholds (°C)
AIR_TEMP_STRONGLY_ABOVE_NORMAL_MIN = 4.5
AIR_TEMP_ABOVE_NORMAL_MIN = 2.0
AIR_TEMP_BELOW_NORMAL_MAX = -2.0
AIR_TEMP_STRONGLY_BELOW_NORMAL_MAX = -4.5

# Standardized Anomaly (Z-Score) Thresholds (sigma)
Z_SCORE_STRONGLY_ABOVE_MIN = 2.0
Z_SCORE_ABOVE_MIN = 1.0
Z_SCORE_BELOW_MAX = -1.0
Z_SCORE_STRONGLY_BELOW_MAX = -2.0

# Sample Count Confidence Thresholds
SAMPLE_COUNT_HIGH_MIN = 30
SAMPLE_COUNT_MODERATE_MIN = 10

# Max spatial distance (in degrees approx) for nearest-neighbor fallback
MAX_SPATIAL_RADIUS_DEG = 0.5


class ClimatologyMetric(str, Enum):
    """Supported climatological metrics."""
    AIR_TEMPERATURE = "AIR_TEMPERATURE"
    APPARENT_TEMPERATURE = "APPARENT_TEMPERATURE"
    HEAT_INDEX = "HEAT_INDEX"
    UTCI = "UTCI"
    WBGT = "WBGT"
    NIGHT_MIN_TEMPERATURE = "NIGHT_MIN_TEMPERATURE"
    DAILY_MAX_TEMPERATURE = "DAILY_MAX_TEMPERATURE"


class BaselinePeriodType(str, Enum):
    """Temporal period definition for climatology baselines."""
    MONTH = "MONTH"
    DAY_OF_YEAR = "DAY_OF_YEAR"
    PENTAD = "PENTAD"
    DEKAD = "DEKAD"
    ANNUAL = "ANNUAL"


class AnomalyClassification(str, Enum):
    """Classification of historical anomaly."""
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
    STRONGLY_BELOW_NORMAL = "STRONGLY_BELOW_NORMAL"
    BELOW_NORMAL = "BELOW_NORMAL"
    NEAR_NORMAL = "NEAR_NORMAL"
    ABOVE_NORMAL = "ABOVE_NORMAL"
    STRONGLY_ABOVE_NORMAL = "STRONGLY_ABOVE_NORMAL"


class HistoricalSeverityFlag(str, Enum):
    """Contextual severity relative to historical extremes."""
    HISTORICAL_DATA_UNAVAILABLE = "HISTORICAL_DATA_UNAVAILABLE"
    NORMAL = "NORMAL"
    ABOVE_SEASONAL_NORMAL = "ABOVE_SEASONAL_NORMAL"
    UNUSUALLY_HOT = "UNUSUALLY_HOT"
    NEAR_HISTORICAL_EXTREME = "NEAR_HISTORICAL_EXTREME"
    HISTORICAL_EXTREME_EXCEEDED = "HISTORICAL_EXTREME_EXCEEDED"


class HistoricalDataSource(str, Enum):
    """Data provenance for historical climatology."""
    IMD_GRIDDED = "IMD_GRIDDED"
    OPEN_METEO_HISTORICAL = "OPEN_METEO_HISTORICAL"
    ERA5_LAND = "ERA5_LAND"
    SYNTHETIC_TEST_PROVIDER = "SYNTHETIC_TEST_PROVIDER"
    UNAVAILABLE = "UNAVAILABLE"


@dataclass
class ClimatologyBaseline:
    """Historical climatological baseline for a specific location, period, and metric."""
    metric: ClimatologyMetric
    period_type: BaselinePeriodType
    period_key: int  # 1-12 for MONTH, 1-366 for DAY_OF_YEAR
    mean: float
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    location_id: Optional[str] = None
    median: Optional[float] = None
    std_dev: Optional[float] = None
    p10: Optional[float] = None
    p25: Optional[float] = None
    p75: Optional[float] = None
    p90: Optional[float] = None
    p95: Optional[float] = None
    p99: Optional[float] = None
    historical_min: Optional[float] = None
    historical_max: Optional[float] = None
    sample_count: Optional[int] = None
    source: HistoricalDataSource = HistoricalDataSource.UNAVAILABLE
    source_period: Optional[str] = None  # e.g., "1991-2020"
    retrieval_metadata: Dict[str, Any] = field(default_factory=dict)
    provenance_type: str = "MODEL_DERIVED"  # MODEL_DERIVED, OBSERVED, CALCULATED, ESTIMATED

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metric": self.metric.value if isinstance(self.metric, Enum) else str(self.metric),
            "period_type": self.period_type.value if isinstance(self.period_type, Enum) else str(self.period_type),
            "period_key": self.period_key,
            "mean": self.mean,
            "median": self.median,
            "std_dev": self.std_dev,
            "p10": self.p10,
            "p25": self.p25,
            "p75": self.p75,
            "p90": self.p90,
            "p95": self.p95,
            "p99": self.p99,
            "historical_min": self.historical_min,
            "historical_max": self.historical_max,
            "sample_count": self.sample_count,
            "source": self.source.value if isinstance(self.source, Enum) else str(self.source),
            "source_period": self.source_period,
            "provenance_type": self.provenance_type,
            "location_id": self.location_id,
            "latitude": self.latitude,
            "longitude": self.longitude,
        }


@dataclass
class HistoricalAnomalyRecord:
    """Calculated temperature or environmental anomaly relative to historical baseline."""
    metric: ClimatologyMetric
    observed_or_forecast_value: float
    baseline_value: float
    absolute_anomaly: float  # value - baseline_mean
    classification: AnomalyClassification
    severity_flag: HistoricalSeverityFlag
    confidence: AnalysisConfidence
    standardized_anomaly: Optional[float] = None  # z-score: (value - mean) / std_dev
    percentile_rank_estimate: Optional[float] = None
    baseline_period_info: Optional[str] = None
    provenance: Dict[str, str] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metric": self.metric.value if isinstance(self.metric, Enum) else str(self.metric),
            "observed_or_forecast_value": round(self.observed_or_forecast_value, 2),
            "baseline_value": round(self.baseline_value, 2),
            "absolute_anomaly": round(self.absolute_anomaly, 2),
            "standardized_anomaly": round(self.standardized_anomaly, 2) if self.standardized_anomaly is not None else None,
            "percentile_rank_estimate": round(self.percentile_rank_estimate, 1) if self.percentile_rank_estimate is not None else None,
            "classification": self.classification.value if isinstance(self.classification, Enum) else str(self.classification),
            "severity_flag": self.severity_flag.value if isinstance(self.severity_flag, Enum) else str(self.severity_flag),
            "confidence": self.confidence.value if isinstance(self.confidence, Enum) else str(self.confidence),
            "baseline_period_info": self.baseline_period_info,
            "provenance": self.provenance,
        }


@dataclass
class PointHistoricalContext:
    """Point-level historical climatology and anomaly context result."""
    available: bool
    forecast_valid_at: Optional[datetime]
    latitude: Optional[float]
    longitude: Optional[float]
    district_id: Optional[str]
    anomalies: Dict[str, HistoricalAnomalyRecord] = field(default_factory=dict)
    overall_confidence: AnalysisConfidence = AnalysisConfidence.INSUFFICIENT
    explanation_drivers: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "available": self.available,
            "forecast_valid_at": self.forecast_valid_at.isoformat() if self.forecast_valid_at else None,
            "latitude": self.latitude,
            "longitude": self.longitude,
            "district_id": self.district_id,
            "anomalies": {k: v.to_dict() for k, v in self.anomalies.items()},
            "overall_confidence": self.overall_confidence.value if isinstance(self.overall_confidence, Enum) else str(self.overall_confidence),
            "explanation_drivers": self.explanation_drivers,
            "metadata": self.metadata,
        }


@dataclass
class DistrictHistoricalContext:
    """District-level aggregated historical climatology and anomaly context."""
    district_id: Optional[str]
    district_name: Optional[str]
    state_id: Optional[str]
    state_name: Optional[str]
    sampled_points_count: int
    points_with_climatology: int
    points_missing_climatology: int
    representative_anomaly: Optional[float]
    max_anomaly: Optional[float]
    min_anomaly: Optional[float]
    anomaly_spread: Optional[float]
    dominant_classification: AnomalyClassification
    dominant_severity_flag: HistoricalSeverityFlag
    district_confidence: AnalysisConfidence
    point_agreement: str  # CONSISTENT, MODERATE_VARIATION, HIGH_VARIATION, INSUFFICIENT_DATA
    explanation_drivers: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "district_id": self.district_id,
            "district_name": self.district_name,
            "state_id": self.state_id,
            "state_name": self.state_name,
            "sampled_points_count": self.sampled_points_count,
            "points_with_climatology": self.points_with_climatology,
            "points_missing_climatology": self.points_missing_climatology,
            "representative_anomaly": round(self.representative_anomaly, 2) if self.representative_anomaly is not None else None,
            "max_anomaly": round(self.max_anomaly, 2) if self.max_anomaly is not None else None,
            "min_anomaly": round(self.min_anomaly, 2) if self.min_anomaly is not None else None,
            "anomaly_spread": round(self.anomaly_spread, 2) if self.anomaly_spread is not None else None,
            "dominant_classification": self.dominant_classification.value if isinstance(self.dominant_classification, Enum) else str(self.dominant_classification),
            "dominant_severity_flag": self.dominant_severity_flag.value if isinstance(self.dominant_severity_flag, Enum) else str(self.dominant_severity_flag),
            "district_confidence": self.district_confidence.value if isinstance(self.district_confidence, Enum) else str(self.district_confidence),
            "point_agreement": self.point_agreement,
            "explanation_drivers": self.explanation_drivers,
            "metadata": self.metadata,
        }


# =====================================================================
# CLIMATOLOGY STORE / PROVIDER ABSTRACTION
# =====================================================================

class BaseClimatologyStore:
    """Abstract interface for historical baseline lookups."""

    def get_baseline(
        self,
        latitude: float,
        longitude: float,
        valid_at: datetime,
        metric: ClimatologyMetric = ClimatologyMetric.AIR_TEMPERATURE,
        period_type: BaselinePeriodType = BaselinePeriodType.MONTH,
    ) -> Optional[ClimatologyBaseline]:
        raise NotImplementedError


class InMemoryClimatologyStore(BaseClimatologyStore):
    """
    In-memory historical baseline repository.
    Supports exact matching and spatial nearest-neighbor search within MAX_SPATIAL_RADIUS_DEG.
    """

    def __init__(self):
        self._baselines: Dict[Tuple[ClimatologyMetric, BaselinePeriodType, int, float, float], ClimatologyBaseline] = {}

    def add_baseline(self, baseline: ClimatologyBaseline) -> None:
        if baseline.latitude is None or baseline.longitude is None:
            raise ValueError("Baseline must have latitude and longitude for spatial lookup")
        lat = round(float(baseline.latitude), LOCATION_PRECISION)
        lon = round(float(baseline.longitude), LOCATION_PRECISION)
        key = (baseline.metric, baseline.period_type, baseline.period_key, lat, lon)
        self._baselines[key] = baseline

    @staticmethod
    def extract_period_key(valid_at: datetime, period_type: BaselinePeriodType) -> int:
        if period_type == BaselinePeriodType.MONTH:
            return valid_at.month
        elif period_type == BaselinePeriodType.DAY_OF_YEAR:
            # Handle leap year edge cases gracefully
            doy = valid_at.timetuple().tm_yday
            return doy
        elif period_type == BaselinePeriodType.ANNUAL:
            return 1
        raise ValueError(f"Unsupported period type: {period_type}")

    def get_baseline(
        self,
        latitude: float,
        longitude: float,
        valid_at: datetime,
        metric: ClimatologyMetric = ClimatologyMetric.AIR_TEMPERATURE,
        period_type: BaselinePeriodType = BaselinePeriodType.MONTH,
    ) -> Optional[ClimatologyBaseline]:
        if latitude is None or longitude is None or valid_at is None:
            return None

        dt = parse_utc_datetime(valid_at)
        if dt is None:
            return None

        period_key = self.extract_period_key(dt, period_type)
        req_lat = round(float(latitude), LOCATION_PRECISION)
        req_lon = round(float(longitude), LOCATION_PRECISION)

        # 1. Direct exact lookup
        exact_key = (metric, period_type, period_key, req_lat, req_lon)
        if exact_key in self._baselines:
            return self._baselines[exact_key]

        # 2. Nearest-neighbor lookup within bounding radius
        best_candidate: Optional[ClimatologyBaseline] = None
        min_dist_sq = MAX_SPATIAL_RADIUS_DEG ** 2

        for (m, p_type, p_key, b_lat, b_lon), baseline in self._baselines.items():
            if m == metric and p_type == period_type and p_key == period_key:
                dist_sq = (req_lat - b_lat) ** 2 + (req_lon - b_lon) ** 2
                if dist_sq < min_dist_sq:
                    min_dist_sq = dist_sq
                    best_candidate = baseline

        return best_candidate


# =====================================================================
# ANALYSIS ENGINE IMPLEMENTATION
# =====================================================================

class ClimatologyAnalysisEngine:
    """
    Core calculation engine for historical anomaly detection and extremeness context.
    """

    def __init__(self, store: Optional[BaseClimatologyStore] = None):
        self.store = store or InMemoryClimatologyStore()

    @staticmethod
    def classify_anomaly(
        metric: ClimatologyMetric,
        absolute_anomaly: float,
        standardized_anomaly: Optional[float] = None,
    ) -> AnomalyClassification:
        """
        Classifies anomaly severity using standardized threshold rules.
        Prefers standardized z-score if available; falls back to absolute anomaly.
        """
        if standardized_anomaly is not None and isfinite(standardized_anomaly):
            if standardized_anomaly >= Z_SCORE_STRONGLY_ABOVE_MIN:
                return AnomalyClassification.STRONGLY_ABOVE_NORMAL
            elif standardized_anomaly >= Z_SCORE_ABOVE_MIN:
                return AnomalyClassification.ABOVE_NORMAL
            elif standardized_anomaly <= Z_SCORE_STRONGLY_BELOW_MAX:
                return AnomalyClassification.STRONGLY_BELOW_NORMAL
            elif standardized_anomaly <= Z_SCORE_BELOW_MAX:
                return AnomalyClassification.BELOW_NORMAL
            else:
                return AnomalyClassification.NEAR_NORMAL

        # Metric-specific absolute thresholds
        if metric in (ClimatologyMetric.AIR_TEMPERATURE, ClimatologyMetric.APPARENT_TEMPERATURE, ClimatologyMetric.NIGHT_MIN_TEMPERATURE, ClimatologyMetric.DAILY_MAX_TEMPERATURE):
            if absolute_anomaly >= AIR_TEMP_STRONGLY_ABOVE_NORMAL_MIN:
                return AnomalyClassification.STRONGLY_ABOVE_NORMAL
            elif absolute_anomaly >= AIR_TEMP_ABOVE_NORMAL_MIN:
                return AnomalyClassification.ABOVE_NORMAL
            elif absolute_anomaly <= AIR_TEMP_STRONGLY_BELOW_NORMAL_MAX:
                return AnomalyClassification.STRONGLY_BELOW_NORMAL
            elif absolute_anomaly <= AIR_TEMP_BELOW_NORMAL_MAX:
                return AnomalyClassification.BELOW_NORMAL
            else:
                return AnomalyClassification.NEAR_NORMAL

        # Fallback for thermal indices (Heat Index, UTCI, WBGT)
        if absolute_anomaly >= 4.0:
            return AnomalyClassification.STRONGLY_ABOVE_NORMAL
        elif absolute_anomaly >= 2.0:
            return AnomalyClassification.ABOVE_NORMAL
        elif absolute_anomaly <= -4.0:
            return AnomalyClassification.STRONGLY_BELOW_NORMAL
        elif absolute_anomaly <= -2.0:
            return AnomalyClassification.BELOW_NORMAL
        return AnomalyClassification.NEAR_NORMAL

    @staticmethod
    def determine_severity_flag(
        value: float,
        baseline: ClimatologyBaseline,
        absolute_anomaly: float,
    ) -> HistoricalSeverityFlag:
        """
        Determines contextual historical extremeness.
        Claims of record-breaking or extremes require empirical baseline statistics.
        """
        # 1. Historical extreme exceeded
        if baseline.historical_max is not None and value > baseline.historical_max:
            return HistoricalSeverityFlag.HISTORICAL_EXTREME_EXCEEDED

        # 2. Near historical extreme (at/above 95th percentile or within 1°C of historical max)
        if baseline.historical_max is not None and value >= (baseline.historical_max - 1.0):
            return HistoricalSeverityFlag.NEAR_HISTORICAL_EXTREME
        if baseline.p95 is not None and value >= baseline.p95:
            return HistoricalSeverityFlag.NEAR_HISTORICAL_EXTREME

        # 3. Unusually hot (at/above 90th percentile or strong anomaly >= 3.5°C)
        if baseline.p90 is not None and value >= baseline.p90:
            return HistoricalSeverityFlag.UNUSUALLY_HOT
        if absolute_anomaly >= 3.5:
            return HistoricalSeverityFlag.UNUSUALLY_HOT

        # 4. Above seasonal normal
        if absolute_anomaly >= 2.0:
            return HistoricalSeverityFlag.ABOVE_SEASONAL_NORMAL

        return HistoricalSeverityFlag.NORMAL

    @staticmethod
    def calculate_confidence(
        baseline: ClimatologyBaseline,
        distance_deg: float = 0.0,
    ) -> AnalysisConfidence:
        """Calculates confidence in the historical comparison based on sample count and spatial match."""
        if baseline.source == HistoricalDataSource.UNAVAILABLE:
            return AnalysisConfidence.INSUFFICIENT

        # Sample count check
        sample_cnt = baseline.sample_count or 0
        if sample_cnt < SAMPLE_COUNT_MODERATE_MIN:
            return AnalysisConfidence.LOW
        
        base_confidence = AnalysisConfidence.HIGH if sample_cnt >= SAMPLE_COUNT_HIGH_MIN else AnalysisConfidence.MODERATE

        # Spatial distance degradation
        if distance_deg > 0.2:
            if base_confidence == AnalysisConfidence.HIGH:
                return AnalysisConfidence.MODERATE
            elif base_confidence == AnalysisConfidence.MODERATE:
                return AnalysisConfidence.LOW

        return base_confidence

    def calculate_point_anomaly(
        self,
        value: float,
        valid_at: datetime,
        latitude: float,
        longitude: float,
        metric: ClimatologyMetric = ClimatologyMetric.AIR_TEMPERATURE,
        period_type: BaselinePeriodType = BaselinePeriodType.MONTH,
        input_provenance: Optional[str] = "MODEL_DERIVED",
    ) -> HistoricalAnomalyRecord:
        """Calculates historical anomaly for a single value at a point."""
        baseline = self.store.get_baseline(
            latitude=latitude,
            longitude=longitude,
            valid_at=valid_at,
            metric=metric,
            period_type=period_type,
        )

        if baseline is None or baseline.source == HistoricalDataSource.UNAVAILABLE:
            return HistoricalAnomalyRecord(
                metric=metric,
                observed_or_forecast_value=value,
                baseline_value=0.0,
                absolute_anomaly=0.0,
                classification=AnomalyClassification.INSUFFICIENT_DATA,
                severity_flag=HistoricalSeverityFlag.HISTORICAL_DATA_UNAVAILABLE,
                confidence=AnalysisConfidence.INSUFFICIENT,
                provenance={
                    "metric": metric.value,
                    "input_provenance": input_provenance or "MODEL_DERIVED",
                    "climatology_source": "UNAVAILABLE",
                },
            )

        # Distance computation for confidence evaluation
        dist_deg = 0.0
        if baseline.latitude is not None and baseline.longitude is not None:
            dist_deg = ((latitude - baseline.latitude) ** 2 + (longitude - baseline.longitude) ** 2) ** 0.5

        abs_anomaly = value - baseline.mean

        # Standardized anomaly z-score calculation
        z_score: Optional[float] = None
        if baseline.std_dev is not None and baseline.std_dev > 0:
            z_score = abs_anomaly / baseline.std_dev

        classification = self.classify_anomaly(metric, abs_anomaly, z_score)
        severity_flag = self.determine_severity_flag(value, baseline, abs_anomaly)
        confidence = self.calculate_confidence(baseline, dist_deg)

        provenance = {
            "metric": metric.value,
            "input_provenance": input_provenance or "MODEL_DERIVED",
            "climatology_source": baseline.source.value if isinstance(baseline.source, Enum) else str(baseline.source),
            "climatology_period": baseline.source_period or "UNKNOWN",
            "climatology_provenance": baseline.provenance_type,
        }

        return HistoricalAnomalyRecord(
            metric=metric,
            observed_or_forecast_value=value,
            baseline_value=baseline.mean,
            absolute_anomaly=abs_anomaly,
            standardized_anomaly=z_score,
            classification=classification,
            severity_flag=severity_flag,
            confidence=confidence,
            baseline_period_info=f"{baseline.period_type.value}:{baseline.period_key}",
            provenance=provenance,
        )

    def evaluate_point_context(
        self,
        valid_at: datetime,
        latitude: float,
        longitude: float,
        temperature: Optional[float],
        apparent_temperature: Optional[float] = None,
        district_id: Optional[str] = None,
        period_type: BaselinePeriodType = BaselinePeriodType.MONTH,
        input_provenance: Optional[str] = "MODEL_DERIVED",
    ) -> PointHistoricalContext:
        """
        Evaluates full historical context for a weather point.
        Calculates anomalies for air temperature (and apparent temperature if available).
        Does NOT fabricate historical thermal stress baselines if unavailable.
        """
        if temperature is None:
            return PointHistoricalContext(
                available=False,
                forecast_valid_at=valid_at,
                latitude=latitude,
                longitude=longitude,
                district_id=district_id,
                overall_confidence=AnalysisConfidence.INSUFFICIENT,
                explanation_drivers=["Historical climatology unavailable: missing temperature input"],
            )

        anomalies: Dict[str, HistoricalAnomalyRecord] = {}
        drivers: List[str] = []

        # Air temperature anomaly
        air_temp_anomaly = self.calculate_point_anomaly(
            value=temperature,
            valid_at=valid_at,
            latitude=latitude,
            longitude=longitude,
            metric=ClimatologyMetric.AIR_TEMPERATURE,
            period_type=period_type,
            input_provenance=input_provenance,
        )
        anomalies[ClimatologyMetric.AIR_TEMPERATURE.value] = air_temp_anomaly

        if air_temp_anomaly.classification != AnomalyClassification.INSUFFICIENT_DATA:
            sign = "+" if air_temp_anomaly.absolute_anomaly >= 0 else ""
            drivers.append(
                f"Temperature is {sign}{air_temp_anomaly.absolute_anomaly:.1f}°C relative to seasonal baseline"
            )
            if air_temp_anomaly.classification in (
                AnomalyClassification.ABOVE_NORMAL,
                AnomalyClassification.STRONGLY_ABOVE_NORMAL,
            ):
                class_desc = air_temp_anomaly.classification.value.replace("_", " ").lower()
                drivers.append(f"Conditions are {class_desc} for this time of year")

            if air_temp_anomaly.severity_flag in (
                HistoricalSeverityFlag.NEAR_HISTORICAL_EXTREME,
                HistoricalSeverityFlag.HISTORICAL_EXTREME_EXCEEDED,
            ):
                sev_desc = air_temp_anomaly.severity_flag.value.replace("_", " ").lower()
                drivers.append(f"Historical severity: {sev_desc}")

        # Apparent temperature anomaly (if provided)
        if apparent_temperature is not None:
            app_temp_anomaly = self.calculate_point_anomaly(
                value=apparent_temperature,
                valid_at=valid_at,
                latitude=latitude,
                longitude=longitude,
                metric=ClimatologyMetric.APPARENT_TEMPERATURE,
                period_type=period_type,
                input_provenance=input_provenance,
            )
            anomalies[ClimatologyMetric.APPARENT_TEMPERATURE.value] = app_temp_anomaly

        # Available state and confidence evaluation
        available = any(
            a.classification != AnomalyClassification.INSUFFICIENT_DATA
            for a in anomalies.values()
        )

        overall_conf = AnalysisConfidence.INSUFFICIENT
        if available:
            valid_confs = [
                a.confidence
                for a in anomalies.values()
                if a.confidence != AnalysisConfidence.INSUFFICIENT
            ]
            if valid_confs:
                # Lowest confidence amongst evaluated valid metrics
                rank_map = {
                    AnalysisConfidence.INSUFFICIENT: 0,
                    AnalysisConfidence.LOW: 1,
                    AnalysisConfidence.MODERATE: 2,
                    AnalysisConfidence.HIGH: 3,
                }
                min_rank = min(rank_map[c] for c in valid_confs)
                overall_conf = [k for k, v in rank_map.items() if v == min_rank][0]
        else:
            drivers.append("Historical climatology unavailable")

        return PointHistoricalContext(
            available=available,
            forecast_valid_at=valid_at,
            latitude=latitude,
            longitude=longitude,
            district_id=district_id,
            anomalies=anomalies,
            overall_confidence=overall_conf,
            explanation_drivers=drivers,
        )

    @staticmethod
    def aggregate_district_context(
        point_contexts: Sequence[PointHistoricalContext],
        district_id: Optional[str] = None,
        district_name: Optional[str] = None,
        state_id: Optional[str] = None,
        state_name: Optional[str] = None,
    ) -> DistrictHistoricalContext:
        """
        Aggregates point-level historical contexts into a district-level summary.
        Maintains sampled point count and missing data count explicitly.
        """
        total_points = len(point_contexts)
        if total_points == 0:
            return DistrictHistoricalContext(
                district_id=district_id,
                district_name=district_name,
                state_id=state_id,
                state_name=state_name,
                sampled_points_count=0,
                points_with_climatology=0,
                points_missing_climatology=0,
                representative_anomaly=None,
                max_anomaly=None,
                min_anomaly=None,
                anomaly_spread=None,
                dominant_classification=AnomalyClassification.INSUFFICIENT_DATA,
                dominant_severity_flag=HistoricalSeverityFlag.HISTORICAL_DATA_UNAVAILABLE,
                district_confidence=AnalysisConfidence.INSUFFICIENT,
                point_agreement="INSUFFICIENT_DATA",
                explanation_drivers=["No sampled points provided for district climatology aggregation"],
            )

        valid_points = [p for p in point_contexts if p.available and ClimatologyMetric.AIR_TEMPERATURE.value in p.anomalies]
        with_clim = len(valid_points)
        missing_clim = total_points - with_clim

        if with_clim == 0:
            return DistrictHistoricalContext(
                district_id=district_id,
                district_name=district_name,
                state_id=state_id,
                state_name=state_name,
                sampled_points_count=total_points,
                points_with_climatology=0,
                points_missing_climatology=missing_clim,
                representative_anomaly=None,
                max_anomaly=None,
                min_anomaly=None,
                anomaly_spread=None,
                dominant_classification=AnomalyClassification.INSUFFICIENT_DATA,
                dominant_severity_flag=HistoricalSeverityFlag.HISTORICAL_DATA_UNAVAILABLE,
                district_confidence=AnalysisConfidence.INSUFFICIENT,
                point_agreement="INSUFFICIENT_DATA",
                explanation_drivers=[f"Historical climatology unavailable for all {total_points} sampled points"],
            )

        anomalies = [p.anomalies[ClimatologyMetric.AIR_TEMPERATURE.value].absolute_anomaly for p in valid_points]
        rep_anomaly = float(median(anomalies))
        max_anom = max(anomalies)
        min_anom = min(anomalies)
        spread = max_anom - min_anom

        # Point agreement
        if len(anomalies) == 1:
            point_agreement = "CONSISTENT"
        elif spread <= 1.5:
            point_agreement = "CONSISTENT"
        elif spread <= 3.0:
            point_agreement = "MODERATE_VARIATION"
        else:
            point_agreement = "HIGH_VARIATION"

        # Dominant classification and severity flag
        classifications = [p.anomalies[ClimatologyMetric.AIR_TEMPERATURE.value].classification for p in valid_points]
        severities = [p.anomalies[ClimatologyMetric.AIR_TEMPERATURE.value].severity_flag for p in valid_points]

        # Mode calculation with ties favoring higher severity
        class_rank = {
            AnomalyClassification.INSUFFICIENT_DATA: 0,
            AnomalyClassification.STRONGLY_BELOW_NORMAL: 1,
            AnomalyClassification.BELOW_NORMAL: 2,
            AnomalyClassification.NEAR_NORMAL: 3,
            AnomalyClassification.ABOVE_NORMAL: 4,
            AnomalyClassification.STRONGLY_ABOVE_NORMAL: 5,
        }
        dominant_class = max(classifications, key=lambda c: (classifications.count(c), class_rank.get(c, 0)))

        sev_rank = {
            HistoricalSeverityFlag.HISTORICAL_DATA_UNAVAILABLE: 0,
            HistoricalSeverityFlag.NORMAL: 1,
            HistoricalSeverityFlag.ABOVE_SEASONAL_NORMAL: 2,
            HistoricalSeverityFlag.UNUSUALLY_HOT: 3,
            HistoricalSeverityFlag.NEAR_HISTORICAL_EXTREME: 4,
            HistoricalSeverityFlag.HISTORICAL_EXTREME_EXCEEDED: 5,
        }
        dominant_sev = max(severities, key=lambda s: (severities.count(s), sev_rank.get(s, 0)))

        # Confidence assessment
        conf_rank = {
            AnalysisConfidence.INSUFFICIENT: 0,
            AnalysisConfidence.LOW: 1,
            AnalysisConfidence.MODERATE: 2,
            AnalysisConfidence.HIGH: 3,
        }
        point_confs = [conf_rank.get(p.overall_confidence, 0) for p in valid_points]
        avg_conf_rank = sum(point_confs) / len(point_confs)

        if total_points == 1 or with_clim == 1:
            # Single point capping
            district_conf = AnalysisConfidence.LOW
        elif avg_conf_rank >= 2.5 and point_agreement == "CONSISTENT":
            district_conf = AnalysisConfidence.HIGH
        elif avg_conf_rank >= 1.5:
            district_conf = AnalysisConfidence.MODERATE
        else:
            district_conf = AnalysisConfidence.LOW

        drivers: List[str] = []
        sign = "+" if rep_anomaly >= 0 else ""
        drivers.append(f"District representative anomaly is {sign}{rep_anomaly:.1f}°C across {with_clim}/{total_points} sampled points")
        if missing_clim > 0:
            drivers.append(f"Historical comparison unavailable for {missing_clim} sampled points")

        return DistrictHistoricalContext(
            district_id=district_id,
            district_name=district_name,
            state_id=state_id,
            state_name=state_name,
            sampled_points_count=total_points,
            points_with_climatology=with_clim,
            points_missing_climatology=missing_clim,
            representative_anomaly=rep_anomaly,
            max_anomaly=max_anom,
            min_anomaly=min_anom,
            anomaly_spread=spread,
            dominant_classification=dominant_class,
            dominant_severity_flag=dominant_sev,
            district_confidence=district_conf,
            point_agreement=point_agreement,
            explanation_drivers=drivers,
        )
