"""
Spatial foundation for resQ Heatwave Early Warning System.
Handles point-to-district association and administrative boundary operations.
"""
from typing import Optional, Dict, Any, List
from enum import Enum
from shapely.geometry import Point, Polygon, MultiPolygon, shape
from dataclasses import dataclass
import json


class SpatialAssociationStatus(str, Enum):
    """Status of spatial association."""
    ASSIGNED = "assigned"
    UNASSIGNED = "unassigned"
    OUTSIDE_COVERAGE = "outside_coverage"
    INVALID_COORDINATES = "invalid_coordinates"
    BOUNDARY_CASE = "boundary_case"


@dataclass
class District:
    """Administrative district representation."""
    district_id: str
    district_name: str
    state_id: str
    state_name: str
    geometry: Optional[Polygon] = None
    source: str = "unknown"
    source_version: Optional[str] = None


@dataclass
class SpatialAssociation:
    """Result of point-to-district association."""
    district_id: Optional[str]
    district_name: Optional[str]
    state_id: Optional[str]
    state_name: Optional[str]
    status: SpatialAssociationStatus
    status_detail: Optional[str] = None


class SpatialRegistry:
    """
    Registry for administrative boundaries and spatial operations.
    
    This class manages district/state boundaries and provides
    point-to-district association capabilities.
    """
    
    def __init__(self):
        self._districts: Dict[str, District] = {}
        self._districts_by_name: Dict[str, District] = {}
        self._boundary_source: Optional[str] = None
        self._boundary_version: Optional[str] = None
    
    def register_district(self, district: District) -> None:
        """
        Register a district in the registry.
        
        Args:
            district: District to register
        """
        self._districts[district.district_id] = district
        self._districts_by_name[district.district_name.lower()] = district
    
    def register_districts(self, districts: List[District]) -> None:
        """
        Register multiple districts.
        
        Args:
            districts: List of districts to register
        """
        for district in districts:
            self.register_district(district)
    
    def set_boundary_source(self, source: str, version: Optional[str] = None) -> None:
        """
        Set the boundary data source metadata.
        
        Args:
            source: Source identifier
            version: Optional version string
        """
        self._boundary_source = source
        self._boundary_version = version
    
    def get_district_by_id(self, district_id: str) -> Optional[District]:
        """
        Get district by ID.
        
        Args:
            district_id: District identifier
        
        Returns:
            District if found, None otherwise
        """
        return self._districts.get(district_id)
    
    def get_district_by_name(self, district_name: str) -> Optional[District]:
        """
        Get district by name.
        
        Args:
            district_name: District name
        
        Returns:
            District if found, None otherwise
        """
        return self._districts_by_name.get(district_name.lower())
    
    def find_district_for_point(
        self,
        latitude: float,
        longitude: float,
        use_model_coordinate: bool = True
    ) -> SpatialAssociation:
        """
        Find which district contains a geographic point.
        
        Args:
            latitude: Point latitude
            longitude: Point longitude
            use_model_coordinate: If True, use the coordinate for spatial association
                                 (typically Should be True for model grid coordinates)
        
        Returns:
            SpatialAssociation with district information or status
        """
        # Validate coordinates
        if not -90 <= latitude <= 90:
            return SpatialAssociation(
                district_id=None,
                district_name=None,
                state_id=None,
                state_name=None,
                status=SpatialAssociationStatus.INVALID_COORDINATES,
                status_detail=f"Latitude {latitude} out of range [-90, 90]"
            )
        
        if not -180 <= longitude <= 180:
            return SpatialAssociation(
                district_id=None,
                district_name=None,
                state_id=None,
                state_name=None,
                status=SpatialAssociationStatus.INVALID_COORDINATES,
                status_detail=f"Longitude {longitude} out of range [-180, 180]"
            )
        
        # Create point
        point = Point(longitude, latitude)
        
        # Check each district for containment
        for district in self._districts.values():
            if district.geometry is None:
                continue
            
            # Use contains for strict containment
            if district.geometry.contains(point):
                return SpatialAssociation(
                    district_id=district.district_id,
                    district_name=district.district_name,
                    state_id=district.state_id,
                    state_name=district.state_name,
                    status=SpatialAssociationStatus.ASSIGNED
                )
            
            # Check for boundary case (point on edge)
            if district.geometry.touches(point) or district.geometry.intersects(point):
                return SpatialAssociation(
                    district_id=district.district_id,
                    district_name=district.district_name,
                    state_id=district.state_id,
                    state_name=district.state_name,
                    status=SpatialAssociationStatus.BOUNDARY_CASE,
                    status_detail="Point on district boundary"
                )
        
        # No district found
        if not self._districts:
            return SpatialAssociation(
                district_id=None,
                district_name=None,
                state_id=None,
                state_name=None,
                status=SpatialAssociationStatus.UNASSIGNED,
                status_detail="No districts registered in registry"
            )
        
        return SpatialAssociation(
            district_id=None,
            district_name=None,
            state_id=None,
            state_name=None,
            status=SpatialAssociationStatus.OUTSIDE_COVERAGE,
            status_detail="Point not within any registered district boundary"
        )
    
    def get_districts_in_state(self, state_id: str) -> List[District]:
        """
        Get all districts in a state.
        
        Args:
            state_id: State identifier
        
        Returns:
            List of districts in the state
        """
        return [
            district for district in self._districts.values()
            if district.state_id == state_id
        ]
    
    def get_all_states(self) -> List[Dict[str, str]]:
        """
        Get all unique states.
        
        Returns:
            List of state dictionaries with id and name
        """
        states = {}
        for district in self._districts.values():
            if district.state_id not in states:
                states[district.state_id] = district.state_name
        
        return [
            {"state_id": state_id, "state_name": state_name}
            for state_id, state_name in states.items()
        ]
    
    def get_registry_info(self) -> Dict[str, Any]:
        """
        Get registry metadata.
        
        Returns:
            Dictionary with registry information
        """
        return {
            "boundary_source": self._boundary_source,
            "boundary_version": self._boundary_version,
            "district_count": len(self._districts),
            "state_count": len(self.get_all_states())
        }


