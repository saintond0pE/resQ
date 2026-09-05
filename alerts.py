"""
Operational Alerts & Intervention Intelligence (Chapter 3, Unit 1).

Consumes ALL prior pipeline stages and produces lifecycle-aware OperationalAlert
records for districts and states with structured trigger explanations and
prioritised intervention recommendations.

IMPORTANT ARCHITECTURAL PRINCIPLES:
- RESQ_SCORE (0-100) is immutable. This module is a CONSUMER of scores, not a
  re-scorer.  Alert level != risk band: contextual amplifiers can raise the alert
  level above what the raw score alone would produce.
- Uncertainty is preserved, never suppressed.  A low-confidence SEVERE_WARNING is
  still issued; the confidence_flag field carries the quality signal to the caller.
- This module does NOT import from decision.py.  AlertReadiness in decision.py is
  a point-level readiness label; OperationalAlert here is district/state-level,
  lifecycle-aware, and trigger-explicit.
- No external services (Redis, Celery, Kafka, SMS, email, push) are introduced.
  The AlertEngine is a pure in-memory evaluator; persistence is the caller's
  responsibility.

ALERT LEVEL ASSIGNMENT (7 steps):
  Step 1 — Base level from representative RESQ score.
  Step 2 — Collect all independent trigger types with evidence.
  Step 3 — Apply contextual amplifiers (each independently qualifies; max +1 step).
  Step 4 — Map level → priority.
  Step 5 — Select target audiences (additive based on profile + level).
  Step 6 — Build interventions (max 6, ordered URGENT > HIGH_PRIORITY > RECOMMENDED >
            INFORMATIONAL).
  Step 7 — Assign lifecycle status (GENERATED / UPDATED / ESCALATED / DE_ESCALATED /
            RESOLVED).

ALERT ID GENERATION:
  alert_id = "ALT-" + sha256(district_id + ":" + level + ":" + YYYY-MM-DD)[:12].upper()
  Stable within the same district + level + calendar day.
  Changes when level changes (level is part of the hash input).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence, Tuple

from district_aggregation import DistrictForecastAssessment
from climatology import DistrictHistoricalContext, AnomalyClassification
from verification import DistrictVerificationContext
from state_aggregation import StateAggregationResult
from district_profiles import DistrictProfile
from temporal import AnalysisConfidence


ALERTS_VERSION = "3.1.0"

# ---------------------------------------------------------------------------
# MODULE-LEVEL THRESHOLD CONSTANTS — single source of truth
# ---------------------------------------------------------------------------

# Base alert level assignment from representative RESQ score (0–100)
ADVISORY_SCORE_MIN: float = 40.0       # score ≥ 40 → at least ADVISORY
WATCH_SCORE_MIN: float = 55.0          # score ≥ 55 → at least WATCH
WARNING_SCORE_MIN: float = 70.0        # score ≥ 70 → at least WARNING
SEVERE_WARNING_MIN: float = 85.0       # score ≥ 85 → SEVERE_WARNING

# Contextual amplifiers (each independently qualifies to raise level by +1 step)
RAPID_ESCALATION_AMPLIFIER_SCORE: float = 50.0  # rapid escalation AND score ≥ this → +1 level
HISTORICAL_AMPLIFIER_SIGMA: float = 2.0         # anomaly_sigma ≥ this → +1 level
MULTI_TRIGGER_AMPLIFIER_COUNT: int = 3          # ≥3 independent trigger types → +1 level

# Persistence categories that trigger amplification (tuple for O(1) membership)
PERSISTENCE_AMPLIFIER_CATEGORIES: Tuple[str, ...] = ("MULTI_DAY", "PROLONGED")

# Nighttime recovery categories that trigger amplification
NIGHTTIME_AMPLIFIER_CATEGORIES: Tuple[str, ...] = (
    "POOR_RECOVERY",
    "SEVERE_RECOVERY_FAILURE",
)

# Outdoor worker fraction above which the OUTDOOR_WORKER audience is always included
OUTDOOR_WORKER_AUDIENCE_THRESHOLD: float = 0.25

# State-level alert: minimum high-plus fraction to issue a WARNING
STATE_WARNING_HIGH_PLUS_FRACTION: float = 0.50
# State-level alert: minimum score to generate any alert
STATE_ADVISORY_SCORE_MIN: float = 40.0


# ---------------------------------------------------------------------------
# ENUMERATIONS
# ---------------------------------------------------------------------------

class AlertLevel(str, Enum):
    """Operational alert level. Higher ordinal = more severe."""
    NONE = "NONE"
    ADVISORY = "ADVISORY"
    WATCH = "WATCH"
    WARNING = "WARNING"
    SEVERE_WARNING = "SEVERE_WARNING"


# Ordered list used for level comparisons (index = severity rank)
_LEVEL_ORDER: List[AlertLevel] = [
    AlertLevel.NONE,
    AlertLevel.ADVISORY,
    AlertLevel.WATCH,
    AlertLevel.WARNING,
    AlertLevel.SEVERE_WARNING,
]


def _level_index(level: AlertLevel) -> int:
    return _LEVEL_ORDER.index(level)


def _level_up(level: AlertLevel) -> AlertLevel:
    """Raise level by one step, capped at SEVERE_WARNING."""
    idx = _level_index(level)
    if idx < len(_LEVEL_ORDER) - 1:
        return _LEVEL_ORDER[idx + 1]
    return level


class AlertPriority(str, Enum):
    """Operational response priority — derived deterministically from AlertLevel."""
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class AlertStatus(str, Enum):
    """Alert lifecycle status."""
    GENERATED = "GENERATED"        # brand-new alert
    ACTIVE = "ACTIVE"              # acknowledged and in effect
    UPDATED = "UPDATED"            # same level, conditions changed
    ESCALATED = "ESCALATED"        # level raised since last evaluation
    DE_ESCALATED = "DE_ESCALATED"  # level lowered since last evaluation
    RESOLVED = "RESOLVED"          # conditions dropped below alert threshold
    EXPIRED = "EXPIRED"            # valid_until passed without explicit resolution
    CANCELLED = "CANCELLED"        # manually cancelled by operator


class TargetAudience(str, Enum):
    """Stakeholders targeted by this alert."""
    CITIZEN = "CITIZEN"
    OUTDOOR_WORKER = "OUTDOOR_WORKER"
    HEALTH_SERVICE = "HEALTH_SERVICE"
    LOCAL_AUTHORITY = "LOCAL_AUTHORITY"
    EMERGENCY_RESPONSE = "EMERGENCY_RESPONSE"
    STATE_AUTHORITY = "STATE_AUTHORITY"


class InterventionPriority(str, Enum):
    """Urgency of an individual intervention recommendation."""
    INFORMATIONAL = "INFORMATIONAL"
    RECOMMENDED = "RECOMMENDED"
    HIGH_PRIORITY = "HIGH_PRIORITY"
    URGENT = "URGENT"


class TriggerType(str, Enum):
    """Type of trigger that caused or supported alert generation."""
    ABSOLUTE_HEAT_RISK = "ABSOLUTE_HEAT_RISK"
    RAPID_ESCALATION = "RAPID_ESCALATION"
    PERSISTENCE = "PERSISTENCE"
    DANGEROUS_WINDOW = "DANGEROUS_WINDOW"
    POOR_NIGHTTIME_RECOVERY = "POOR_NIGHTTIME_RECOVERY"
    HISTORICAL_ABNORMALITY = "HISTORICAL_ABNORMALITY"
    REINFORCING_SIGNALS = "REINFORCING_SIGNALS"


# ---------------------------------------------------------------------------
# DATA CONTRACTS
# ---------------------------------------------------------------------------

@dataclass
class AlertLocation:
    """Geographic identity of the alerted location."""
    district_id: Optional[str]
    district_name: Optional[str]
    state_id: Optional[str]
    state_name: Optional[str]
    lat_centroid: Optional[float] = None
    lon_centroid: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "district_id": self.district_id,
            "district_name": self.district_name,
            "state_id": self.state_id,
            "state_name": self.state_name,
            "lat_centroid": self.lat_centroid,
            "lon_centroid": self.lon_centroid,
        }


@dataclass
class AlertTrigger:
    """A discrete trigger signal that contributed to alert generation."""
    trigger_type: TriggerType
    description: str              # human-readable explanation of why this fired
    evidence_value: Optional[float]   # quantitative evidence (e.g. score, sigma)
    evidence_label: str           # label for evidence_value (e.g. "representative_resq_score")
    is_primary: bool              # True = caused the alert; False = supporting evidence

    def to_dict(self) -> Dict[str, Any]:
        return {
            "trigger_type": self.trigger_type.value,
            "description": self.description,
            "evidence_value": self.evidence_value,
            "evidence_label": self.evidence_label,
            "is_primary": self.is_primary,
        }


@dataclass
class Intervention:
    """A single, actionable intervention recommendation."""
    action: str                    # short actionable text
    audience: TargetAudience
    priority: InterventionPriority
    rationale: str                 # one-line reason this action was selected

    def to_dict(self) -> Dict[str, Any]:
        return {
            "action": self.action,
            "audience": self.audience.value,
            "priority": self.priority.value,
            "rationale": self.rationale,
        }


@dataclass
class AlertProvenance:
    """Lineage and data-source record for the alert."""
    district_id: Optional[str]
    district_name: Optional[str]
    state_id: Optional[str]
    state_name: Optional[str]
    resq_score: Optional[float]       # representative score used as trigger input
    forecast_confidence: str          # AnalysisConfidence.value from verification
    historical_context: Optional[str] # AnomalyClassification.value from climatology
    generated_at: datetime
    alert_engine_version: str = ALERTS_VERSION
    source_modules: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "district_id": self.district_id,
            "district_name": self.district_name,
            "state_id": self.state_id,
            "state_name": self.state_name,
            "resq_score": self.resq_score,
            "forecast_confidence": self.forecast_confidence,
            "historical_context": self.historical_context,
            "generated_at": self.generated_at.isoformat(),
            "alert_engine_version": self.alert_engine_version,
            "source_modules": self.source_modules,
        }


@dataclass
class OperationalAlert:
    """
    A lifecycle-aware operational alert record for a district or state.

    Designed to be persisted by the caller (no internal state management).
    Serialisable via .to_dict().
    """
    alert_id: str
    location: AlertLocation
    alert_level: AlertLevel
    alert_priority: AlertPriority
    status: AlertStatus
    confidence_flag: str              # "HIGH" / "MODERATE" / "LOW" — never suppresses alert
    primary_triggers: List[AlertTrigger]
    supporting_evidence: List[AlertTrigger]
    interventions: List[Intervention]
    target_audiences: List[TargetAudience]
    explanation_drivers: List[str]
    provenance: AlertProvenance
    valid_from: Optional[datetime] = None
    valid_until: Optional[datetime] = None
    previous_level: Optional[AlertLevel] = None
    update_count: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "alert_id": self.alert_id,
            "location": self.location.to_dict(),
            "alert_level": self.alert_level.value,
            "alert_priority": self.alert_priority.value,
            "status": self.status.value,
            "confidence_flag": self.confidence_flag,
            "primary_triggers": [t.to_dict() for t in self.primary_triggers],
            "supporting_evidence": [e.to_dict() for e in self.supporting_evidence],
            "interventions": [i.to_dict() for i in self.interventions],
            "target_audiences": [a.value for a in self.target_audiences],
            "explanation_drivers": self.explanation_drivers,
            "provenance": self.provenance.to_dict(),
            "valid_from": self.valid_from.isoformat() if self.valid_from else None,
            "valid_until": self.valid_until.isoformat() if self.valid_until else None,
            "previous_level": self.previous_level.value if self.previous_level else None,
            "update_count": self.update_count,
        }


# ---------------------------------------------------------------------------
# UTILITY FUNCTIONS
# ---------------------------------------------------------------------------

def _make_alert_id(location_key: str, level: AlertLevel, cal_date: date) -> str:
    """
    Generate a deterministic, stable alert ID.

    ID = "ALT-" + sha256(location_key + ":" + level.value + ":" + YYYY-MM-DD)[:12].upper()

    Stable for the same location + level + calendar day.
    Changes if the alert level changes (level is part of the hash input).
    """
    raw = f"{location_key}:{level.value}:{cal_date.isoformat()}"
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    return "ALT-" + digest[:12].upper()


def _map_level_to_priority(level: AlertLevel) -> AlertPriority:
    """Deterministic level → priority mapping."""
    return {
        AlertLevel.ADVISORY: AlertPriority.LOW,
        AlertLevel.WATCH: AlertPriority.MEDIUM,
        AlertLevel.WARNING: AlertPriority.HIGH,
        AlertLevel.SEVERE_WARNING: AlertPriority.CRITICAL,
    }[level]


def _confidence_from_analysis_confidence(
    verification_context: Optional[DistrictVerificationContext],
) -> str:
    """Extract confidence string from verification context, defaulting to MODERATE."""
    if verification_context is None:
        return AnalysisConfidence.MODERATE.value
    conf = verification_context.district_verification_confidence
    if isinstance(conf, AnalysisConfidence):
        return conf.value
    return str(conf)


def _historical_classification(
    historical_context: Optional[DistrictHistoricalContext],
) -> Optional[str]:
    """Extract dominant anomaly classification string from historical context."""
    if historical_context is None:
        return None
    cls = historical_context.dominant_classification
    if isinstance(cls, AnomalyClassification):
        return cls.value
    return str(cls)


# ---------------------------------------------------------------------------
# INTERVENTION LOOKUP TABLE
# ---------------------------------------------------------------------------

# Maps (TargetAudience, AlertLevel) → List[(action, priority, rationale)]
# Used by _build_interventions() to construct the intervention list.
_INTERVENTION_LOOKUP: Dict[Tuple[TargetAudience, AlertLevel], List[Tuple[str, InterventionPriority, str]]] = {
    (TargetAudience.CITIZEN, AlertLevel.ADVISORY): [
        (
            "Stay hydrated and monitor local heat advisories.",
            InterventionPriority.RECOMMENDED,
            "Elevated heat conditions; preventive hydration reduces heat illness risk.",
        ),
    ],
    (TargetAudience.CITIZEN, AlertLevel.WATCH): [
        (
            "Avoid strenuous outdoor activity during peak heat hours (11:00–17:00 IST).",
            InterventionPriority.HIGH_PRIORITY,
            "Heat watch conditions are dangerous for prolonged exertion.",
        ),
        (
            "Check on elderly, infants, and medically vulnerable neighbours.",
            InterventionPriority.RECOMMENDED,
            "Vulnerable groups face disproportionate risk during watch-level heat.",
        ),
    ],
    (TargetAudience.CITIZEN, AlertLevel.WARNING): [
        (
            "Limit outdoor exposure entirely during peak heat hours. Seek cooling centres.",
            InterventionPriority.URGENT,
            "WARNING-level heat presents a direct health risk to the general public.",
        ),
        (
            "Keep all windows and doors covered during daylight to retain cool air.",
            InterventionPriority.HIGH_PRIORITY,
            "Passive cooling is critical when mechanical cooling is unavailable.",
        ),
    ],
    (TargetAudience.CITIZEN, AlertLevel.SEVERE_WARNING): [
        (
            "Stay indoors in the coolest available environment. Do not exert outdoors.",
            InterventionPriority.URGENT,
            "SEVERE WARNING: outdoor exposure risks heat stroke and cardiovascular emergency.",
        ),
        (
            "Follow all emergency authority directives immediately.",
            InterventionPriority.URGENT,
            "Compliance with emergency directives reduces mass-casualty risk.",
        ),
    ],
    (TargetAudience.OUTDOOR_WORKER, AlertLevel.ADVISORY): [
        (
            "Ensure water access every 15–20 minutes during shifts.",
            InterventionPriority.RECOMMENDED,
            "Occupational heat guidelines recommend frequent hydration during moderate heat.",
        ),
    ],
    (TargetAudience.OUTDOOR_WORKER, AlertLevel.WATCH): [
        (
            "Enforce mandatory rest cycles: 45 minutes work, 15 minutes shaded rest.",
            InterventionPriority.HIGH_PRIORITY,
            "Work-rest schedules are the most effective occupational heat control measure.",
        ),
        (
            "Reschedule high-intensity tasks to early morning or evening hours.",
            InterventionPriority.RECOMMENDED,
            "Shifting strenuous work outside peak heat hours significantly reduces heat strain.",
        ),
    ],
    (TargetAudience.OUTDOOR_WORKER, AlertLevel.WARNING): [
        (
            "Halt all non-essential outdoor labour during peak heat hours (11:00–17:00 IST).",
            InterventionPriority.URGENT,
            "WARNING conditions exceed occupational safe-exposure limits for most workers.",
        ),
        (
            "Deploy cooling stations at every worksite; assign heat safety officers.",
            InterventionPriority.HIGH_PRIORITY,
            "Worksite cooling infrastructure is an evidence-based intervention for heat mortality.",
        ),
    ],
    (TargetAudience.OUTDOOR_WORKER, AlertLevel.SEVERE_WARNING): [
        (
            "Suspend all outdoor labour. No exceptions without emergency authorisation.",
            InterventionPriority.URGENT,
            "SEVERE WARNING exceeds all occupational safe heat-exposure thresholds.",
        ),
    ],
    (TargetAudience.LOCAL_AUTHORITY, AlertLevel.ADVISORY): [
        (
            "Issue public heat advisory via local broadcast and social media.",
            InterventionPriority.RECOMMENDED,
            "Early public communication reduces heat-illness incidence.",
        ),
    ],
    (TargetAudience.LOCAL_AUTHORITY, AlertLevel.WATCH): [
        (
            "Activate heat action plan — open designated cooling centres.",
            InterventionPriority.HIGH_PRIORITY,
            "Cooling centre access is a life-safety intervention for watch conditions.",
        ),
        (
            "Coordinate with ASHA/ASHA workers for vulnerable household visits.",
            InterventionPriority.RECOMMENDED,
            "Targeted outreach reduces mortality in high-risk households.",
        ),
    ],
    (TargetAudience.LOCAL_AUTHORITY, AlertLevel.WARNING): [
        (
            "Initiate warning-level heat response protocols. Activate all cooling shelters.",
            InterventionPriority.URGENT,
            "Warning-level heat demands full activation of pre-planned response capacity.",
        ),
        (
            "Enforce work-from-home or remote-work orders for government employees.",
            InterventionPriority.HIGH_PRIORITY,
            "Reducing non-essential commute exposure lowers aggregate public-health risk.",
        ),
    ],
    (TargetAudience.LOCAL_AUTHORITY, AlertLevel.SEVERE_WARNING): [
        (
            "Declare heat emergency. Activate maximum response capacity across all departments.",
            InterventionPriority.URGENT,
            "SEVERE WARNING requires full-scale emergency management activation.",
        ),
    ],
    (TargetAudience.HEALTH_SERVICE, AlertLevel.WARNING): [
        (
            "Increase emergency department triage capacity for heat-related presentations.",
            InterventionPriority.HIGH_PRIORITY,
            "WARNING conditions are associated with elevated heat illness and stroke admissions.",
        ),
        (
            "Brief clinical staff on heat stroke recognition and rapid cooling protocols.",
            InterventionPriority.RECOMMENDED,
            "Clinical preparedness directly reduces heat-stroke fatality rates.",
        ),
    ],
    (TargetAudience.HEALTH_SERVICE, AlertLevel.SEVERE_WARNING): [
        (
            "Activate mass-casualty heat-emergency protocols across all health facilities.",
            InterventionPriority.URGENT,
            "SEVERE WARNING conditions are associated with excess all-cause mortality.",
        ),
        (
            "Pre-position intravenous fluid stocks and cooling equipment at district hospitals.",
            InterventionPriority.URGENT,
            "Equipment pre-positioning reduces response latency during peak surge.",
        ),
    ],
    (TargetAudience.EMERGENCY_RESPONSE, AlertLevel.SEVERE_WARNING): [
        (
            "Deploy welfare check teams to high-vulnerability zones immediately.",
            InterventionPriority.URGENT,
            "Proactive welfare checks prevent preventable heat fatalities.",
        ),
        (
            "Coordinate with hospitals on heat-casualty transport and bed allocation.",
            InterventionPriority.URGENT,
            "Pre-coordinated logistics reduce mortality during mass heat events.",
        ),
    ],
    (TargetAudience.STATE_AUTHORITY, AlertLevel.WARNING): [
        (
            "Issue state-level heat alert. Direct all district collectors to activate response plans.",
            InterventionPriority.HIGH_PRIORITY,
            "State coordination ensures district-level response is consistent and well-resourced.",
        ),
    ],
    (TargetAudience.STATE_AUTHORITY, AlertLevel.SEVERE_WARNING): [
        (
            "Declare state-level heat emergency. Mobilise NDRF/SDRF if required.",
            InterventionPriority.URGENT,
            "SEVERE WARNING across multiple districts requires state-level emergency authority.",
        ),
    ],
}

# Priority sort order for interventions (higher index = more urgent, sort descending)
_PRIORITY_ORDER = {
    InterventionPriority.INFORMATIONAL: 0,
    InterventionPriority.RECOMMENDED: 1,
    InterventionPriority.HIGH_PRIORITY: 2,
    InterventionPriority.URGENT: 3,
}


# ---------------------------------------------------------------------------
# ALERT ENGINE
# ---------------------------------------------------------------------------

class AlertEngine:
    """
    Operational alert generation and lifecycle management engine.

    Pure in-memory evaluator — no external state, no DB calls.
    The caller is responsible for persisting OperationalAlert records.

    Primary entry points:
        evaluate_district() — evaluate a district and produce/update an alert.
        evaluate_state()    — produce a state-level sweep alert.
        update_alert()      — apply lifecycle transitions to an existing alert.
    """

    # ------------------------------------------------------------------
    # TRIGGER COLLECTION
    # ------------------------------------------------------------------

    def _collect_triggers(
        self,
        assessment: DistrictForecastAssessment,
        historical_context: Optional[DistrictHistoricalContext],
        verification_context: Optional[DistrictVerificationContext],
    ) -> List[AlertTrigger]:
        """
        Collect all applicable trigger signals from the assessment and context.
        Returns a flat list; caller separates primary vs supporting.
        """
        triggers: List[AlertTrigger] = []
        score = assessment.representative_sampled_risk

        # --- ABSOLUTE_HEAT_RISK ---
        if score is not None and score >= ADVISORY_SCORE_MIN:
            triggers.append(AlertTrigger(
                trigger_type=TriggerType.ABSOLUTE_HEAT_RISK,
                description=(
                    f"Representative district RESQ score {score:.1f} meets or exceeds "
                    f"the advisory threshold ({ADVISORY_SCORE_MIN})."
                ),
                evidence_value=score,
                evidence_label="representative_resq_score",
                is_primary=True,
            ))

        # --- RAPID_ESCALATION ---
        # Check for rapidly rising risk trend using the district's aggregated findings
        # We check for presence of "rapidly" in primary_findings or the heat_event fields
        rapid_flag = self._check_rapid_escalation(assessment)
        if rapid_flag:
            triggers.append(AlertTrigger(
                trigger_type=TriggerType.RAPID_ESCALATION,
                description=(
                    "Rapidly escalating heat risk detected across district sample points."
                ),
                evidence_value=score,
                evidence_label="representative_resq_score_at_rapid_escalation",
                is_primary=(score is not None and score >= RAPID_ESCALATION_AMPLIFIER_SCORE),
            ))

        # --- PERSISTENCE ---
        worst_persist = assessment.worst_persistence_category
        if worst_persist and worst_persist in PERSISTENCE_AMPLIFIER_CATEGORIES:
            hours = assessment.worst_persistence_hours
            triggers.append(AlertTrigger(
                trigger_type=TriggerType.PERSISTENCE,
                description=(
                    f"Worst district persistence category is {worst_persist} "
                    + (f"({hours:.1f} hours)." if hours is not None else ".")
                ),
                evidence_value=hours,
                evidence_label="worst_persistence_hours",
                is_primary=True,
            ))
        elif worst_persist and worst_persist not in ("ISOLATED", "INSUFFICIENT_DATA"):
            # SHORT_DURATION or EXTENDED — supporting evidence only
            triggers.append(AlertTrigger(
                trigger_type=TriggerType.PERSISTENCE,
                description=f"Persistent heat conditions detected (category: {worst_persist}).",
                evidence_value=assessment.worst_persistence_hours,
                evidence_label="worst_persistence_hours",
                is_primary=False,
            ))

        # --- DANGEROUS_WINDOW ---
        if assessment.widespread_dangerous:
            triggers.append(AlertTrigger(
                trigger_type=TriggerType.DANGEROUS_WINDOW,
                description=(
                    "Widespread dangerous heat conditions confirmed across the district "
                    "(majority of sampled points breaching dangerous threshold simultaneously)."
                ),
                evidence_value=assessment.simultaneous_dangerous_hours,
                evidence_label="simultaneous_dangerous_hours",
                is_primary=True,
            ))
        elif assessment.any_point_dangerous:
            triggers.append(AlertTrigger(
                trigger_type=TriggerType.DANGEROUS_WINDOW,
                description="At least one sampled point has breached dangerous heat threshold.",
                evidence_value=assessment.simultaneous_dangerous_hours,
                evidence_label="simultaneous_dangerous_hours",
                is_primary=False,
            ))

        # --- POOR_NIGHTTIME_RECOVERY ---
        worst_night = assessment.worst_nighttime_recovery
        if worst_night and worst_night in NIGHTTIME_AMPLIFIER_CATEGORIES:
            triggers.append(AlertTrigger(
                trigger_type=TriggerType.POOR_NIGHTTIME_RECOVERY,
                description=(
                    f"Nighttime recovery failure detected (worst category: {worst_night}). "
                    "Heat accumulation risk is elevated over multi-day period."
                ),
                evidence_value=assessment.representative_hottest_night_minimum,
                evidence_label="representative_hottest_night_minimum_degC",
                is_primary=True,
            ))
        elif worst_night and worst_night not in ("ADEQUATE_RECOVERY", "INSUFFICIENT_DATA"):
            triggers.append(AlertTrigger(
                trigger_type=TriggerType.POOR_NIGHTTIME_RECOVERY,
                description=f"Limited nighttime recovery observed (category: {worst_night}).",
                evidence_value=assessment.representative_hottest_night_minimum,
                evidence_label="representative_hottest_night_minimum_degC",
                is_primary=False,
            ))

        # --- HISTORICAL_ABNORMALITY ---
        if historical_context is not None:
            cls_val = historical_context.dominant_classification
            cls_str = cls_val.value if isinstance(cls_val, AnomalyClassification) else str(cls_val)
            anomaly = historical_context.representative_anomaly

            if cls_str == AnomalyClassification.STRONGLY_ABOVE_NORMAL.value:
                triggers.append(AlertTrigger(
                    trigger_type=TriggerType.HISTORICAL_ABNORMALITY,
                    description=(
                        f"Conditions are strongly above historical normal "
                        f"(representative anomaly: {anomaly:+.1f}°C)" if anomaly is not None
                        else "Conditions are strongly above historical normal."
                    ),
                    evidence_value=anomaly,
                    evidence_label="representative_anomaly_degC",
                    is_primary=True,
                ))
            elif cls_str == AnomalyClassification.ABOVE_NORMAL.value:
                triggers.append(AlertTrigger(
                    trigger_type=TriggerType.HISTORICAL_ABNORMALITY,
                    description=(
                        f"Conditions are above historical normal "
                        f"(representative anomaly: {anomaly:+.1f}°C)" if anomaly is not None
                        else "Conditions are above historical normal."
                    ),
                    evidence_value=anomaly,
                    evidence_label="representative_anomaly_degC",
                    is_primary=False,
                ))

        # --- REINFORCING_SIGNALS ---
        primary_trigger_types = {
            t.trigger_type for t in triggers if t.is_primary
        }
        if len(primary_trigger_types) >= MULTI_TRIGGER_AMPLIFIER_COUNT:
            triggers.append(AlertTrigger(
                trigger_type=TriggerType.REINFORCING_SIGNALS,
                description=(
                    f"{len(primary_trigger_types)} independent primary trigger types are "
                    "active simultaneously, reinforcing the overall heat risk assessment."
                ),
                evidence_value=float(len(primary_trigger_types)),
                evidence_label="active_primary_trigger_count",
                is_primary=False,  # meta-trigger, supporting
            ))

        return triggers

    @staticmethod
    def _check_rapid_escalation(assessment: DistrictForecastAssessment) -> bool:
        """
        Heuristic: check for rapidly rising conditions in primary_findings or heat_event.
        Returns True if any primary finding mentions rapid escalation.
        """
        keywords = {"rapid", "rapidly", "escalat", "sharp rise"}
        for finding in assessment.primary_findings:
            lower = finding.lower()
            if any(kw in lower for kw in keywords):
                return True
        # Also check heat_event if present
        if assessment.heat_event is not None:
            ev_str = str(assessment.heat_event).lower()
            if any(kw in ev_str for kw in keywords):
                return True
        return False

    # ------------------------------------------------------------------
    # BASE LEVEL ASSIGNMENT
    # ------------------------------------------------------------------

    @staticmethod
    def _base_level_from_score(score: Optional[float]) -> AlertLevel:
        """Assign base alert level from representative RESQ score."""
        if score is None or score < ADVISORY_SCORE_MIN:
            return AlertLevel.NONE
        if score < WATCH_SCORE_MIN:
            return AlertLevel.ADVISORY
        if score < WARNING_SCORE_MIN:
            return AlertLevel.WATCH
        if score < SEVERE_WARNING_MIN:
            return AlertLevel.WARNING
        return AlertLevel.SEVERE_WARNING

    # ------------------------------------------------------------------
    # CONTEXTUAL AMPLIFIERS
    # ------------------------------------------------------------------

    def _apply_amplifiers(
        self,
        base_level: AlertLevel,
        assessment: DistrictForecastAssessment,
        historical_context: Optional[DistrictHistoricalContext],
        triggers: List[AlertTrigger],
    ) -> AlertLevel:
        """
        Apply contextual amplifiers.  Each independently qualifies for +1 level step.
        Maximum amplification: one step.  Ceiling: SEVERE_WARNING.
        """
        if base_level == AlertLevel.NONE:
            # Amplifiers only apply to already-alerting conditions.
            return AlertLevel.NONE

        amplified = False

        # a. Rapid escalation AND score ≥ amplifier threshold
        score = assessment.representative_sampled_risk
        rapid_flag = self._check_rapid_escalation(assessment)
        if rapid_flag and score is not None and score >= RAPID_ESCALATION_AMPLIFIER_SCORE:
            amplified = True

        # b. worst_persistence_category in amplifier set
        if not amplified:
            worst_persist = assessment.worst_persistence_category
            if worst_persist and worst_persist in PERSISTENCE_AMPLIFIER_CATEGORIES:
                amplified = True

        # c. worst_nighttime_recovery in amplifier set
        if not amplified:
            worst_night = assessment.worst_nighttime_recovery
            if worst_night and worst_night in NIGHTTIME_AMPLIFIER_CATEGORIES:
                amplified = True

        # d. historical anomaly is STRONGLY_ABOVE_NORMAL
        if not amplified and historical_context is not None:
            cls_val = historical_context.dominant_classification
            cls_str = cls_val.value if isinstance(cls_val, AnomalyClassification) else str(cls_val)
            if cls_str == AnomalyClassification.STRONGLY_ABOVE_NORMAL.value:
                amplified = True

        # e. ≥ MULTI_TRIGGER_AMPLIFIER_COUNT independent primary trigger types active
        if not amplified:
            primary_trigger_types = {t.trigger_type for t in triggers if t.is_primary}
            if len(primary_trigger_types) >= MULTI_TRIGGER_AMPLIFIER_COUNT:
                amplified = True

        if amplified:
            return _level_up(base_level)
        return base_level

    # ------------------------------------------------------------------
    # AUDIENCE SELECTION
    # ------------------------------------------------------------------

    def _select_audiences(
        self,
        level: AlertLevel,
        assessment: DistrictForecastAssessment,
        district_profile: Optional[DistrictProfile],
        is_state_level: bool = False,
    ) -> List[TargetAudience]:
        """Additive audience selection based on level and profile data."""
        audiences: List[TargetAudience] = []

        if level == AlertLevel.NONE:
            return []

        # CITIZEN — always for any alert
        audiences.append(TargetAudience.CITIZEN)

        # OUTDOOR_WORKER — when outdoor_worker_fraction ≥ threshold OR level ≥ WARNING
        if district_profile is not None:
            if (
                district_profile.outdoor_worker_fraction >= OUTDOOR_WORKER_AUDIENCE_THRESHOLD
                or _level_index(level) >= _level_index(AlertLevel.WARNING)
            ):
                audiences.append(TargetAudience.OUTDOOR_WORKER)
        elif _level_index(level) >= _level_index(AlertLevel.WARNING):
            # No profile available: default-include at WARNING+
            audiences.append(TargetAudience.OUTDOOR_WORKER)

        # LOCAL_AUTHORITY — level ≥ WATCH
        if _level_index(level) >= _level_index(AlertLevel.WATCH):
            audiences.append(TargetAudience.LOCAL_AUTHORITY)

        # HEALTH_SERVICE — level ≥ WARNING
        if _level_index(level) >= _level_index(AlertLevel.WARNING):
            audiences.append(TargetAudience.HEALTH_SERVICE)

        # EMERGENCY_RESPONSE — level = SEVERE_WARNING or widespread_dangerous
        if (
            level == AlertLevel.SEVERE_WARNING
            or assessment.widespread_dangerous
        ):
            audiences.append(TargetAudience.EMERGENCY_RESPONSE)

        # STATE_AUTHORITY — state-level alerts always
        if is_state_level:
            audiences.append(TargetAudience.STATE_AUTHORITY)

        # Deduplicate preserving order
        seen = set()
        deduped = []
        for a in audiences:
            if a not in seen:
                seen.add(a)
                deduped.append(a)
        return deduped

    # ------------------------------------------------------------------
    # INTERVENTION BUILDER
    # ------------------------------------------------------------------

    def _build_interventions(
        self,
        level: AlertLevel,
        audiences: List[TargetAudience],
    ) -> List[Intervention]:
        """
        Build ≤6 interventions from the lookup table.
        Ordered URGENT → HIGH_PRIORITY → RECOMMENDED → INFORMATIONAL.
        Max 2 interventions per audience.
        """
        if level == AlertLevel.NONE:
            return []

        raw: List[Intervention] = []
        for audience in audiences:
            audience_count = 0
            # Try exact level first, then fall back to lower levels in sequence
            levels_to_check = [level] + [
                lv for lv in reversed(_LEVEL_ORDER)
                if _level_index(lv) < _level_index(level) and lv != AlertLevel.NONE
            ]
            for check_level in levels_to_check:
                entries = _INTERVENTION_LOOKUP.get((audience, check_level), [])
                for action, priority, rationale in entries:
                    if audience_count >= 2:
                        break
                    raw.append(Intervention(
                        action=action,
                        audience=audience,
                        priority=priority,
                        rationale=rationale,
                    ))
                    audience_count += 1
                if audience_count >= 2:
                    break

        # Sort descending by priority, then by audience order for determinism
        audience_order = {a: i for i, a in enumerate(audiences)}
        raw.sort(
            key=lambda iv: (
                -_PRIORITY_ORDER[iv.priority],
                audience_order.get(iv.audience, 99),
            )
        )

        return raw[:6]

    # ------------------------------------------------------------------
    # EXPLANATION DRIVERS
    # ------------------------------------------------------------------

    @staticmethod
    def _build_explanation_drivers(
        level: AlertLevel,
        score: Optional[float],
        triggers: List[AlertTrigger],
        assessment: DistrictForecastAssessment,
        historical_context: Optional[DistrictHistoricalContext],
        confidence_flag: str,
    ) -> List[str]:
        """Build human-readable explanation driver bullets."""
        drivers: List[str] = []

        if level == AlertLevel.NONE:
            drivers.append("No alert conditions detected. RESQ score is below advisory threshold.")
            return drivers

        # Score context
        if score is not None:
            risk_class = assessment.dominant_risk_class or "UNKNOWN"
            drivers.append(
                f"Representative district RESQ score: {score:.1f} / 100 "
                f"(risk class: {risk_class})."
            )

        # Primary triggers
        for t in triggers:
            if t.is_primary:
                drivers.append(f"[{t.trigger_type.value}] {t.description}")

        # District-level findings
        for finding in (assessment.primary_findings or [])[:2]:
            if finding and finding not in drivers:
                drivers.append(finding)

        # Historical context
        if historical_context is not None:
            for driver in (historical_context.explanation_drivers or [])[:2]:
                if driver and driver not in drivers:
                    drivers.append(driver)

        # Confidence note
        if confidence_flag in ("LOW", "INSUFFICIENT"):
            drivers.append(
                f"Forecast confidence is {confidence_flag}. Alert is issued with elevated "
                "uncertainty. Do not suppress: conditions still warrant operational attention."
            )

        return drivers

    # ------------------------------------------------------------------
    # LIFECYCLE STATE
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_lifecycle_status(
        new_level: AlertLevel,
        existing: Optional[OperationalAlert],
        cal_date: date,
    ) -> Tuple[AlertStatus, Optional[AlertLevel], int]:
        """
        Determine status, previous_level, and update_count.
        Returns (status, previous_level, update_count).
        """
        if existing is None:
            return AlertStatus.GENERATED, None, 0

        old_level = existing.alert_level

        if new_level == AlertLevel.NONE:
            return AlertStatus.RESOLVED, old_level, existing.update_count

        if _level_index(new_level) > _level_index(old_level):
            return AlertStatus.ESCALATED, old_level, existing.update_count

        if _level_index(new_level) < _level_index(old_level):
            return AlertStatus.DE_ESCALATED, old_level, existing.update_count

        # Same level — UPDATED
        return AlertStatus.UPDATED, None, existing.update_count + 1

    # ------------------------------------------------------------------
    # PUBLIC API: evaluate_district
    # ------------------------------------------------------------------

    def evaluate_district(
        self,
        district_assessment: DistrictForecastAssessment,
        historical_context: Optional[DistrictHistoricalContext] = None,
        verification_context: Optional[DistrictVerificationContext] = None,
        district_profile: Optional[DistrictProfile] = None,
        existing_alert: Optional[OperationalAlert] = None,
    ) -> OperationalAlert:
        """
        Evaluate district-level inputs and produce an OperationalAlert.

        If `existing_alert` is supplied, applies lifecycle transitions.
        Always returns an OperationalAlert (level may be NONE if no alert conditions).
        """
        now = datetime.now(timezone.utc)
        cal_date = now.date()

        score = district_assessment.representative_sampled_risk
        district_id = district_assessment.district_id or "UNKNOWN"
        district_name = district_assessment.district_name
        state_id = district_assessment.state_id
        state_name = district_assessment.state_name

        # Step 1 — Base level from score
        base_level = self._base_level_from_score(score)

        # Step 2 — Collect triggers
        triggers = self._collect_triggers(
            district_assessment, historical_context, verification_context
        )

        # Step 3 — Apply amplifiers
        final_level = self._apply_amplifiers(
            base_level, district_assessment, historical_context, triggers
        )

        # Step 4 — Priority
        if final_level == AlertLevel.NONE:
            priority = AlertPriority.LOW  # placeholder; alert still produced at NONE level
        else:
            priority = _map_level_to_priority(final_level)

        # Step 5 — Audiences
        audiences = self._select_audiences(
            final_level, district_assessment, district_profile
        )

        # Step 6 — Interventions
        interventions = self._build_interventions(final_level, audiences)

        # Confidence flag
        confidence_flag = _confidence_from_analysis_confidence(verification_context)

        # Explanation drivers
        drivers = self._build_explanation_drivers(
            final_level, score, triggers, district_assessment,
            historical_context, confidence_flag
        )

        # Step 7 — Lifecycle
        status, previous_level, update_count = self._compute_lifecycle_status(
            final_level, existing_alert, cal_date
        )

        # Alert ID
        alert_id = _make_alert_id(district_id, final_level, cal_date)

        # Separate primary triggers from supporting evidence
        primary_triggers = [t for t in triggers if t.is_primary]
        supporting_evidence = [t for t in triggers if not t.is_primary]

        # Source modules contributed
        source_modules = ["district_aggregation"]
        if historical_context is not None:
            source_modules.append("climatology")
        if verification_context is not None:
            source_modules.append("verification")
        if district_profile is not None:
            source_modules.append("district_profiles")

        # Build provenance
        historical_cls = _historical_classification(historical_context)
        provenance = AlertProvenance(
            district_id=district_id,
            district_name=district_name,
            state_id=state_id,
            state_name=state_name,
            resq_score=score,
            forecast_confidence=confidence_flag,
            historical_context=historical_cls,
            generated_at=now,
            alert_engine_version=ALERTS_VERSION,
            source_modules=source_modules,
        )

        location = AlertLocation(
            district_id=district_id,
            district_name=district_name,
            state_id=state_id,
            state_name=state_name,
        )

        return OperationalAlert(
            alert_id=alert_id,
            location=location,
            alert_level=final_level,
            alert_priority=priority,
            status=status,
            confidence_flag=confidence_flag,
            primary_triggers=primary_triggers,
            supporting_evidence=supporting_evidence,
            interventions=interventions,
            target_audiences=audiences,
            explanation_drivers=drivers,
            provenance=provenance,
            valid_from=now,
            valid_until=None,
            previous_level=previous_level,
            update_count=update_count,
        )

    # ------------------------------------------------------------------
    # PUBLIC API: evaluate_state
    # ------------------------------------------------------------------

    def evaluate_state(
        self,
        state_result: StateAggregationResult,
        existing_alert: Optional[OperationalAlert] = None,
    ) -> Optional[OperationalAlert]:
        """
        Evaluate state-level aggregation result and optionally produce an alert.

        Returns None when state-level conditions do not meet alert threshold.
        Raises a WARNING or SEVERE_WARNING when high-plus fraction or maximum
        score reaches the threshold.
        """
        now = datetime.now(timezone.utc)
        cal_date = now.date()

        state_id = state_result.state_id
        state_name = state_result.state_name

        # Determine state-level score to drive alert level
        max_score = state_result.risk_summary.maximum_resq_score
        rep_score = state_result.risk_summary.representative_resq_score

        # Use maximum to detect worst case; use representative for grading
        drive_score = rep_score  # grading uses representative

        # Base level from representative score
        base_level = self._base_level_from_score(drive_score)

        # Amplify if high_plus_fraction ≥ threshold → at least WARNING
        high_plus_frac = state_result.severity.high_plus_fraction
        if (
            high_plus_frac is not None
            and high_plus_frac >= STATE_WARNING_HIGH_PLUS_FRACTION
            and _level_index(base_level) < _level_index(AlertLevel.WARNING)
        ):
            base_level = AlertLevel.WARNING

        # If no alert conditions, return None
        if base_level == AlertLevel.NONE:
            return None

        triggers: List[AlertTrigger] = []
        if drive_score is not None and drive_score >= ADVISORY_SCORE_MIN:
            triggers.append(AlertTrigger(
                trigger_type=TriggerType.ABSOLUTE_HEAT_RISK,
                description=(
                    f"State representative RESQ score {drive_score:.1f} meets "
                    f"alert threshold."
                ),
                evidence_value=drive_score,
                evidence_label="state_representative_resq_score",
                is_primary=True,
            ))

        if high_plus_frac is not None and high_plus_frac >= STATE_WARNING_HIGH_PLUS_FRACTION:
            triggers.append(AlertTrigger(
                trigger_type=TriggerType.WIDESPREAD_HIGH_RISK
                if hasattr(TriggerType, "WIDESPREAD_HIGH_RISK")
                else TriggerType.DANGEROUS_WINDOW,
                description=(
                    f"{high_plus_frac:.0%} of analyzed districts are at HIGH risk or above."
                ),
                evidence_value=high_plus_frac,
                evidence_label="high_plus_fraction",
                is_primary=True,
            ))

        final_level = base_level
        priority = _map_level_to_priority(final_level)

        # Dummy assessment-like object for audience selection
        class _DummyAssessment:
            widespread_dangerous = (high_plus_frac or 0.0) >= 0.5
            primary_findings: List[str] = []

        audiences = self._select_audiences(
            final_level,
            _DummyAssessment(),  # type: ignore[arg-type]
            None,
            is_state_level=True,
        )

        interventions = self._build_interventions(final_level, audiences)

        confidence_flag = AnalysisConfidence.MODERATE.value

        drivers: List[str] = []
        if drive_score is not None:
            drivers.append(
                f"State representative RESQ score: {drive_score:.1f} / 100."
            )
        if max_score is not None:
            drivers.append(f"Maximum district RESQ score: {max_score:.1f} / 100.")
        if high_plus_frac is not None:
            drivers.append(
                f"{high_plus_frac:.0%} of analyzed districts are at HIGH risk or above."
            )
        for driver in (state_result.explanation_drivers or [])[:2]:
            if driver and driver not in drivers:
                drivers.append(driver)

        status, previous_level, update_count = self._compute_lifecycle_status(
            final_level, existing_alert, cal_date
        )

        location_key = state_id or "STATE_UNKNOWN"
        alert_id = _make_alert_id(f"STATE:{location_key}", final_level, cal_date)

        primary_triggers = [t for t in triggers if t.is_primary]
        supporting_evidence = [t for t in triggers if not t.is_primary]

        provenance = AlertProvenance(
            district_id=None,
            district_name=None,
            state_id=state_id,
            state_name=state_name,
            resq_score=drive_score,
            forecast_confidence=confidence_flag,
            historical_context=None,
            generated_at=now,
            alert_engine_version=ALERTS_VERSION,
            source_modules=["state_aggregation"],
        )

        location = AlertLocation(
            district_id=None,
            district_name=None,
            state_id=state_id,
            state_name=state_name,
        )

        return OperationalAlert(
            alert_id=alert_id,
            location=location,
            alert_level=final_level,
            alert_priority=priority,
            status=status,
            confidence_flag=confidence_flag,
            primary_triggers=primary_triggers,
            supporting_evidence=supporting_evidence,
            interventions=interventions,
            target_audiences=audiences,
            explanation_drivers=drivers,
            provenance=provenance,
            valid_from=now,
            valid_until=None,
            previous_level=previous_level,
            update_count=update_count,
        )

    # ------------------------------------------------------------------
    # PUBLIC API: update_alert
    # ------------------------------------------------------------------

    def update_alert(
        self,
        existing: OperationalAlert,
        new_assessment: DistrictForecastAssessment,
        historical_context: Optional[DistrictHistoricalContext] = None,
        verification_context: Optional[DistrictVerificationContext] = None,
        district_profile: Optional[DistrictProfile] = None,
    ) -> OperationalAlert:
        """
        Apply lifecycle transitions to an existing alert based on a new assessment.

        Delegates to evaluate_district() with the existing alert supplied.
        """
        return self.evaluate_district(
            district_assessment=new_assessment,
            historical_context=historical_context,
            verification_context=verification_context,
            district_profile=district_profile,
            existing_alert=existing,
        )
