"""
Forecast Temporal Analysis Engine (Chapter 2, Unit 2).

Analyzes forecast sequences over time for individual weather points to derive:
- Trend detection (rising/falling/stable heat risk)
- Peak detection (when and how severe)
- Dangerous heat windows (continuous dangerous periods)
- Persistence analysis (duration of dangerous conditions)
- Risk escalation detection (rapid increases)
- Nighttime recovery analysis (environmental cooling capacity)
- Heat event detection (structured forecast events)
- Data quality assessment (sequence confidence)

This is POINT-LEVEL temporal analysis, not district aggregation.
District-level spatial aggregation belongs to later units.

IMPORTANT SCIENTIFIC LIMITATIONS:
- Weather data is model-derived (Open-Meteo), not station observation
- No true forecast model-run identity; uses retrieval lineage
- District boundaries are Census 2011 (may not reflect recent changes)
- Vulnerability profiles are representative baselines, not real-time data
- WBGT and some thermal components are estimated, not directly measured
- Analysis confidence reflects data quality, NOT meteorological forecast skill

TIMEZONE NOTE (Nighttime Analysis):
- All timestamps are stored and processed in UTC.
- Nighttime environmental analysis converts UTC timestamps to IST (Asia/Kolkata, UTC+5:30)
  because resQ currently targets India and nighttime must reflect local environmental
  conditions, not UTC clock hours.
- This conversion is ONLY for nighttime window classification, never for data storage.
- IST nighttime window: 22:00–06:00 IST = 16:30–00:30 UTC.
- Do NOT interpret nighttime analysis as physiological sleep analysis.

FORECAST HORIZON NOTE:
- forecast_horizon_hours in PeakInfo is the hours from retrieved_at to the peak
  forecast_valid_at. This is retrieval-relative horizon, NOT model initialization time.

THRESHOLD CALIBRATION:
- RAPID_CHANGE_THRESHOLD is metric-specific because risk scores (0-100) and
  thermal indices (degrees C) have very different magnitudes. A single universal
  threshold of 2.0 units/hour would classify normal risk-score changes as "rapid".
  Separate thresholds are defined per metric group.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

from forecast import ForecastSequence, ForecastPointRecord, parse_utc_datetime
from thermal import ThermalCategory
from risk import RiskCategory, PriorityLevel


# IST offset (UTC+5:30).  Used ONLY for local nighttime window classification.
_IST_OFFSET = timedelta(hours=5, minutes=30)

# Local nighttime in IST: 22:00–06:00.  In UTC: 16:30–00:30 the same/next day.
# We use integer IST hours [22, 23, 0, 1, 2, 3, 4, 5] for the check.
_NIGHTTIME_IST_HOURS = {22, 23, 0, 1, 2, 3, 4, 5}

# Minimum number of chronological points for meaningful analysis.
_MIN_ANALYSIS_POINTS = 3


def _to_ist_hour(utc_dt: datetime) -> int:
    """Return the IST hour (0-23) for a UTC datetime."""
    ist_dt = utc_dt + _IST_OFFSET
    return ist_dt.hour


class TrendDirection(str, Enum):
    """Direction of temporal change for a metric."""
    RISING = "RISING"
    FALLING = "FALLING"
    STABLE = "STABLE"
    RAPIDLY_RISING = "RAPIDLY_RISING"
    RAPIDLY_FALLING = "RAPIDLY_FALLING"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class EscalationStatus(str, Enum):
    """Risk escalation pattern over forecast horizon."""
    NO_ESCALATION = "NO_ESCALATION"
    GRADUAL_ESCALATION = "GRADUAL_ESCALATION"
    RAPID_ESCALATION = "RAPID_ESCALATION"
    SEVERE_ESCALATION = "SEVERE_ESCALATION"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class NighttimeRecovery(str, Enum):
    """Environmental nighttime cooling capacity assessment (IST local time)."""
    ADEQUATE_RECOVERY = "ADEQUATE_RECOVERY"
    LIMITED_RECOVERY = "LIMITED_RECOVERY"
    POOR_RECOVERY = "POOR_RECOVERY"
    SEVERE_RECOVERY_FAILURE = "SEVERE_RECOVERY_FAILURE"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class PersistenceCategory(str, Enum):
    """Duration classification for dangerous heat periods."""
    ISOLATED = "ISOLATED"
    SHORT_DURATION = "SHORT_DURATION"
    EXTENDED = "EXTENDED"
    MULTI_DAY = "MULTI_DAY"
    PROLONGED = "PROLONGED"
    INSUFFICIENT_DATA = "INSUFFICIENT_DATA"


class AnalysisConfidence(str, Enum):
    """Confidence in temporal analysis based on sequence quality."""
    HIGH = "HIGH"
    MODERATE = "MODERATE"
    LOW = "LOW"
    INSUFFICIENT = "INSUFFICIENT"


@dataclass
class TrendAnalysis:
    """Trend analysis for a specific metric."""
    metric_name: str
    direction: TrendDirection
    start_value: Optional[float]
    end_value: Optional[float]
    rate_of_change: Optional[float]  # units per hour
    confidence: str
    reason: str


@dataclass
class PeakInfo:
    """Information about a detected peak."""
    metric_name: str
    peak_value: Optional[float]
    peak_time: Optional[datetime]
    # Hours from retrieved_at to peak forecast_valid_at (retrieval-relative horizon).
    # None if retrieved_at is unavailable.  NOT model-run horizon.
    forecast_horizon_hours: Optional[float]
    category: Optional[str]
    is_overall_peak: bool


@dataclass
class DangerousWindow:
    """Continuous period of dangerous conditions."""
    start_time: Optional[datetime]
    end_time: Optional[datetime]
    duration_hours: Optional[float]
    condition: str  # "HIGH_OR_ABOVE_RISK", "DANGEROUS_UTCI", etc.
    peak_severity: Optional[str]
    peak_value: Optional[float]


@dataclass
class HeatEvent:
    """Structured forecast heat event."""
    event_id: str = ""
    start_time: Optional[datetime] = None
    peak_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    duration_hours: Optional[float] = None
    peak_risk_score: Optional[float] = None
    peak_risk_category: Optional[str] = None
    peak_utci: Optional[float] = None
    peak_wbgt: Optional[float] = None
    peak_temperature: Optional[float] = None
    escalation_status: EscalationStatus = EscalationStatus.INSUFFICIENT_DATA
    nighttime_recovery: NighttimeRecovery = NighttimeRecovery.INSUFFICIENT_DATA
    persistence_category: PersistenceCategory = PersistenceCategory.INSUFFICIENT_DATA
    summary: str = ""


class NighttimeAnalysis:
    """Nighttime environmental recovery analysis (IST local time)."""
    def __init__(
        self,
        assessment: NighttimeRecovery = NighttimeRecovery.INSUFFICIENT_DATA,
        hottest_night_minimum: Optional[float] = None,
        hottest_night_time: Optional[datetime] = None,
        repeated_hot_nights: int = 0,
        nights_above_threshold: Optional[List[Tuple[datetime, float]]] = None,
        explanation: str = ""
    ):
        self.assessment = assessment
        self.hottest_night_minimum = hottest_night_minimum
        self.hottest_night_time = hottest_night_time
        self.repeated_hot_nights = repeated_hot_nights
        self.nights_above_threshold = nights_above_threshold if nights_above_threshold is not None else []
        self.explanation = explanation


def _default_nighttime_analysis() -> NighttimeAnalysis:
    """Factory function for default nighttime analysis."""
    return NighttimeAnalysis(
        assessment=NighttimeRecovery.INSUFFICIENT_DATA,
        hottest_night_minimum=None,
        hottest_night_time=None,
        repeated_hot_nights=0,
        nights_above_threshold=[],
        explanation=""
    )


@dataclass
class ForecastTemporalAssessment:
    """Complete temporal analysis for a forecast sequence."""

    # Identity / Provenance
    source: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    requested_latitude: Optional[float] = None
    requested_longitude: Optional[float] = None
    district_id: Optional[str] = None
    district_name: Optional[str] = None
    state_id: Optional[str] = None
    state_name: Optional[str] = None
    forecast_snapshot_id: Optional[str] = None
    retrieved_at: Optional[datetime] = None
    analysis_generated_at: Optional[datetime] = None
    forecast_lineage_type: str = "RETRIEVAL"

    # Forecast Range
    forecast_start: Optional[datetime] = None
    forecast_end: Optional[datetime] = None
    forecast_horizon_hours: Optional[float] = None
    record_count: int = 0

    # Trend Analysis
    risk_trend: Optional[TrendAnalysis] = None
    utci_trend: Optional[TrendAnalysis] = None
    wbgt_trend: Optional[TrendAnalysis] = None
    heat_index_trend: Optional[TrendAnalysis] = None
    temperature_trend: Optional[TrendAnalysis] = None

    # Peak Analysis
    peak_risk: Optional[PeakInfo] = None
    peak_utci: Optional[PeakInfo] = None
    peak_wbgt: Optional[PeakInfo] = None
    peak_heat_index: Optional[PeakInfo] = None
    peak_temperature: Optional[PeakInfo] = None

    # Persistence
    dangerous_hours: int = 0
    consecutive_dangerous_hours: int = 0
    max_consecutive_dangerous_hours: int = 0
    dangerous_windows: List[DangerousWindow] = field(default_factory=list)
    persistence_category: PersistenceCategory = PersistenceCategory.INSUFFICIENT_DATA

    # Escalation
    escalation_status: EscalationStatus = EscalationStatus.INSUFFICIENT_DATA
    time_to_peak_hours: Optional[float] = None
    escalation_summary: str = ""

    # Nighttime Recovery (IST local time)
    nighttime_analysis: NighttimeAnalysis = field(default_factory=_default_nighttime_analysis)

    # Heat Events
    detected_events: List[HeatEvent] = field(default_factory=list)

    # Quality
    sequence_quality: str = ""
    analysis_confidence: AnalysisConfidence = AnalysisConfidence.INSUFFICIENT
    warnings: List[str] = field(default_factory=list)

    # Explainability
    primary_forecast_drivers: List[str] = field(default_factory=list)
    temporal_summary: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Convert to JSON-serializable dictionary."""
        return {
            "identity": {
                "source": self.source,
                "latitude": self.latitude,
                "longitude": self.longitude,
                "requested_latitude": self.requested_latitude,
                "requested_longitude": self.requested_longitude,
                "district_id": self.district_id,
                "district_name": self.district_name,
                "state_id": self.state_id,
                "state_name": self.state_name,
                "forecast_snapshot_id": self.forecast_snapshot_id,
                "retrieved_at": self.retrieved_at.isoformat() if self.retrieved_at else None,
                "analysis_generated_at": self.analysis_generated_at.isoformat() if self.analysis_generated_at else None,
                "forecast_lineage_type": self.forecast_lineage_type,
            },
            "forecast_range": {
                "forecast_start": self.forecast_start.isoformat() if self.forecast_start else None,
                "forecast_end": self.forecast_end.isoformat() if self.forecast_end else None,
                "forecast_horizon_hours": self.forecast_horizon_hours,
                "record_count": self.record_count,
            },
            "trend_analysis": {
                "risk_trend": self._trend_to_dict(self.risk_trend),
                "utci_trend": self._trend_to_dict(self.utci_trend),
                "wbgt_trend": self._trend_to_dict(self.wbgt_trend),
                "heat_index_trend": self._trend_to_dict(self.heat_index_trend),
                "temperature_trend": self._trend_to_dict(self.temperature_trend),
            },
            "peak_analysis": {
                "peak_risk": self._peak_to_dict(self.peak_risk),
                "peak_utci": self._peak_to_dict(self.peak_utci),
                "peak_wbgt": self._peak_to_dict(self.peak_wbgt),
                "peak_heat_index": self._peak_to_dict(self.peak_heat_index),
                "peak_temperature": self._peak_to_dict(self.peak_temperature),
            },
            "persistence": {
                "dangerous_hours": self.dangerous_hours,
                "consecutive_dangerous_hours": self.consecutive_dangerous_hours,
                "max_consecutive_dangerous_hours": self.max_consecutive_dangerous_hours,
                "dangerous_windows": [self._window_to_dict(w) for w in self.dangerous_windows],
                "persistence_category": self.persistence_category.value,
            },
            "escalation": {
                "escalation_status": self.escalation_status.value,
                "time_to_peak_hours": self.time_to_peak_hours,
                "escalation_summary": self.escalation_summary,
            },
            "nighttime_recovery": {
                "assessment": self.nighttime_analysis.assessment.value,
                "hottest_night_minimum": self.nighttime_analysis.hottest_night_minimum,
                "hottest_night_time": self.nighttime_analysis.hottest_night_time.isoformat() if self.nighttime_analysis.hottest_night_time else None,
                "repeated_hot_nights": self.nighttime_analysis.repeated_hot_nights,
                "nights_above_threshold": [(t.isoformat(), v) for t, v in self.nighttime_analysis.nights_above_threshold],
                "explanation": self.nighttime_analysis.explanation,
                "timezone_note": "IST (UTC+5:30) nighttime window 22:00-06:00",
            },
            "heat_events": [self._event_to_dict(e) for e in self.detected_events],
            "quality": {
                "sequence_quality": self.sequence_quality,
                "analysis_confidence": self.analysis_confidence.value,
                "warnings": self.warnings,
            },
            "explainability": {
                "primary_forecast_drivers": self.primary_forecast_drivers,
                "temporal_summary": self.temporal_summary,
            },
        }

    def _trend_to_dict(self, trend: Optional[TrendAnalysis]) -> Optional[Dict[str, Any]]:
        if not trend:
            return None
        return {
            "metric_name": trend.metric_name,
            "direction": trend.direction.value,
            "start_value": trend.start_value,
            "end_value": trend.end_value,
            "rate_of_change": trend.rate_of_change,
            "confidence": trend.confidence,
            "reason": trend.reason,
        }

    def _peak_to_dict(self, peak: Optional[PeakInfo]) -> Optional[Dict[str, Any]]:
        if not peak:
            return None
        return {
            "metric_name": peak.metric_name,
            "peak_value": peak.peak_value,
            "peak_time": peak.peak_time.isoformat() if peak.peak_time else None,
            "forecast_horizon_hours": peak.forecast_horizon_hours,
            "category": peak.category,
            "is_overall_peak": peak.is_overall_peak,
        }

    def _window_to_dict(self, window: DangerousWindow) -> Dict[str, Any]:
        return {
            "start_time": window.start_time.isoformat() if window.start_time else None,
            "end_time": window.end_time.isoformat() if window.end_time else None,
            "duration_hours": window.duration_hours,
            "condition": window.condition,
            "peak_severity": window.peak_severity,
            "peak_value": window.peak_value,
        }

    def _event_to_dict(self, event: HeatEvent) -> Dict[str, Any]:
        return {
            "event_id": event.event_id,
            "start_time": event.start_time.isoformat() if event.start_time else None,
            "peak_time": event.peak_time.isoformat() if event.peak_time else None,
            "end_time": event.end_time.isoformat() if event.end_time else None,
            "duration_hours": event.duration_hours,
            "peak_risk_score": event.peak_risk_score,
            "peak_risk_category": event.peak_risk_category,
            "peak_utci": event.peak_utci,
            "peak_wbgt": event.peak_wbgt,
            "peak_temperature": event.peak_temperature,
            "escalation_status": event.escalation_status.value,
            "nighttime_recovery": event.nighttime_recovery.value,
            "persistence_category": event.persistence_category.value,
            "summary": event.summary,
        }


