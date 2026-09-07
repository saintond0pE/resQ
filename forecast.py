"""
Forecast Intelligence Data Layer (Chapter 2, Unit 1).

Builds temporal forecast sequences from existing weather / thermal / risk records.

Lineage decision (Open-Meteo Forecast API):
- Official NWP model-run / initialization identity is NOT present in the response.
- `generationtime_ms` is API server processing duration, not forecast generation time.
- This layer uses honest RETRIEVAL lineage:
  source + retrieved_at + location + forecast_valid_at
- Retrieval lineage is NOT model-run identity.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple, Union

from models import CanonicalWeatherRecord


FORECAST_LINEAGE_TYPE_RETRIEVAL = "RETRIEVAL"
EXPECTED_HOURLY_INTERVAL = timedelta(hours=1)
INTERVAL_TOLERANCE = timedelta(seconds=5)
MAX_SUPPORTED_HORIZON_HOURS = 16 * 24
LOCATION_PRECISION = 6


class ForecastIssueCode(str, Enum):
    """Data-quality flags. Issues are reported; values are not auto-corrected."""
    DUPLICATE_VALID_TIMESTAMP = "DUPLICATE_VALID_TIMESTAMP"
    MISSING_VALID_TIMESTAMP = "MISSING_VALID_TIMESTAMP"
    MISSING_RETRIEVAL_TIMESTAMP = "MISSING_RETRIEVAL_TIMESTAMP"
    INVALID_TIMESTAMP = "INVALID_TIMESTAMP"
    NAIVE_TIMESTAMP = "NAIVE_TIMESTAMP"
    NON_CHRONOLOGICAL_INPUT = "NON_CHRONOLOGICAL_INPUT"
    IRREGULAR_INTERVAL = "IRREGULAR_INTERVAL"
    FORECAST_GAP = "FORECAST_GAP"
    INVALID_HORIZON = "INVALID_HORIZON"
    VALID_BEFORE_RETRIEVAL = "VALID_BEFORE_RETRIEVAL"
    MIXED_SOURCE = "MIXED_SOURCE"
    MIXED_LOCATION = "MIXED_LOCATION"


@dataclass
class ForecastIssue:
    code: ForecastIssueCode
    detail: str
    forecast_valid_at: Optional[datetime] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "code": self.code.value,
            "detail": self.detail,
            "forecast_valid_at": self.forecast_valid_at.isoformat() if self.forecast_valid_at else None,
        }


def parse_utc_datetime(value: Any) -> Optional[datetime]:
    """Parse a timestamp to timezone-aware UTC, or None if missing/unparseable."""
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        try:
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def is_naive_datetime(value: Any) -> bool:
    return isinstance(value, datetime) and value.tzinfo is None


def compute_forecast_horizon_hours(
    retrieved_at: Optional[datetime],
    forecast_valid_at: Optional[datetime],
) -> Optional[float]:
    """
    Hours from retrieval to valid time.

    Positive: valid time is after retrieval (future relative to what the system knew).
    Negative: valid time is before retrieval (common for Open-Meteo hours from 00:00 UTC today).
    None: cannot be computed.
    """
    retrieved = parse_utc_datetime(retrieved_at)
    valid = parse_utc_datetime(forecast_valid_at)
    if retrieved is None or valid is None:
        return None
    return (valid - retrieved).total_seconds() / 3600.0


def round_coordinate(value: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    return round(float(value), LOCATION_PRECISION)


def build_retrieval_snapshot_id(
    source: str,
    retrieved_at: datetime,
    returned_latitude: float,
    returned_longitude: float,
) -> str:
    """
    Deterministic retrieval-snapshot identity.

    This is NOT a meteorological model-run ID. It identifies what this system
    retrieved from `source` at `retrieved_at` for a weather point.
    """
    retrieved = parse_utc_datetime(retrieved_at)
    if retrieved is None:
        raise ValueError("retrieved_at is required to build retrieval snapshot identity")
    lat = round_coordinate(returned_latitude)
    lon = round_coordinate(returned_longitude)
    return (
        f"retr:{source}:{retrieved.isoformat()}:"
        f"{lat:.{LOCATION_PRECISION}f}:{lon:.{LOCATION_PRECISION}f}"
    )


def weather_provenance_for_source(source: Optional[str]) -> str:
    """Open-Meteo (and current IMD path) are model-derived, not station observations."""
    if not source:
        return "UNAVAILABLE"
    return "MODEL_DERIVED"


def _nested_get(record: Dict[str, Any], *paths: str, default: Any = None) -> Any:
    current: Any = record
    for path in paths:
        if not isinstance(current, dict) or path not in current:
            return default
        current = current[path]
    return current


def canonical_or_dict_to_mapping(
    record: Union[CanonicalWeatherRecord, Dict[str, Any]],
) -> Dict[str, Any]:
    if isinstance(record, dict):
        return record
    if hasattr(record, "dict"):
        return record.dict()
    if hasattr(record, "model_dump"):
        return record.model_dump()
    return dict(record)


def _get_val(obj: Any, key: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(key, default)
    if hasattr(obj, key):
        return getattr(obj, key, default)
    return default


def extract_point_fields(record: Union[CanonicalWeatherRecord, Dict[str, Any]]) -> Dict[str, Any]:
    data = canonical_or_dict_to_mapping(record)
    metadata = _get_val(data, "metadata") or {}
    requested = _get_val(metadata, "requested_location") or {}
    returned = _get_val(metadata, "returned_location") or {}

    requested_lat = _get_val(requested, "latitude", _get_val(data, "requested_latitude", _get_val(data, "latitude")))
    requested_lon = _get_val(requested, "longitude", _get_val(data, "requested_longitude", _get_val(data, "longitude")))
    returned_lat = _get_val(returned, "latitude", _get_val(data, "returned_latitude", requested_lat))
    returned_lon = _get_val(returned, "longitude", _get_val(data, "returned_longitude", requested_lon))

    source = _get_val(metadata, "source", _get_val(data, "source"))
    if hasattr(source, "value"):
        source = source.value

    return {
        "forecast_valid_at": _get_val(data, "forecast_valid_at"),
        "retrieved_at": _get_val(data, "retrieved_at"),
        "source": source,
        "requested_latitude": requested_lat,
        "requested_longitude": requested_lon,
        "returned_latitude": returned_lat,
        "returned_longitude": returned_lon,
        "weather": _get_val(data, "weather"),
        "thermal_result": _get_val(data, "thermal_result"),
        "risk_result": _get_val(data, "risk_result"),
        "district_id": _get_val(data, "district_id"),
        "input_provenance": _nested_get(data, "thermal_result", "input_provenance")
        or _get_val(data, "input_provenance")
        or {},
        "model_info": _get_val(metadata, "model_info", _get_val(data, "model_info")),
        "raw": data,
    }


@dataclass
class ForecastPointRecord:
    """One forecast-aware valid-time record at one weather point."""
    forecast_valid_at: Optional[datetime]
    retrieved_at: Optional[datetime]
    source: Optional[str]
    requested_latitude: Optional[float]
    requested_longitude: Optional[float]
    returned_latitude: Optional[float]
    returned_longitude: Optional[float]
    forecast_snapshot_id: Optional[str]
    forecast_horizon_hours: Optional[float]
    forecast_lineage_type: str = FORECAST_LINEAGE_TYPE_RETRIEVAL
    weather: Optional[Dict[str, Any]] = None
    thermal_result: Optional[Dict[str, Any]] = None
    risk_result: Optional[Dict[str, Any]] = None
    data_provenance: Dict[str, str] = field(default_factory=dict)
    district_id: Optional[str] = None
    source_generationtime_ms: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "forecast_valid_at": self.forecast_valid_at.isoformat() if isinstance(self.forecast_valid_at, datetime) else self.forecast_valid_at,
            "retrieved_at": self.retrieved_at.isoformat() if isinstance(self.retrieved_at, datetime) else self.retrieved_at,
            "source": self.source,
            "requested_latitude": self.requested_latitude,
            "requested_longitude": self.requested_longitude,
            "returned_latitude": self.returned_latitude,
            "returned_longitude": self.returned_longitude,
            "forecast_snapshot_id": self.forecast_snapshot_id,
            "forecast_horizon_hours": self.forecast_horizon_hours,
            "forecast_lineage_type": self.forecast_lineage_type,
            "weather": self.weather,
            "thermal_result": self.thermal_result,
            "risk_result": self.risk_result,
            "data_provenance": self.data_provenance,
            "district_id": self.district_id,
            "source_generationtime_ms": self.source_generationtime_ms,
        }


def build_forecast_point(
    record: Union[CanonicalWeatherRecord, Dict[str, Any]],
) -> ForecastPointRecord:
    fields = extract_point_fields(record)
    valid_raw = fields["forecast_valid_at"]
    retrieved_raw = fields["retrieved_at"]

    if is_naive_datetime(valid_raw):
        valid = valid_raw
    else:
        parsed_valid = parse_utc_datetime(valid_raw)
        valid = parsed_valid if parsed_valid is not None else (valid_raw if valid_raw not in (None, "") else None)

    if is_naive_datetime(retrieved_raw):
        retrieved = retrieved_raw
    else:
        parsed_retrieved = parse_utc_datetime(retrieved_raw)
        retrieved = parsed_retrieved if parsed_retrieved is not None else (
            retrieved_raw if retrieved_raw not in (None, "") else None
        )

    parsed_valid_for_horizon = valid if isinstance(valid, datetime) and valid.tzinfo else None
    parsed_retrieved_for_horizon = retrieved if isinstance(retrieved, datetime) and retrieved.tzinfo else None

    source = fields["source"]
    returned_lat = round_coordinate(fields["returned_latitude"])
    returned_lon = round_coordinate(fields["returned_longitude"])
    snapshot_id = None
    if (
        isinstance(retrieved, datetime)
        and retrieved.tzinfo is not None
        and source
        and returned_lat is not None
        and returned_lon is not None
    ):
        snapshot_id = build_retrieval_snapshot_id(source, retrieved, returned_lat, returned_lon)

    provenance = {
        "weather": weather_provenance_for_source(source),
        "forecast_lineage": FORECAST_LINEAGE_TYPE_RETRIEVAL,
    }
    thermal_prov = fields.get("input_provenance") or {}
    if isinstance(thermal_prov, dict):
        for key, value in thermal_prov.items():
            provenance[f"thermal_{key}"] = value.value if hasattr(value, "value") else str(value)

    generationtime = fields.get("model_info")
    if generationtime is not None:
        generationtime = str(generationtime)

    return ForecastPointRecord(
        forecast_valid_at=valid,
        retrieved_at=retrieved,
        source=source,
        requested_latitude=round_coordinate(fields["requested_latitude"]),
        requested_longitude=round_coordinate(fields["requested_longitude"]),
        returned_latitude=returned_lat,
        returned_longitude=returned_lon,
        forecast_snapshot_id=snapshot_id,
        forecast_horizon_hours=compute_forecast_horizon_hours(
            parsed_retrieved_for_horizon,
            parsed_valid_for_horizon,
        ),
        forecast_lineage_type=FORECAST_LINEAGE_TYPE_RETRIEVAL,
        weather=fields.get("weather"),
        thermal_result=fields.get("thermal_result"),
        risk_result=fields.get("risk_result"),
        data_provenance=provenance,
        district_id=fields.get("district_id"),
        source_generationtime_ms=generationtime,
    )


def annotate_forecast_metadata(record_dict: Dict[str, Any]) -> Dict[str, Any]:
    """Attach retrieval-lineage fields onto an ingestion record dict. Does not invent run IDs."""
    point = build_forecast_point(record_dict)
    record_dict["forecast_snapshot_id"] = point.forecast_snapshot_id
    record_dict["forecast_horizon_hours"] = point.forecast_horizon_hours
    record_dict["forecast_lineage_type"] = point.forecast_lineage_type
    return record_dict


def _location_key(point: ForecastPointRecord) -> Tuple[Optional[float], Optional[float]]:
    return (point.returned_latitude, point.returned_longitude)


def _snapshot_group_key(point: ForecastPointRecord) -> Tuple[Any, ...]:
    retrieved = parse_utc_datetime(point.retrieved_at)
    retrieved_key = retrieved.isoformat() if retrieved else None
    return (point.source, retrieved_key, point.returned_latitude, point.returned_longitude)


@dataclass
class ForecastSequence:
    """Chronological sequence of forecast-aware records for one weather point snapshot."""
    points: List[ForecastPointRecord]
    issues: List[ForecastIssue] = field(default_factory=list)
    expected_interval: timedelta = EXPECTED_HOURLY_INTERVAL
    usable_for_analysis: bool = True

    @property
    def source(self) -> Optional[str]:
        sources = {p.source for p in self.points if p.source}
        return next(iter(sources), None) if len(sources) == 1 else None

    @property
    def retrieved_at(self) -> Optional[datetime]:
        times = {parse_utc_datetime(p.retrieved_at) for p in self.points}
        times.discard(None)
        return next(iter(times)) if len(times) == 1 else None

    @property
    def snapshot_id(self) -> Optional[str]:
        ids = {p.forecast_snapshot_id for p in self.points if p.forecast_snapshot_id}
        return next(iter(ids), None) if len(ids) == 1 else None

    def chronological_points(self) -> List[ForecastPointRecord]:
        dated = [p for p in self.points if isinstance(p.forecast_valid_at, datetime) and p.forecast_valid_at.tzinfo]
        return sorted(dated, key=lambda p: p.forecast_valid_at)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "forecast_snapshot_id": self.snapshot_id,
            "source": self.source,
            "retrieved_at": self.retrieved_at.isoformat() if self.retrieved_at else None,
            "forecast_lineage_type": FORECAST_LINEAGE_TYPE_RETRIEVAL,
            "usable_for_analysis": self.usable_for_analysis,
            "point_count": len(self.points),
            "issues": [issue.to_dict() for issue in self.issues],
            "points": [p.to_dict() for p in self.chronological_points()],
        }


def assess_forecast_sequence(
    points: Sequence[ForecastPointRecord],
    expected_interval: timedelta = EXPECTED_HOURLY_INTERVAL,
) -> ForecastSequence:
    """Validate a candidate sequence. Flags problems; never interpolates missing hours."""
    issues: List[ForecastIssue] = []
    usable = True

    sources = {p.source for p in points if p.source}
    if len(sources) > 1:
        issues.append(ForecastIssue(
            ForecastIssueCode.MIXED_SOURCE,
            f"Sequence mixes sources: {sorted(str(s) for s in sources)}",
        ))
        usable = False

    locations = {_location_key(p) for p in points if p.returned_latitude is not None}
    if len(locations) > 1:
        issues.append(ForecastIssue(
            ForecastIssueCode.MIXED_LOCATION,
            f"Sequence mixes weather points: {sorted(locations)}",
        ))
        usable = False

    for point in points:
        if point.forecast_valid_at is None:
            issues.append(ForecastIssue(
                ForecastIssueCode.MISSING_VALID_TIMESTAMP,
                "forecast_valid_at is missing",
            ))
            usable = False
        elif is_naive_datetime(point.forecast_valid_at):
            issues.append(ForecastIssue(
                ForecastIssueCode.NAIVE_TIMESTAMP,
                "forecast_valid_at is not timezone-aware",
                forecast_valid_at=None,
            ))
            usable = False
        elif not isinstance(point.forecast_valid_at, datetime):
            issues.append(ForecastIssue(
                ForecastIssueCode.INVALID_TIMESTAMP,
                "forecast_valid_at is not a valid timestamp",
            ))
            usable = False

        if point.retrieved_at is None:
            issues.append(ForecastIssue(
                ForecastIssueCode.MISSING_RETRIEVAL_TIMESTAMP,
                "retrieved_at is missing",
                forecast_valid_at=parse_utc_datetime(point.forecast_valid_at),
            ))
            usable = False
        elif is_naive_datetime(point.retrieved_at):
            issues.append(ForecastIssue(
                ForecastIssueCode.NAIVE_TIMESTAMP,
                "retrieved_at is not timezone-aware",
            ))
            usable = False

        horizon = point.forecast_horizon_hours
        if horizon is None and point.forecast_valid_at and point.retrieved_at:
            issues.append(ForecastIssue(
                ForecastIssueCode.INVALID_HORIZON,
                "forecast horizon could not be calculated",
                forecast_valid_at=parse_utc_datetime(point.forecast_valid_at),
            ))
        elif horizon is not None and abs(horizon) > MAX_SUPPORTED_HORIZON_HOURS:
            issues.append(ForecastIssue(
                ForecastIssueCode.INVALID_HORIZON,
                f"forecast horizon {horizon:.2f}h exceeds supported Open-Meteo range",
                forecast_valid_at=parse_utc_datetime(point.forecast_valid_at),
            ))

    before_retrieval = [
        p for p in points
        if p.forecast_horizon_hours is not None and p.forecast_horizon_hours < 0
    ]
    if before_retrieval:
        first_valid = parse_utc_datetime(before_retrieval[0].forecast_valid_at)
        issues.append(ForecastIssue(
            ForecastIssueCode.VALID_BEFORE_RETRIEVAL,
            (
                f"{len(before_retrieval)} valid time(s) occur before retrieval. "
                "Open-Meteo hourly series typically starts at 00:00 UTC of the current day. "
                "These hours are retained; they are not dropped or interpolated."
            ),
            forecast_valid_at=first_valid,
        ))

    dated = [
        p for p in points
        if isinstance(p.forecast_valid_at, datetime) and p.forecast_valid_at.tzinfo is not None
    ]
    input_order = [p.forecast_valid_at for p in dated]
    chronological = sorted(dated, key=lambda p: p.forecast_valid_at)
    if input_order and input_order != [p.forecast_valid_at for p in chronological]:
        issues.append(ForecastIssue(
            ForecastIssueCode.NON_CHRONOLOGICAL_INPUT,
            "Input records were not in chronological forecast_valid_at order",
        ))

    valid_times = [p.forecast_valid_at for p in chronological]
    seen: Dict[datetime, int] = {}
    for valid_at in valid_times:
        seen[valid_at] = seen.get(valid_at, 0) + 1
    for valid_at, count in seen.items():
        if count > 1:
            issues.append(ForecastIssue(
                ForecastIssueCode.DUPLICATE_VALID_TIMESTAMP,
                f"Valid timestamp occurs {count} times in this snapshot",
                forecast_valid_at=valid_at,
            ))

    unique_times = sorted(set(valid_times))
    intervals: List[timedelta] = []
    for previous, current in zip(unique_times, unique_times[1:]):
        intervals.append(current - previous)

    if intervals:
        irregular = [
            interval for interval in intervals
            if abs(interval - expected_interval) > INTERVAL_TOLERANCE
        ]
        if irregular:
            issues.append(ForecastIssue(
                ForecastIssueCode.IRREGULAR_INTERVAL,
                f"Found {len(irregular)} interval(s) that differ from {expected_interval}",
            ))

        if unique_times:
            cursor = unique_times[0]
            missing: List[datetime] = []
            while cursor < unique_times[-1]:
                cursor = cursor + expected_interval
                if cursor not in seen and cursor <= unique_times[-1]:
                    missing.append(cursor)
            if missing:
                issues.append(ForecastIssue(
                    ForecastIssueCode.FORECAST_GAP,
                    f"{len(missing)} missing hourly valid time(s); no interpolation applied",
                    forecast_valid_at=missing[0],
                ))

    return ForecastSequence(
        points=list(chronological if chronological else points),
        issues=issues,
        expected_interval=expected_interval,
        usable_for_analysis=usable,
    )


def build_forecast_sequence(
    records: Iterable[Union[CanonicalWeatherRecord, Dict[str, Any], ForecastPointRecord]],
    expected_interval: timedelta = EXPECTED_HOURLY_INTERVAL,
) -> ForecastSequence:
    points: List[ForecastPointRecord] = []
    for record in records:
        if isinstance(record, ForecastPointRecord):
            points.append(record)
        else:
            points.append(build_forecast_point(record))
    return assess_forecast_sequence(points, expected_interval=expected_interval)


@dataclass
class ForecastSnapshot:
    """
    What the system knew from this source at this retrieval time for one weather point.

    Snapshot identity is retrieval lineage, not NWP model-run identity.
    """
    snapshot_id: Optional[str]
    source: Optional[str]
    retrieved_at: Optional[datetime]
    returned_latitude: Optional[float]
    returned_longitude: Optional[float]
    requested_latitude: Optional[float]
    requested_longitude: Optional[float]
    forecast_lineage_type: str
    sequence: ForecastSequence

    def to_dict(self) -> Dict[str, Any]:
        return {
            "forecast_snapshot_id": self.snapshot_id,
            "forecast_lineage_type": self.forecast_lineage_type,
            "source": self.source,
            "retrieved_at": self.retrieved_at.isoformat() if self.retrieved_at else None,
            "returned_latitude": self.returned_latitude,
            "returned_longitude": self.returned_longitude,
            "requested_latitude": self.requested_latitude,
            "requested_longitude": self.requested_longitude,
            "sequence": self.sequence.to_dict(),
        }


def group_forecast_snapshots(
    records: Iterable[Union[CanonicalWeatherRecord, Dict[str, Any], ForecastPointRecord]],
) -> List[ForecastSnapshot]:
    """Group records into retrieval snapshots keyed by source + retrieved_at + weather point."""
    buckets: Dict[Tuple[Any, ...], List[ForecastPointRecord]] = {}
    for record in records:
        point = record if isinstance(record, ForecastPointRecord) else build_forecast_point(record)
        buckets.setdefault(_snapshot_group_key(point), []).append(point)

    snapshots: List[ForecastSnapshot] = []
    for points in buckets.values():
        sequence = assess_forecast_sequence(points)
        first = points[0]
        snapshots.append(ForecastSnapshot(
            snapshot_id=first.forecast_snapshot_id,
            source=first.source,
            retrieved_at=parse_utc_datetime(first.retrieved_at),
            returned_latitude=first.returned_latitude,
            returned_longitude=first.returned_longitude,
            requested_latitude=first.requested_latitude,
            requested_longitude=first.requested_longitude,
            forecast_lineage_type=FORECAST_LINEAGE_TYPE_RETRIEVAL,
            sequence=sequence,
        ))
    snapshots.sort(key=lambda s: (s.retrieved_at or datetime.min.replace(tzinfo=timezone.utc), s.snapshot_id or ""))
    return snapshots