# Global registry instance
_spatial_registry: Optional[SpatialRegistry] = None


def get_spatial_registry() -> SpatialRegistry:
    """
    Get the global spatial registry instance.
    
    Returns:
        SpatialRegistry instance
    """
    global _spatial_registry
    if _spatial_registry is None:
        _spatial_registry = SpatialRegistry()
    return _spatial_registry


def initialize_test_registry() -> SpatialRegistry:
    """
    Initialize a test registry with sample Delhi districts.
    
    This is for testing purposes. In production, this would be
    populated from actual boundary data files.
    
    Returns:
        Initialized SpatialRegistry
    """
    registry = get_spatial_registry()
    
    # Create simplified test polygons for Delhi districts
    # These are approximate for testing only
    
    # Central Delhi (simplified)
    central_delhi = Polygon([
        (77.2000, 28.6300),
        (77.2300, 28.6300),
        (77.2300, 28.6500),
        (77.2000, 28.6500),
        (77.2000, 28.6300)
    ])
    
    # New Delhi (simplified)
    new_delhi = Polygon([
        (77.1900, 28.6000),
        (77.2200, 28.6000),
        (77.2200, 28.6300),
        (77.1900, 28.6300),
        (77.1900, 28.6000)
    ])
    
    # North Delhi (simplified)
    north_delhi = Polygon([
        (77.2000, 28.6500),
        (77.2300, 28.6500),
        (77.2300, 28.6800),
        (77.2000, 28.6800),
        (77.2000, 28.6500)
    ])
    
    # Register districts
    registry.register_district(District(
        district_id="DL001",
        district_name="Central Delhi",
        state_id="DL",
        state_name="Delhi",
        geometry=central_delhi,
        source="test_data",
        source_version="1.0"
    ))
    
    registry.register_district(District(
        district_id="DL002",
        district_name="New Delhi",
        state_id="DL",
        state_name="Delhi",
        geometry=new_delhi,
        source="test_data",
        source_version="1.0"
    ))
    
    registry.register_district(District(
        district_id="DL003",
        district_name="North Delhi",
        state_id="DL",
        state_name="Delhi",
        geometry=north_delhi,
        source="test_data",
        source_version="1.0"
    ))
    
    registry.set_boundary_source("test_data", "1.0")
    
    return registry


def initialize_production_registry(geojson_path: str = "data/india_districts.geojson") -> SpatialRegistry:
    """
    Initialize production registry with real Indian district boundaries from GeoJSON.
    
    This loads actual administrative boundary data for production use.
    
    Args:
        geojson_path: Path to the GeoJSON file containing district boundaries
    
    Returns:
        Initialized SpatialRegistry with real district data
    
    Raises:
        FileNotFoundError: If GeoJSON file does not exist
        ValueError: If GeoJSON is invalid or missing required fields
    """
    import sys
    
    registry = get_spatial_registry()
    
    # Clear existing districts
    registry._districts.clear()
    registry._districts_by_name.clear()
    
    # Read GeoJSON
    try:
        with open(geojson_path, 'r', encoding='utf-8') as f:
            geojson_data = json.load(f)
    except FileNotFoundError:
        raise FileNotFoundError(f"Boundary data file not found: {geojson_path}")
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid GeoJSON file: {e}")
    
    features = geojson_data.get('features', [])
    
    if not features:
        raise ValueError("GeoJSON contains no features")
    
    # Check for required properties
    if features:
        props = features[0].get('properties', {})
        required_props = ['district', 'st_nm']
        missing_props = [prop for prop in required_props if prop not in props]
        if missing_props:
            raise ValueError(f"Missing required properties: {missing_props}")
    
    # Load districts
    loaded_count = 0
    skipped_count = 0
    
    for idx, feature in enumerate(features):
        try:
            # Extract district info from properties
            props = feature.get('properties', {})
            district_name = props.get('district')
            state_name = props.get('st_nm')
            state_code = props.get('st_code', '')
            district_code = props.get('dt_code', '')
            year = props.get('year', '')
            
            if not district_name or not state_name:
                skipped_count += 1
                continue
            
            # Create district ID
            if state_code and district_code:
                district_id = f"{state_code}_{district_code}"
            else:
                district_id = f"{state_name}_{district_name}".replace(" ", "_")
            
            # Get geometry
            geom_data = feature.get('geometry')
            if geom_data is None:
                skipped_count += 1
                continue
            
            geom = shape(geom_data)
            
            # Validate geometry
            if geom is None or geom.is_empty:
                skipped_count += 1
                continue
            
            if not geom.is_valid:
                geom = geom.buffer(0)
                if not geom.is_valid:
                    skipped_count += 1
                    continue
            
            # Convert to Polygon if MultiPolygon
            if isinstance(geom, MultiPolygon):
                geom = max(geom.geoms, key=lambda g: g.area)
            
            # Create district
            district = District(
                district_id=district_id,
                district_name=district_name,
                state_id=state_code if state_code else state_name[:2].upper(),
                state_name=state_name,
                geometry=geom,
                source="india-maps-data (udit-001)",
                source_version=year if year else "2011_c"
            )
            
            registry.register_district(district)
            loaded_count += 1
            
        except Exception:
            skipped_count += 1
    
    # Set source metadata
    registry.set_boundary_source("india-maps-data (udit-001)", "2011_c")
    
    return registry
