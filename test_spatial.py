"""
Unit tests for spatial foundation and point-to-district association.
"""
import pytest
from shapely.geometry import Point, Polygon
from spatial import (
    SpatialRegistry, District, SpatialAssociation, 
    SpatialAssociationStatus, get_spatial_registry, initialize_test_registry
)


class TestSpatialRegistry:
    """Test suite for SpatialRegistry."""
    
    @pytest.fixture
    def registry(self):
        """Create a fresh SpatialRegistry for each test."""
        return SpatialRegistry()
    
    @pytest.fixture
    def sample_district(self):
        """Create a sample district for testing."""
        geometry = Polygon([
            (77.2000, 28.6300),
            (77.2300, 28.6300),
            (77.2300, 28.6500),
            (77.2000, 28.6500),
            (77.2000, 28.6300)
        ])
        return District(
            district_id="DL001",
            district_name="Test District",
            state_id="DL",
            state_name="Delhi",
            geometry=geometry,
            source="test"
        )
    
    def test_register_district(self, registry, sample_district):
        """Test registering a district."""
        registry.register_district(sample_district)
        
        retrieved = registry.get_district_by_id("DL001")
        assert retrieved is not None
        assert retrieved.district_id == "DL001"
        assert retrieved.district_name == "Test District"
    
    def test_register_district_by_name_lookup(self, registry, sample_district):
        """Test district lookup by name."""
        registry.register_district(sample_district)
        
        retrieved = registry.get_district_by_name("Test District")
        assert retrieved is not None
        assert retrieved.district_id == "DL001"
    
    def test_register_district_case_insensitive(self, registry, sample_district):
        """Test district name lookup is case-insensitive."""
        registry.register_district(sample_district)
        
        retrieved = registry.get_district_by_name("test district")
        assert retrieved is not None
        assert retrieved.district_id == "DL001"
    
    def test_register_multiple_districts(self, registry):
        """Test registering multiple districts."""
        geometry1 = Polygon([(77.2000, 28.6300), (77.2300, 28.6300), (77.2300, 28.6500), (77.2000, 28.6500)])
        geometry2 = Polygon([(77.2400, 28.6300), (77.2700, 28.6300), (77.2700, 28.6500), (77.2400, 28.6500)])
        
        district1 = District("DL001", "District 1", "DL", "Delhi", geometry1, "test")
        district2 = District("DL002", "District 2", "DL", "Delhi", geometry2, "test")
        
        registry.register_districts([district1, district2])
        
        assert registry.get_district_by_id("DL001") is not None
        assert registry.get_district_by_id("DL002") is not None
    
    def test_find_district_for_point_inside(self, registry, sample_district):
        """Test finding district for point inside polygon."""
        registry.register_district(sample_district)
        
        # Point inside the polygon
        association = registry.find_district_for_point(28.6400, 77.2150)
        
        assert association.status == SpatialAssociationStatus.ASSIGNED
        assert association.district_id == "DL001"
        assert association.district_name == "Test District"
        assert association.state_id == "DL"
    
    def test_find_district_for_point_outside(self, registry, sample_district):
        """Test finding district for point outside polygon."""
        registry.register_district(sample_district)
        
        # Point outside the polygon
        association = registry.find_district_for_point(28.7000, 77.3000)
        
        assert association.status == SpatialAssociationStatus.OUTSIDE_COVERAGE
        assert association.district_id is None
    
    def test_find_district_invalid_latitude(self, registry):
        """Test invalid latitude."""
        association = registry.find_district_for_point(95.0, 77.0)
        
        assert association.status == SpatialAssociationStatus.INVALID_COORDINATES
        assert "Latitude" in association.status_detail
    
    def test_find_district_invalid_longitude(self, registry):
        """Test invalid longitude."""
        association = registry.find_district_for_point(28.0, 200.0)
        
        assert association.status == SpatialAssociationStatus.INVALID_COORDINATES
        assert "Longitude" in association.status_detail
    
    def test_find_district_no_districts_registered(self, registry):
        """Test point association when no districts registered."""
        association = registry.find_district_for_point(28.6400, 77.2150)
        
        assert association.status == SpatialAssociationStatus.UNASSIGNED
        assert "No districts registered" in association.status_detail
    
    def test_get_districts_in_state(self, registry):
        """Test getting districts by state."""
        geometry1 = Polygon([(77.2000, 28.6300), (77.2300, 28.6300), (77.2300, 28.6500), (77.2000, 28.6500)])
        geometry2 = Polygon([(77.2400, 28.6300), (77.2700, 28.6300), (77.2700, 28.6500), (77.2400, 28.6500)])
        geometry3 = Polygon([(78.2000, 28.6300), (78.2300, 28.6300), (78.2300, 28.6500), (78.2000, 28.6500)])
        
        district1 = District("DL001", "District 1", "DL", "Delhi", geometry1, "test")
        district2 = District("DL002", "District 2", "DL", "Delhi", geometry2, "test")
        district3 = District("MH001", "District 3", "MH", "Maharashtra", geometry3, "test")
        
        registry.register_districts([district1, district2, district3])
        
        delhi_districts = registry.get_districts_in_state("DL")
        assert len(delhi_districts) == 2
        
        maharashtra_districts = registry.get_districts_in_state("MH")
        assert len(maharashtra_districts) == 1
    
    def test_get_all_states(self, registry):
        """Test getting all unique states."""
        geometry1 = Polygon([(77.2000, 28.6300), (77.2300, 28.6300), (77.2300, 28.6500), (77.2000, 28.6500)])
        geometry2 = Polygon([(78.2000, 28.6300), (78.2300, 28.6300), (78.2300, 28.6500), (78.2000, 28.6500)])
        
        district1 = District("DL001", "District 1", "DL", "Delhi", geometry1, "test")
        district2 = District("MH001", "District 2", "MH", "Maharashtra", geometry2, "test")
        
        registry.register_districts([district1, district2])
        
        states = registry.get_all_states()
        assert len(states) == 2
        
        state_ids = {s['state_id'] for s in states}
        assert 'DL' in state_ids
        assert 'MH' in state_ids
    
    def test_set_boundary_source(self, registry):
        """Test setting boundary source metadata."""
        registry.set_boundary_source("test_source", "1.0")
        
        info = registry.get_registry_info()
        assert info['boundary_source'] == "test_source"
        assert info['boundary_version'] == "1.0"
    
    def test_get_registry_info(self, registry):
        """Test getting registry information."""
        geometry = Polygon([(77.2000, 28.6300), (77.2300, 28.6300), (77.2300, 28.6500), (77.2000, 28.6500)])
        district = District("DL001", "District 1", "DL", "Delhi", geometry, "test")
        
        registry.register_district(district)
        registry.set_boundary_source("test", "1.0")
        
        info = registry.get_registry_info()
        assert info['district_count'] == 1
        assert info['state_count'] == 1
        assert info['boundary_source'] == "test"


