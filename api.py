"""Minimal district-intelligence API for the resQ GIS client.

The API deliberately separates geography from intelligence.  District polygons
come from the repository's Census 2011 GeoJSON; scores are supplied by the
backend contract and are never calculated in the browser.
"""
from __future__ import annotations

from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field


APP_ROOT = Path(__file__).resolve().parent
BOUNDARY_PATH = APP_ROOT / "data" / "india_districts.geojson"

RiskLevel = Literal["LOW", "MODERATE", "HIGH", "VERY_HIGH", "EXTREME"]
DataMode = Literal["live", "demo"]


def district_id_from_properties(properties: Dict[str, Any]) -> str:
    """Return the same deterministic ID convention as the production registry."""
    state_code = str(properties.get("st_code") or "").strip()
    district_code = str(properties.get("dt_code") or "").strip()
    if state_code and district_code:
        return f"{state_code}_{district_code}"
    state_name = str(properties.get("st_nm") or "").strip()
    district_name = str(properties.get("district") or "").strip()
    return f"{state_name}_{district_name}".replace(" ", "_")


# A deterministic backend fixture for the shared API contract.  It is explicitly
# labelled DEMO; it is not weather observation or live district intelligence.
DEMO_DISTRICT_INTELLIGENCE: Dict[str, Dict[str, Any]] = {
    "15_261": {"resq_score": 18, "risk_level": "LOW"},
    "15_262": {"resq_score": 37, "risk_level": "MODERATE"},
    "15_263": {"resq_score": 56, "risk_level": "HIGH"},
    "15_264": {"resq_score": 74, "risk_level": "VERY_HIGH"},
    "15_265": {"resq_score": 90, "risk_level": "EXTREME"},
    "Delhi_Delhi": {"resq_score": 74, "risk_level": "VERY_HIGH"},
    "27_519": {"resq_score": 58, "risk_level": "HIGH"},
    "10_236": {"resq_score": 88, "risk_level": "EXTREME"},
}


class DistrictIntelligence(BaseModel):
    district_id: str
    district_name: str
    state_id: Optional[str] = None
    state_name: str
    resq_score: Optional[int] = Field(default=None, ge=0, le=100)
    risk_level: Optional[RiskLevel] = None
    data_available: bool


class DistrictCollection(BaseModel):
    mode: DataMode
    demo_notice: Optional[str] = None
    districts: List[DistrictIntelligence]


@lru_cache(maxsize=1)
def _district_index() -> Dict[str, Dict[str, str]]:
    with BOUNDARY_PATH.open(encoding="utf-8") as source:
        feature_collection = json.load(source)

    index: Dict[str, Dict[str, str]] = {}
    for feature in feature_collection.get("features", []):
        properties = feature.get("properties") or {}
        district_id = district_id_from_properties(properties)
        index[district_id] = {
            "district_id": district_id,
            "district_name": str(properties.get("district") or "Unknown district"),
            "state_id": str(properties.get("st_code") or "") or None,
            "state_name": str(properties.get("st_nm") or "Unknown state"),
        }
    return index


@lru_cache(maxsize=1)
def _district_geojson() -> Dict[str, Any]:
    """Load existing geography once, adding only the stable join identifier."""
    with BOUNDARY_PATH.open(encoding="utf-8") as source:
        feature_collection = json.load(source)
    for feature in feature_collection.get("features", []):
        properties = feature.setdefault("properties", {})
        properties["district_id"] = district_id_from_properties(properties)
    return feature_collection


def _intelligence_for_mode(mode: DataMode) -> List[DistrictIntelligence]:
    results: List[DistrictIntelligence] = []
    for district in _district_index().values():
        fixture = DEMO_DISTRICT_INTELLIGENCE.get(district["district_id"]) if mode == "demo" else None
        results.append(DistrictIntelligence(
            **district,
            resq_score=fixture["resq_score"] if fixture else None,
            risk_level=fixture["risk_level"] if fixture else None,
            data_available=fixture is not None,
        ))
    return results


app = FastAPI(title="resQ District Intelligence API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/api/v1/health")
def health() -> Dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/geography/districts")
def district_geography() -> Dict[str, Any]:
    """Existing Census 2011 WGS84 district geometry, not a second map source."""
    return deepcopy(_district_geojson())


@app.get("/api/v1/districts", response_model=DistrictCollection)
def district_intelligence(
    mode: DataMode = Query(default="live"),
) -> DistrictCollection:
    return DistrictCollection(
        mode=mode,
        demo_notice=(
            "Deterministic demo intelligence; values are not live observations."
            if mode == "demo" else None
        ),
        districts=_intelligence_for_mode(mode),
    )


@app.get("/api/v1/districts/{district_id}", response_model=DistrictIntelligence)
def district_detail(
    district_id: str,
    mode: DataMode = Query(default="live"),
) -> DistrictIntelligence:
    district = _district_index().get(district_id)
    if district is None:
        raise HTTPException(status_code=404, detail="District not found in Census 2011 geography")
    fixture = DEMO_DISTRICT_INTELLIGENCE.get(district_id) if mode == "demo" else None
    return DistrictIntelligence(
        **district,
        resq_score=fixture["resq_score"] if fixture else None,
        risk_level=fixture["risk_level"] if fixture else None,
        data_available=fixture is not None,
    )