class TemporalAnalysisEngine:
    """
    Main temporal analysis engine for forecast sequences.

    Analyzes temporal behavior of heat risk and thermal metrics across
    forecast sequences to support early-warning and decision-making.

    All timestamps remain internally in UTC.  Nighttime analysis converts to
    IST (UTC+5:30) for window classification only.
    """

    # Thresholds for dangerous conditions (triggers a dangerous window / event)
    DANGEROUS_UTCI_THRESHOLD = 32.0   # HIGH thermal stress (UTCI ≥ 32 °C)
    DANGEROUS_WBGT_THRESHOLD = 29.4   # HIGH occupational risk (WBGT ≥ 29.4 °C)
    DANGEROUS_HI_THRESHOLD = 32.2     # HIGH heat index (HI ≥ 32.2 °C)
    HIGH_RISK_THRESHOLD = 50.0        # HIGH human risk score (≥ 50 / 100)

    # Nighttime environmental cooling thresholds (WHO / NDMA guidelines, °C)
    NIGHTTIME_RECOVERY_ADEQUATE = 22.0   # Below this → good cooling
    NIGHTTIME_RECOVERY_LIMITED = 25.0    # 22–25 → limited
    NIGHTTIME_RECOVERY_POOR = 27.0       # 25–27 → poor; above → severe failure

    # -------------------------------------------------------------------
    # Trend analysis thresholds (metric-specific — see module docstring)
    # -------------------------------------------------------------------
    # Risk score is 0-100.  5 units/hour on that scale is moderate, not rapid.
    # A realistic "rapid" rise in risk is ~10+ points/hour (e.g. score 30→80
    # over a 5-hour afternoon).
    RAPID_CHANGE_THRESHOLD_RISK = 10.0   # risk-score units / hour

    # Thermal indices are in °C.  2 °C/hour is a meaningful fast change for UTCI/WBGT.
    RAPID_CHANGE_THRESHOLD_THERMAL = 2.0  # °C / hour

    # Default for any metric that does not have a dedicated threshold
    RAPID_CHANGE_THRESHOLD = 2.0

    MIN_TREND_POINTS = 3  # minimum chronological points for trend analysis

    # Escalation thresholds (hours from start to reaching a high category)
    SEVERE_ESCALATION_HOURS = 6    # reaching EXTREME within this → SEVERE
    RAPID_ESCALATION_HOURS = 12    # reaching VERY_HIGH within this → RAPID

    # Minimum points below which confidence is capped at LOW regardless of issues
    MIN_POINTS_FOR_MODERATE_CONFIDENCE = 3
    MIN_POINTS_FOR_HIGH_CONFIDENCE = 6

    @classmethod
    def analyze_sequence(cls, sequence: ForecastSequence) -> ForecastTemporalAssessment:
        """
        Perform complete temporal analysis on a forecast sequence.

        Args:
            sequence: Validated forecast sequence from Unit 1

        Returns:
            Comprehensive temporal assessment
        """
        if not sequence.usable_for_analysis or not sequence.chronological_points():
            return cls._insufficient_data_assessment(sequence)

        points = sequence.chronological_points()

        # Extract metric time series
        risk_scores = cls._extract_metric_series(points, "risk_score")
        utci_values = cls._extract_metric_series(points, "utci")
        wbgt_values = cls._extract_metric_series(points, "wbgt")
        hi_values = cls._extract_metric_series(points, "heat_index")
        temp_values = cls._extract_metric_series(points, "temperature")

        # Identity and provenance
        first_point = points[0]
        retrieved_at = parse_utc_datetime(sequence.retrieved_at)

        assessment = ForecastTemporalAssessment(
            source=sequence.source,
            latitude=first_point.returned_latitude,
            longitude=first_point.returned_longitude,
            requested_latitude=first_point.requested_latitude,
            requested_longitude=first_point.requested_longitude,
            district_id=first_point.district_id,
            district_name=cls._get_nested(first_point, "risk_result", "district_name"),
            state_id=cls._get_nested(first_point, "risk_result", "state_id"),
            state_name=cls._get_nested(first_point, "risk_result", "state_name"),
            forecast_snapshot_id=sequence.snapshot_id,
            retrieved_at=retrieved_at,
            analysis_generated_at=datetime.now(timezone.utc),
            forecast_lineage_type=first_point.forecast_lineage_type,
            forecast_start=parse_utc_datetime(points[0].forecast_valid_at),
            forecast_end=parse_utc_datetime(points[-1].forecast_valid_at),
            forecast_horizon_hours=cls._calculate_horizon_hours(points),
            record_count=len(points),
            detected_events=[],
            warnings=[],
        )

        # Assess sequence quality
        quality_issues = [issue.code.value for issue in sequence.issues]
        assessment.sequence_quality = "GOOD" if not quality_issues else f"ISSUES: {', '.join(quality_issues)}"
        assessment.analysis_confidence = cls._assess_confidence(sequence, points)

        # Trend analysis (metric-specific rapid thresholds)
        assessment.risk_trend = cls._analyze_trend(
            risk_scores, "Human Heat Risk Score",
            rapid_threshold=cls.RAPID_CHANGE_THRESHOLD_RISK
        )
        assessment.utci_trend = cls._analyze_trend(
            utci_values, "UTCI",
            rapid_threshold=cls.RAPID_CHANGE_THRESHOLD_THERMAL
        )
        assessment.wbgt_trend = cls._analyze_trend(
            wbgt_values, "WBGT",
            rapid_threshold=cls.RAPID_CHANGE_THRESHOLD_THERMAL
        )
        assessment.heat_index_trend = cls._analyze_trend(
            hi_values, "Heat Index",
            rapid_threshold=cls.RAPID_CHANGE_THRESHOLD_THERMAL
        )
        assessment.temperature_trend = cls._analyze_trend(
            temp_values, "Air Temperature",
            rapid_threshold=cls.RAPID_CHANGE_THRESHOLD_THERMAL
        )

        # Peak analysis
        assessment.peak_risk = cls._find_peak(
            risk_scores, "Human Risk Score",
            cls._risk_category_from_score, retrieved_at
        )
        assessment.peak_utci = cls._find_peak(
            utci_values, "UTCI",
            cls._utci_category_from_value, retrieved_at
        )
        assessment.peak_wbgt = cls._find_peak(
            wbgt_values, "WBGT",
            cls._wbgt_category_from_value, retrieved_at
        )
        assessment.peak_heat_index = cls._find_peak(
            hi_values, "Heat Index",
            cls._hi_category_from_value, retrieved_at
        )
        assessment.peak_temperature = cls._find_peak(
            temp_values, "Air Temperature",
            None, retrieved_at
        )

        # Mark overall peak
        cls._mark_overall_peak(assessment)

        # Persistence and dangerous windows
        dangerous_windows = cls._detect_dangerous_windows(
            points, risk_scores, utci_values, wbgt_values
        )
        assessment.dangerous_windows = dangerous_windows
        assessment.dangerous_hours = sum(w.duration_hours or 0 for w in dangerous_windows)
        assessment.max_consecutive_dangerous_hours = max(
            [w.duration_hours or 0 for w in dangerous_windows], default=0
        )
        assessment.consecutive_dangerous_hours = assessment.max_consecutive_dangerous_hours
        assessment.persistence_category = cls._classify_persistence(
            assessment.dangerous_hours,
            assessment.max_consecutive_dangerous_hours,
            points,
        )

        # Escalation analysis
        escalation_info = cls._analyze_escalation(risk_scores, points)
        assessment.escalation_status = escalation_info["status"]
        assessment.time_to_peak_hours = escalation_info["time_to_peak"]
        assessment.escalation_summary = escalation_info["summary"]

        # Nighttime recovery analysis (IST local time)
        assessment.nighttime_analysis = cls._analyze_nighttime_recovery(
            points, temp_values
        )

        # Heat event detection
        assessment.detected_events = cls._detect_heat_events(
            points, assessment, escalation_info
        )

        # Explainability
        assessment.primary_forecast_drivers = cls._generate_forecast_drivers(assessment)
        assessment.temporal_summary = cls._generate_temporal_summary(assessment)

        # Warnings from sequence issues
        assessment.warnings = [issue.detail for issue in sequence.issues]

        return assessment

    @classmethod
    def _insufficient_data_assessment(
        cls, sequence: ForecastSequence
    ) -> ForecastTemporalAssessment:
        """Return assessment for sequences with insufficient data."""
        return ForecastTemporalAssessment(
            source=sequence.source,
            latitude=None,
            longitude=None,
            requested_latitude=None,
            requested_longitude=None,
            district_id=None,
            district_name=None,
            state_id=None,
            state_name=None,
            forecast_snapshot_id=sequence.snapshot_id,
            retrieved_at=parse_utc_datetime(sequence.retrieved_at),
            analysis_generated_at=datetime.now(timezone.utc),
            forecast_lineage_type="RETRIEVAL",
            forecast_start=None,
            forecast_end=None,
            forecast_horizon_hours=None,
            record_count=len(sequence.points),
            risk_trend=None,
            utci_trend=None,
            wbgt_trend=None,
            heat_index_trend=None,
            temperature_trend=None,
            peak_risk=None,
            peak_utci=None,
            peak_wbgt=None,
            peak_heat_index=None,
            peak_temperature=None,
            dangerous_hours=0,
            consecutive_dangerous_hours=0,
            max_consecutive_dangerous_hours=0,
            dangerous_windows=[],
            persistence_category=PersistenceCategory.INSUFFICIENT_DATA,
            escalation_status=EscalationStatus.INSUFFICIENT_DATA,
            time_to_peak_hours=None,
            escalation_summary="Insufficient data for escalation analysis",
            nighttime_analysis=NighttimeAnalysis(
                assessment=NighttimeRecovery.INSUFFICIENT_DATA,
                hottest_night_minimum=None,
                hottest_night_time=None,
                repeated_hot_nights=0,
                nights_above_threshold=[],
                explanation="Insufficient data for nighttime analysis",
            ),
            detected_events=[],
            sequence_quality="UNUSABLE",
            analysis_confidence=AnalysisConfidence.INSUFFICIENT,
            warnings=[issue.detail for issue in sequence.issues],
            primary_forecast_drivers=["Insufficient forecast data for temporal analysis"],
            temporal_summary="Forecast sequence has insufficient data for temporal analysis",
        )

    @classmethod
    def _extract_metric_series(
        cls,
        points: List[ForecastPointRecord],
        metric_name: str,
    ) -> List[Tuple[datetime, Optional[float]]]:
        """Extract time series for a specific metric."""
        series = []
        for point in points:
            valid_at = parse_utc_datetime(point.forecast_valid_at)
            if not valid_at:
                continue

            value = None
            if metric_name == "risk_score":
                value = cls._get_nested(point, "risk_result", "risk_score")
            elif metric_name == "utci":
                value = cls._get_nested(point, "thermal_result", "utci", "value")
            elif metric_name == "wbgt":
                value = cls._get_nested(point, "thermal_result", "wbgt", "value")
            elif metric_name == "heat_index":
                value = cls._get_nested(point, "thermal_result", "heat_index", "value")
            elif metric_name == "temperature":
                value = cls._get_nested(point, "weather", "temperature")

            series.append((valid_at, value))
        return series

    @classmethod
    def _get_nested(cls, obj: Any, *paths: str, default: Any = None) -> Any:
        """Safely get nested dictionary values or object attributes."""
        current = obj
        for path in paths:
            if isinstance(current, dict):
                current = current.get(path)
            elif hasattr(current, path):
                current = getattr(current, path)
            else:
                return default
            if current is None:
                return default
        return current

    @classmethod
    def _calculate_horizon_hours(
        cls, points: List[ForecastPointRecord]
    ) -> Optional[float]:
        """Calculate total forecast horizon in hours (last valid_at minus first valid_at)."""
        if len(points) < 2:
            return None
        start = parse_utc_datetime(points[0].forecast_valid_at)
        end = parse_utc_datetime(points[-1].forecast_valid_at)
        if start and end:
            return (end - start).total_seconds() / 3600.0
        return None

    @classmethod
    def _assess_confidence(
        cls,
        sequence: ForecastSequence,
        points: List[ForecastPointRecord],
    ) -> AnalysisConfidence:
        """
        Assess confidence in temporal analysis based on sequence quality.

        Rules (in priority order):
        1. Not usable → INSUFFICIENT
        2. Fewer than MIN_TREND_POINTS chronological points → LOW
        3. Critical timestamp/source issues → LOW
        4. Quality issues (gaps, irregular intervals) → MODERATE
        5. Missing critical metrics in first few points → LOW
        6. Very short sequence (< MIN_POINTS_FOR_MODERATE_CONFIDENCE) → MODERATE
        7. Adequate sequence (< MIN_POINTS_FOR_HIGH_CONFIDENCE) → MODERATE
        8. Otherwise → HIGH
        """
        if not sequence.usable_for_analysis:
            return AnalysisConfidence.INSUFFICIENT

        n = len(points)

        # Fewer than minimum analysis points → LOW (insufficient temporal evidence)
        if n < cls.MIN_TREND_POINTS:
            return AnalysisConfidence.LOW

        issue_codes = {issue.code.value for issue in sequence.issues}

        # Critical issues that indicate fundamental data problems
        critical_issues = {
            "MIXED_SOURCE", "MIXED_LOCATION", "MISSING_VALID_TIMESTAMP",
            "MISSING_RETRIEVAL_TIMESTAMP", "INVALID_TIMESTAMP", "NAIVE_TIMESTAMP",
        }
        if critical_issues & issue_codes:
            return AnalysisConfidence.LOW

        # Quality issues that moderately reduce confidence
        quality_issues = {"FORECAST_GAP", "IRREGULAR_INTERVAL", "DUPLICATE_VALID_TIMESTAMP"}
        if quality_issues & issue_codes:
            return AnalysisConfidence.MODERATE

        # Check critical metric completeness over first min(5, n) points
        check_n = min(5, n)
        missing_risk = sum(
            1 for p in points[:check_n]
            if not cls._get_nested(p, "risk_result", "risk_score")
        )
        if missing_risk >= check_n:
            # All checked points are missing risk data → LOW
            return AnalysisConfidence.LOW
        if missing_risk > 0:
            return AnalysisConfidence.MODERATE

        # Sequence length-based caps
        if n < cls.MIN_POINTS_FOR_HIGH_CONFIDENCE:
            return AnalysisConfidence.MODERATE

        return AnalysisConfidence.HIGH

    @classmethod
    def _analyze_trend(
        cls,
        series: List[Tuple[datetime, Optional[float]]],
        metric_name: str,
        rapid_threshold: float = 2.0,
    ) -> TrendAnalysis:
        """
        Analyze trend direction and rate of change for a metric.

        Uses a metric-specific rapid_threshold so that risk-score changes
        (0-100 scale) are not incorrectly classified as "rapid" using a
        thermal-degree threshold.
        """
        if len(series) < cls.MIN_TREND_POINTS:
            return TrendAnalysis(
                metric_name=metric_name,
                direction=TrendDirection.INSUFFICIENT_DATA,
                start_value=None,
                end_value=None,
                rate_of_change=None,
                confidence="LOW",
                reason=f"Insufficient data points ({len(series)} < {cls.MIN_TREND_POINTS})",
            )

        # Filter to valid values
        valid_points = [(t, v) for t, v in series if v is not None]
        if len(valid_points) < cls.MIN_TREND_POINTS:
            return TrendAnalysis(
                metric_name=metric_name,
                direction=TrendDirection.INSUFFICIENT_DATA,
                start_value=None,
                end_value=None,
                rate_of_change=None,
                confidence="LOW",
                reason=f"Insufficient valid values ({len(valid_points)} < {cls.MIN_TREND_POINTS})",
            )

        # Sort by time
        valid_points.sort(key=lambda x: x[0])

        start_time, start_value = valid_points[0]
        end_time, end_value = valid_points[-1]

        # Calculate simple linear trend
        time_span_hours = (end_time - start_time).total_seconds() / 3600.0
        if time_span_hours == 0:
            return TrendAnalysis(
                metric_name=metric_name,
                direction=TrendDirection.STABLE,
                start_value=start_value,
                end_value=end_value,
                rate_of_change=0.0,
                confidence="HIGH",
                reason="Zero time span between points",
            )

        rate_of_change = (end_value - start_value) / time_span_hours

        # Determine direction using metric-appropriate threshold
        if abs(rate_of_change) < 0.1:
            direction = TrendDirection.STABLE
            reason = f"Minimal change ({rate_of_change:.3f} units/hour)"
        elif rate_of_change > rapid_threshold:
            direction = TrendDirection.RAPIDLY_RISING
            reason = f"Rapid increase ({rate_of_change:.2f} units/hour)"
        elif rate_of_change < -rapid_threshold:
            direction = TrendDirection.RAPIDLY_FALLING
            reason = f"Rapid decrease ({rate_of_change:.2f} units/hour)"
        elif rate_of_change > 0:
            direction = TrendDirection.RISING
            reason = f"Gradual increase ({rate_of_change:.2f} units/hour)"
        else:
            direction = TrendDirection.FALLING
            reason = f"Gradual decrease ({rate_of_change:.2f} units/hour)"

        return TrendAnalysis(
            metric_name=metric_name,
            direction=direction,
            start_value=start_value,
            end_value=end_value,
            rate_of_change=rate_of_change,
            confidence="HIGH",
            reason=reason,
        )

    @classmethod
    def _find_peak(
        cls,
        series: List[Tuple[datetime, Optional[float]]],
        metric_name: str,
        category_func,
        retrieved_at: Optional[datetime] = None,
    ) -> PeakInfo:
        """
        Find peak value and its timing.

        forecast_horizon_hours is calculated as (peak_forecast_valid_at - retrieved_at)
        using retrieval lineage.  Returns None if retrieved_at is unavailable.
        This is NOT model-run horizon.
        """
        valid_points = [(t, v) for t, v in series if v is not None]
        if not valid_points:
            return PeakInfo(
                metric_name=metric_name,
                peak_value=None,
                peak_time=None,
                forecast_horizon_hours=None,
                category=None,
                is_overall_peak=False,
            )

        # Find maximum
        peak_time, peak_value = max(valid_points, key=lambda x: x[1])

        # Calculate forecast horizon at peak (retrieval-relative)
        forecast_horizon = None
        if retrieved_at is not None and peak_time is not None:
            try:
                delta = peak_time - retrieved_at
                forecast_horizon = delta.total_seconds() / 3600.0
            except (TypeError, AttributeError):
                forecast_horizon = None

        # Determine category
        category = None
        if category_func and peak_value is not None:
            category = category_func(peak_value)

        return PeakInfo(
            metric_name=metric_name,
            peak_value=peak_value,
            peak_time=peak_time,
            forecast_horizon_hours=forecast_horizon,
            category=category,
            is_overall_peak=False,
        )

    @classmethod
    def _risk_category_from_score(cls, score: float) -> str:
        """Convert risk score to category string."""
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

    @classmethod
    def _utci_category_from_value(cls, value: float) -> str:
        """Convert UTCI to thermal category string."""
        if value < 26.0:
            return "LOW"
        elif value < 32.0:
            return "MODERATE"
        elif value < 38.0:
            return "HIGH"
        elif value < 46.0:
            return "VERY_HIGH"
        else:
            return "EXTREME"

    @classmethod
    def _wbgt_category_from_value(cls, value: float) -> str:
        """Convert WBGT to thermal category string."""
        if value < 26.7:
            return "LOW"
        elif value < 29.4:
            return "MODERATE"
        elif value < 31.1:
            return "HIGH"
        elif value < 32.2:
            return "VERY_HIGH"
        else:
            return "EXTREME"

    @classmethod
    def _hi_category_from_value(cls, value: float) -> str:
        """Convert Heat Index to thermal category string."""
        if value < 27.0:
            return "LOW"
        elif value < 32.2:
            return "MODERATE"
        elif value < 40.6:
            return "HIGH"
        elif value < 54.4:
            return "VERY_HIGH"
        else:
            return "EXTREME"

    @classmethod
    def _mark_overall_peak(cls, assessment: ForecastTemporalAssessment):
        """Mark which peak represents the overall most severe condition."""
        peaks = [
            ("risk", assessment.peak_risk),
            ("utci", assessment.peak_utci),
            ("wbgt", assessment.peak_wbgt),
            ("hi", assessment.peak_heat_index),
            ("temp", assessment.peak_temperature),
        ]

        # Normalize to comparable scale (0-1)
        normalized = []
        for name, peak in peaks:
            if peak and peak.peak_value is not None:
                if name == "risk":
                    norm = peak.peak_value / 100.0
                elif name in ["utci", "wbgt", "hi", "temp"]:
                    norm = (peak.peak_value + 10) / 60.0  # Rough normalization
                else:
                    norm = 0.5
                normalized.append((norm, peak))

        if normalized:
            _, overall_peak = max(normalized, key=lambda x: x[0])
            overall_peak.is_overall_peak = True

    @classmethod
    def _detect_dangerous_windows(
        cls,
        points: List[ForecastPointRecord],
        risk_scores: List[Tuple[datetime, Optional[float]]],
        utci_values: List[Tuple[datetime, Optional[float]]],
        wbgt_values: List[Tuple[datetime, Optional[float]]],
    ) -> List[DangerousWindow]:
        """
        Detect continuous periods of dangerous conditions.

        A window is a continuous block of hourly timestamps where dangerous
        conditions are present.  A gap of more than 1 hour breaks continuity.
        """
        windows = []

        # Build a time-indexed map of dangerous conditions
        dangerous_map: Dict[datetime, Tuple[str, str, float]] = {}

        for t, risk in risk_scores:
            if risk is not None and risk >= cls.HIGH_RISK_THRESHOLD:
                dangerous_map[t] = (
                    "HIGH_OR_ABOVE_RISK",
                    cls._risk_category_from_score(risk),
                    risk,
                )

        for t, utci in utci_values:
            if utci is not None and utci >= cls.DANGEROUS_UTCI_THRESHOLD:
                existing = dangerous_map.get(t)
                if existing:
                    if utci > existing[2]:
                        dangerous_map[t] = (
                            "DANGEROUS_UTCI",
                            cls._utci_category_from_value(utci),
                            utci,
                        )
                else:
                    dangerous_map[t] = (
                        "DANGEROUS_UTCI",
                        cls._utci_category_from_value(utci),
                        utci,
                    )

        for t, wbgt in wbgt_values:
            if wbgt is not None and wbgt >= cls.DANGEROUS_WBGT_THRESHOLD:
                existing = dangerous_map.get(t)
                if existing:
                    if wbgt > existing[2]:
                        dangerous_map[t] = (
                            "DANGEROUS_WBGT",
                            cls._wbgt_category_from_value(wbgt),
                            wbgt,
                        )
                else:
                    dangerous_map[t] = (
                        "DANGEROUS_WBGT",
                        cls._wbgt_category_from_value(wbgt),
                        wbgt,
                    )

        if not dangerous_map:
            return windows

        # Group into continuous windows (allow 1-hour gaps)
        sorted_times = sorted(dangerous_map.keys())
        current_window: List[datetime] = []
        expected_next: Optional[datetime] = None

        for t in sorted_times:
            if expected_next is None:
                current_window = [t]
                expected_next = t + timedelta(hours=1)
            elif (t - expected_next).total_seconds() <= 3600:  # Within 1 hour
                current_window.append(t)
                expected_next = t + timedelta(hours=1)
            else:
                # Window break
                if len(current_window) >= 2:
                    windows.append(cls._create_window(current_window, dangerous_map))
                current_window = [t]
                expected_next = t + timedelta(hours=1)

        # Don't forget the last window
        if len(current_window) >= 2:
            windows.append(cls._create_window(current_window, dangerous_map))

        return windows

    @classmethod
    def _create_window(
        cls,
        times: List[datetime],
        dangerous_map: Dict[datetime, Tuple[str, str, float]],
    ) -> DangerousWindow:
        """Create a dangerous window from a list of consecutive times."""
        start = min(times)
        end = max(times)
        duration = (end - start).total_seconds() / 3600.0 + 1  # +1 includes both endpoints

        peak_severity = None
        peak_value = None
        condition = dangerous_map[times[0]][0]

        for t in times:
            _, severity, value = dangerous_map[t]
            if peak_value is None or value > peak_value:
                peak_value = value
                peak_severity = severity

        return DangerousWindow(
            start_time=start,
            end_time=end,
            duration_hours=duration,
            condition=condition,
            peak_severity=peak_severity,
            peak_value=peak_value,
        )

    @classmethod
    def _classify_persistence(
        cls,
        total_hours: float,
        max_consecutive: float,
        points: List[ForecastPointRecord],
    ) -> PersistenceCategory:
        """Classify the persistence of dangerous conditions."""
        if total_hours == 0:
            return PersistenceCategory.ISOLATED
        elif max_consecutive < 3:
            return PersistenceCategory.SHORT_DURATION
        elif max_consecutive < 12:
            return PersistenceCategory.EXTENDED
        elif max_consecutive < 24:
            return PersistenceCategory.MULTI_DAY
        else:
            return PersistenceCategory.PROLONGED

    @classmethod
    def _analyze_escalation(
        cls,
        risk_scores: List[Tuple[datetime, Optional[float]]],
        points: List[ForecastPointRecord],
    ) -> Dict[str, Any]:
        """Analyze risk escalation pattern."""
        valid_points = [(t, v) for t, v in risk_scores if v is not None]
        if len(valid_points) < 2:
            return {
                "status": EscalationStatus.INSUFFICIENT_DATA,
                "time_to_peak": None,
                "summary": "Insufficient data for escalation analysis",
            }

        valid_points.sort(key=lambda x: x[0])

        start_time, start_value = valid_points[0]
        peak_time, peak_value = max(valid_points, key=lambda x: x[1])

        # Calculate time to peak
        time_to_peak = (peak_time - start_time).total_seconds() / 3600.0

        start_category = cls._risk_category_from_score(start_value)
        peak_category = cls._risk_category_from_score(peak_value)

        if peak_value <= start_value + 5:  # Minimal increase
            status = EscalationStatus.NO_ESCALATION
            summary = f"Risk remains stable ({start_category} → {peak_category})"
        elif (
            time_to_peak <= cls.SEVERE_ESCALATION_HOURS
            and peak_category == "EXTREME"
        ):
            # SEVERE requires reaching EXTREME quickly (not just VERY_HIGH)
            status = EscalationStatus.SEVERE_ESCALATION
            summary = f"Severe escalation to {peak_category} within {time_to_peak:.1f} hours"
        elif (
            time_to_peak <= cls.RAPID_ESCALATION_HOURS
            and peak_category in ["VERY_HIGH", "EXTREME"]
        ):
            status = EscalationStatus.RAPID_ESCALATION
            summary = f"Rapid escalation from {start_category} to {peak_category} in {time_to_peak:.1f} hours"
        elif peak_category in ["HIGH", "VERY_HIGH", "EXTREME"]:
            status = EscalationStatus.GRADUAL_ESCALATION
            summary = f"Gradual escalation from {start_category} to {peak_category} over {time_to_peak:.1f} hours"
        else:
            status = EscalationStatus.NO_ESCALATION
            summary = f"Minor fluctuation within {start_category} range"

        return {
            "status": status,
            "time_to_peak": time_to_peak,
            "summary": summary,
        }

    @classmethod
    def _analyze_nighttime_recovery(
        cls,
        points: List[ForecastPointRecord],
        temp_values: List[Tuple[datetime, Optional[float]]],
    ) -> NighttimeAnalysis:
        """
        Analyze nighttime environmental cooling capacity.

        Converts UTC timestamps to IST (UTC+5:30) for local nighttime
        classification (22:00–06:00 IST).  The underlying timestamps remain
        UTC.  This is purely an environmental analysis — NOT physiological
        sleep analysis.
        """
        night_temps = []
        for t, temp in temp_values:
            if temp is None:
                continue
            ist_hour = _to_ist_hour(t)
            if ist_hour in _NIGHTTIME_IST_HOURS:
                night_temps.append((t, temp))

        if not night_temps:
            return NighttimeAnalysis(
                assessment=NighttimeRecovery.INSUFFICIENT_DATA,
                hottest_night_minimum=None,
                hottest_night_time=None,
                repeated_hot_nights=0,
                nights_above_threshold=[],
                explanation=(
                    "No IST nighttime temperature data available "
                    "(22:00–06:00 IST = 16:30–00:30 UTC)"
                ),
            )

        # Find hottest nighttime reading (worst-case scenario for cooling)
        hottest_night_time, hottest_night_minimum = max(night_temps, key=lambda x: x[1])

        # Count nights above thresholds
        nights_above_limited = [
            (t, temp) for t, temp in night_temps
            if temp >= cls.NIGHTTIME_RECOVERY_LIMITED
        ]

        # Group by IST calendar date to count repeated hot nights
        hot_nights_by_day: Dict[Any, list] = {}
        for t, temp in nights_above_limited:
            ist_date = (t + _IST_OFFSET).date()
            hot_nights_by_day.setdefault(ist_date, []).append(temp)

        repeated_hot_nights = len(hot_nights_by_day)

        # Determine assessment
        if hottest_night_minimum < cls.NIGHTTIME_RECOVERY_ADEQUATE:
            assessment = NighttimeRecovery.ADEQUATE_RECOVERY
            explanation = (
                f"IST nighttime minimum {hottest_night_minimum:.1f}°C allows adequate cooling"
            )
        elif hottest_night_minimum < cls.NIGHTTIME_RECOVERY_LIMITED:
            assessment = NighttimeRecovery.LIMITED_RECOVERY
            explanation = (
                f"IST nighttime minimum {hottest_night_minimum:.1f}°C provides limited cooling"
            )
        elif hottest_night_minimum < cls.NIGHTTIME_RECOVERY_POOR:
            assessment = NighttimeRecovery.POOR_RECOVERY
            explanation = (
                f"IST nighttime minimum {hottest_night_minimum:.1f}°C provides poor cooling"
            )
        else:
            assessment = NighttimeRecovery.SEVERE_RECOVERY_FAILURE
            explanation = (
                f"IST nighttime minimum {hottest_night_minimum:.1f}°C severely limits cooling"
            )

        return NighttimeAnalysis(
            assessment=assessment,
            hottest_night_minimum=hottest_night_minimum,
            hottest_night_time=hottest_night_time,
            repeated_hot_nights=repeated_hot_nights,
            nights_above_threshold=nights_above_limited,
            explanation=explanation,
        )

    @classmethod
    def _detect_heat_events(
        cls,
        points: List[ForecastPointRecord],
        assessment: ForecastTemporalAssessment,
        escalation_info: Dict[str, Any],
    ) -> List[HeatEvent]:
        """Detect structured heat events from the analysis."""
        events = []

        if assessment.dangerous_hours == 0:
            return events

        if assessment.dangerous_windows:
            main_window = max(
                assessment.dangerous_windows,
                key=lambda w: w.duration_hours or 0,
            )

            event_id = f"heat_event_{assessment.forecast_snapshot_id or 'unknown'}"

            event = HeatEvent(
                event_id=event_id,
                start_time=main_window.start_time,
                peak_time=(
                    assessment.peak_risk.peak_time
                    if assessment.peak_risk
                    else main_window.start_time
                ),
                end_time=main_window.end_time,
                duration_hours=main_window.duration_hours,
                peak_risk_score=(
                    assessment.peak_risk.peak_value if assessment.peak_risk else None
                ),
                peak_risk_category=(
                    assessment.peak_risk.category if assessment.peak_risk else None
                ),
                peak_utci=(
                    assessment.peak_utci.peak_value if assessment.peak_utci else None
                ),
                peak_wbgt=(
                    assessment.peak_wbgt.peak_value if assessment.peak_wbgt else None
                ),
                peak_temperature=(
                    assessment.peak_temperature.peak_value
                    if assessment.peak_temperature
                    else None
                ),
                escalation_status=assessment.escalation_status,
                nighttime_recovery=assessment.nighttime_analysis.assessment,
                persistence_category=assessment.persistence_category,
                summary=cls._generate_event_summary(assessment, main_window),
            )
            events.append(event)

        return events

    @classmethod
    def _generate_event_summary(
        cls,
        assessment: ForecastTemporalAssessment,
        window: DangerousWindow,
    ) -> str:
        """Generate a human-readable event summary."""
        parts = []

        if assessment.peak_risk and assessment.peak_risk.category:
            parts.append(f"Peak risk: {assessment.peak_risk.category}")

        if window.duration_hours:
            parts.append(f"Duration: {window.duration_hours:.1f} hours")

        if assessment.escalation_status != EscalationStatus.NO_ESCALATION:
            parts.append(f"Escalation: {assessment.escalation_status.value}")

        if assessment.nighttime_analysis.assessment != NighttimeRecovery.ADEQUATE_RECOVERY:
            parts.append(
                f"Night recovery (IST): {assessment.nighttime_analysis.assessment.value}"
            )

        return "; ".join(parts) if parts else "Dangerous heat conditions detected"

    @classmethod
    def _generate_forecast_drivers(
        cls, assessment: ForecastTemporalAssessment
    ) -> List[str]:
        """Generate primary forecast drivers for explainability."""
        drivers = []

        if assessment.risk_trend and assessment.risk_trend.direction in [
            TrendDirection.RISING, TrendDirection.RAPIDLY_RISING
        ]:
            drivers.append(
                f"Rising heat risk trend ({assessment.risk_trend.direction.value})"
            )

        if assessment.peak_risk and assessment.peak_risk.category in [
            "VERY_HIGH", "EXTREME"
        ]:
            drivers.append(f"Peak risk reaches {assessment.peak_risk.category}")

        if assessment.persistence_category in [
            PersistenceCategory.EXTENDED,
            PersistenceCategory.MULTI_DAY,
            PersistenceCategory.PROLONGED,
        ]:
            drivers.append(
                f"Extended dangerous heat duration ({assessment.persistence_category.value})"
            )

        if assessment.nighttime_analysis.assessment in [
            NighttimeRecovery.POOR_RECOVERY,
            NighttimeRecovery.SEVERE_RECOVERY_FAILURE,
        ]:
            drivers.append("Poor nighttime recovery (IST) limiting cooling")

        if assessment.escalation_status in [
            EscalationStatus.RAPID_ESCALATION,
            EscalationStatus.SEVERE_ESCALATION,
        ]:
            drivers.append(
                f"Rapid risk escalation ({assessment.escalation_status.value})"
            )

        if not drivers:
            drivers.append("No significant temporal risk drivers detected")

        return drivers[:4]  # Top 4 drivers

    @classmethod
    def _generate_temporal_summary(
        cls, assessment: ForecastTemporalAssessment
    ) -> str:
        """Generate a comprehensive temporal summary."""
        parts = []

        if assessment.risk_trend:
            parts.append(f"Risk trend: {assessment.risk_trend.direction.value}")

        if assessment.peak_risk and assessment.peak_risk.peak_time:
            parts.append(
                f"Peak risk: {assessment.peak_risk.category} at "
                f"{assessment.peak_risk.peak_time.strftime('%Y-%m-%d %H:%M UTC')}"
            )

        if assessment.dangerous_hours > 0:
            parts.append(
                f"Dangerous conditions: {assessment.dangerous_hours:.1f} total hours"
            )

        if assessment.nighttime_analysis.hottest_night_minimum is not None:
            parts.append(
                f"IST nighttime minimum: {assessment.nighttime_analysis.hottest_night_minimum:.1f}°C "
                f"({assessment.nighttime_analysis.assessment.value})"
            )

        if assessment.escalation_status != EscalationStatus.NO_ESCALATION:
            parts.append(f"Escalation: {assessment.escalation_status.value}")

        return ". ".join(parts) + "." if parts else "Forecast temporal analysis complete"