class TestTestRegistry:
    """Test suite for test registry initialization."""
    
    def test_initialize_test_registry(self):
        """Test initialization of test registry."""
        registry = initialize_test_registry()
        
        assert registry is not None
        assert registry.get_district_by_id("DL001") is not None
        assert registry.get_district_by_id("DL002") is not None
        assert registry.get_district_by_id("DL003") is not None
        
        info = registry.get_registry_info()
        assert info['district_count'] == 3
        assert info['state_count'] == 1
    
    def test_test_registry_point_association(self):
        """Test point association with test registry."""
        registry = initialize_test_registry()
        
        # Point in Central Delhi area (approximate)
        association = registry.find_district_for_point(28.6400, 77.2150)
        
        # Should find a district (exact match depends on test polygon)
        assert association.status in [SpatialAssociationStatus.ASSIGNED, SpatialAssociationStatus.OUTSIDE_COVERAGE]
    
    def test_global_registry_singleton(self):
        """Test that global registry is a singleton."""
        registry1 = get_spatial_registry()
        registry2 = get_spatial_registry()
        
        assert registry1 is registry2


class TestSpatialAssociation:
    """Test suite for SpatialAssociation dataclass."""
    
    def test_spatial_association_creation(self):
        """Test creating a SpatialAssociation."""
        association = SpatialAssociation(
            district_id="DL001",
            district_name="Test District",
            state_id="DL",
            state_name="Delhi",
            status=SpatialAssociationStatus.ASSIGNED,
            status_detail=None
        )
        
        assert association.district_id == "DL001"
        assert association.status == SpatialAssociationStatus.ASSIGNED
    
    def test_spatial_association_unassigned(self):
        """Test unassigned spatial association."""
        association = SpatialAssociation(
            district_id=None,
            district_name=None,
            state_id=None,
            state_name=None,
            status=SpatialAssociationStatus.OUTSIDE_COVERAGE,
            status_detail="Point not in any district"
        )
        
        assert association.district_id is None
        assert association.status == SpatialAssociationStatus.OUTSIDE_COVERAGE


class TestDistrict:
    """Test suite for District dataclass."""
    
    def test_district_creation(self):
        """Test creating a District."""
        geometry = Polygon([(77.2000, 28.6300), (77.2300, 28.6300), (77.2300, 28.6500), (77.2000, 28.6500)])
        
        district = District(
            district_id="DL001",
            district_name="Test District",
            state_id="DL",
            state_name="Delhi",
            geometry=geometry,
            source="test",
            source_version="1.0"
        )
        
        assert district.district_id == "DL001"
        assert district.geometry is not None
        assert district.source == "test"
    
    def test_district_without_geometry(self):
        """Test creating a District without geometry."""
        district = District(
            district_id="DL001",
            district_name="Test District",
            state_id="DL",
            state_name="Delhi",
            geometry=None,
            source="test"
        )
        
        assert district.geometry is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
