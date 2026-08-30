"""
End-to-end Chapter 1 analytical pipeline composition.
"""
from dataclasses import dataclass
from typing import Optional, Dict, Any

from models import CanonicalWeatherRecord
from risk import HumanRiskEngine, HumanRiskRecord
from spatial import SpatialAssociation
from thermal import ThermalStressEngine, ThermalStressRecord
from decision import DecisionSupportEngine, DecisionSupportRecord


@dataclass
class Chapter1Result:
    """Structured output for one weather point through Chapter 1 analytics."""
    weather_record: CanonicalWeatherRecord
    spatial_association: Optional[SpatialAssociation]
    thermal: ThermalStressRecord
    risk: HumanRiskRecord
    decision_support: Optional[DecisionSupportRecord] = None

    def to_dict(self) -> Dict[str, Any]:
        spatial = None
        if self.spatial_association is not None:
            spatial = {
                "district_id": self.spatial_association.district_id,
                "district_name": self.spatial_association.district_name,
                "state_id": self.spatial_association.state_id,
                "state_name": self.spatial_association.state_name,
                "status": self.spatial_association.status.value,
                "status_detail": self.spatial_association.status_detail,
            }

        return {
            "weather": self.weather_record.model_dump(),
            "spatial_association": spatial,
            "thermal": self.thermal.to_dict(),
            "risk": self.risk.to_dict(),
            "decision_support": self.decision_support.to_dict() if self.decision_support else None
        }


class Chapter1Pipeline:
    """Connects normalized weather, district association, thermal stress, and risk."""

    def __init__(self):
        self.thermal_engine = ThermalStressEngine
        self.risk_engine = HumanRiskEngine
        self.decision_engine = DecisionSupportEngine

    def evaluate(
        self,
        record: CanonicalWeatherRecord,
        spatial_association: Optional[SpatialAssociation] = None,
        persistence_hours: int = 1,
    ) -> Chapter1Result:
        record_dict = record.model_dump()
        if spatial_association is not None:
            record_dict.update({
                "district_id": spatial_association.district_id,
                "district_name": spatial_association.district_name,
                "state_id": spatial_association.state_id,
                "state_name": spatial_association.state_name,
            })

        thermal = self.thermal_engine.calculate_from_weather_dict(record_dict)
        risk = self.risk_engine.evaluate_record(
            thermal_record=thermal,
            consecutive_hours=persistence_hours,
        )
        decision = self.decision_engine.evaluate(risk, thermal)
        
        return Chapter1Result(record, spatial_association, thermal, risk, decision)
