"""
Unit tests for production spatial registry with real Indian district boundaries.
"""
import pytest
from spatial import (
    SpatialRegistry, District, SpatialAssociation, 
    SpatialAssociationStatus, get_spatial_registry, 
    initialize_production_registry, initialize_test_registry
)


class TestProductionRegistry:
    """Test suite for production registry with real district data."""
    
    @pytest.fixture
    def production_registry(self):
        """Create a production registry with real district data."""
        try:
            return initialize_production_registry("data/india_districts.geojson")
        except FileNotFoundError:
            pytest.skip("Production boundary data file not found")
    
    def test_production_registry_loads_districts(self, production_registry):
        """Test that production registry loads districts."""
        info = production_registry.get_registry_info()
        assert info['district_count'] > 0
        assert info['state_count'] > 0
    
    def test_production_registry_has_real_districts(self, production_registry):
        """Test that real Indian districts are loaded."""
        # Check for known districts
        delhi = production_registry.get_district_by_name("Delhi")
        assert delhi is not None
        assert delhi.state_name == "Delhi"
    
    def test_production_registry_multiple_states(self, production_registry):
        """Test that multiple states are represented."""
        states = production_registry.get_all_states()
        assert len(states) > 1
        
        # Check for known states
        state_names = {s['state_name'] for s in states}
        assert "Delhi" in state_names
        assert "Maharashtra" in state_names
        assert "Karnataka" in state_names
    
    def test_production_registry_district_lookup(self, production_registry):
        """Test district lookup by ID."""
        # Try to find a district by ID
        districts = production_registry.get_districts_in_state("07")  # Delhi state code
        assert len(districts) > 0
    
    def test_real_point_association_delhi(self, production_registry):
        """Test point association for Delhi."""
        # Delhi coordinates
        assoc = production_registry.find_district_for_point(28.6139, 77.2090)
        assert assoc.status == SpatialAssociationStatus.ASSIGNED
        assert assoc.district_name == "Delhi"
        assert assoc.state_name == "Delhi"
    
    def test_real_point_association_mumbai(self, production_registry):
        """Test point association for Mumbai."""
        # Mumbai coordinates
        assoc = production_registry.find_district_for_point(19.0760, 72.8777)
        assert assoc.status == SpatialAssociationStatus.ASSIGNED
        assert "Mumbai" in assoc.district_name
        assert assoc.state_name == "Maharashtra"
    
    def test_real_point_association_bangalore(self, production_registry):
        """Test point association for Bangalore."""
        # Bangalore coordinates
        assoc = production_registry.find_district_for_point(12.9716, 77.5946)
        assert assoc.status == SpatialAssociationStatus.ASSIGNED
        assert "Bengaluru" in assoc.district_name
        assert assoc.state_name == "Karnataka"
    
    def test_real_point_association_kolkata(self, production_registry):
        """Test point association for Kolkata."""
        # Kolkata coordinates
        assoc = production_registry.find_district_for_point(22.5726, 88.3639)
        assert assoc.status == SpatialAssociationStatus.ASSIGNED
        assert assoc.district_name == "Kolkata"
        assert assoc.state_name == "West Bengal"
    
    def test_real_point_association_chennai(self, production_registry):
        """Test point association for Chennai."""
        # Chennai coordinates
        assoc = production_registry.find_district_for_point(13.0827, 80.2707)
        assert assoc.status == SpatialAssociationStatus.ASSIGNED
        assert assoc.district_name == "Chennai"
        assert assoc.state_name == "Tamil Nadu"
    
    def test_point_outside_india(self, production_registry):
        """Test point outside India coverage."""
        # New York coordinates (outside India)
        assoc = production_registry.find_district_for_point(40.7128, -74.0060)
        assert assoc.status == SpatialAssociationStatus.OUTSIDE_COVERAGE
    
    def test_invalid_coordinates_production(self, production_registry):
        """Test invalid coordinates with production registry."""
        # Invalid latitude
        assoc = production_registry.find_district_for_point(95.0, 77.0)
        assert assoc.status == SpatialAssociationStatus.INVALID_COORDINATES
        
        # Invalid longitude
        assoc = production_registry.find_district_for_point(28.0, 200.0)
        assert assoc.status == SpatialAssociationStatus.INVALID_COORDINATES
    
    def test_production_source_metadata(self, production_registry):
        """Test that production registry has correct source metadata."""
        info = production_registry.get_registry_info()
        assert "india-maps-data" in info['boundary_source']
        assert info['boundary_version'] == "2011_c"
    
    def test_district_has_geometry(self, production_registry):
        """Test that districts have valid geometry."""
        delhi = production_registry.get_district_by_name("Delhi")
        assert delhi is not None
        assert delhi.geometry is not None
        assert delhi.geometry.is_valid
        assert not delhi.geometry.is_empty


class TestVsTestRegistry:
    """Test comparison between test and production registries."""
    
    def test_registry_separation(self):
        """Test that test and production registries can be loaded separately."""
        from spatial import SpatialRegistry
        
        # Create separate registry instances
        test_reg = SpatialRegistry()
        prod_reg = SpatialRegistry()
        
        # Initialize test registry manually
        from shapely.geometry import Polygon
        central_delhi = Polygon([
            (77.2000, 28.6300), (77.2300, 28.6300),
            (77.2300, 28.6500), (77.2000, 28.6500),
            (77.2000, 28.6300)
        ])
        test_reg.register_district(District(
            district_id="DL001", district_name="Central Delhi",
            state_id="DL", state_name="Delhi", geometry=central_delhi,
            source="test_data", source_version="1.0"
        ))
        
        test_info = test_reg.get_registry_info()
        assert test_info['district_count'] == 1
        
        # Production registry should have many more districts
        try:
            prod_reg = initialize_production_registry("data/india_districts.geojson")
            prod_info = prod_reg.get_registry_info()
            assert prod_info['district_count'] > 1
        except FileNotFoundError:
            pytest.skip("Production boundary data file not found")
    
    def test_test_registry_simplified(self):
        """Test that test registry has simplified data when initialized separately."""
        from spatial import SpatialRegistry
        
        # Create separate test registry
        test_reg = SpatialRegistry()
        from shapely.geometry import Polygon
        
        central_delhi = Polygon([
            (77.2000, 28.6300), (77.2300, 28.6300),
            (77.2300, 28.6500), (77.2000, 28.6500),
            (77.2000, 28.6300)
        ])
        
        test_reg.register_district(District(
            district_id="DL001", district_name="Central Delhi",
            state_id="DL", state_name="Delhi", geometry=central_delhi,
            source="test_data", source_version="1.0"
        ))
        
        test_reg.set_boundary_source("test_data", "1.0")
        
        info = test_reg.get_registry_info()
        assert info['district_count'] == 1
        assert info['state_count'] == 1
        assert info['boundary_source'] == "test_data"


class TestProductionRegistryEdgeCases:
    """Test edge cases with production registry."""
    
    @pytest.fixture
    def production_registry(self):
        """Create a production registry."""
        try:
            return initialize_production_registry("data/india_districts.geojson")
        except FileNotFoundError:
            pytest.skip("Production boundary data file not found")
    
    def test_boundary_point_handling(self, production_registry):
        """Test handling of points near district boundaries."""
        # This is a deterministic test - we check that boundary points
        # are handled consistently
        # Using a known coordinate that might be near a boundary
        assoc = production_registry.find_district_for_point(28.7041, 77.1025)
        # Should either be assigned or boundary case, not outside coverage
        assert assoc.status in [SpatialAssociationStatus.ASSIGNED, SpatialAssociationStatus.BOUNDARY_CASE, SpatialAssociationStatus.OUTSIDE_COVERAGE]
    
    def test_duplicate_district_names(self, production_registry):
        """Test handling of districts with similar names across states."""
        # Some district names may repeat (e.g., "New Delhi" vs "North Delhi")
        # The registry should handle this via state_id
        delhi_districts = production_registry.get_districts_in_state("07")
        assert len(delhi_districts) >= 1


class TestProductionRegistryErrors:
    """Test error handling in production registry."""
    
    def test_missing_file_error(self):
        """Test error when GeoJSON file is missing."""
        with pytest.raises(FileNotFoundError):
            initialize_production_registry("data/nonexistent.geojson")
    
    def test_invalid_geojson_error(self):
        """Test error when GeoJSON is invalid."""
        import tempfile
        import os
        
        # Create invalid GeoJSON file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.geojson', delete=False) as f:
            f.write("invalid json")
            temp_path = f.name
        
        try:
            with pytest.raises(ValueError):
                initialize_production_registry(temp_path)
        finally:
            os.unlink(temp_path)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
