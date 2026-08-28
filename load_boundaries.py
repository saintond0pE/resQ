"""
Script to load and validate Indian district boundaries from GeoJSON.
Run this to initialize the production spatial registry with real district geometry.
"""
import json
from shapely.geometry import Polygon, MultiPolygon, shape
from pathlib import Path
from spatial import SpatialRegistry, District, get_spatial_registry
import sys


def load_india_districts(geojson_path: str = "data/india_districts.geojson") -> SpatialRegistry:
    """
    Load Indian district boundaries from GeoJSON file.
    
    Args:
        geojson_path: Path to the GeoJSON file
    
    Returns:
        SpatialRegistry with loaded districts
    """
    print(f"Loading district boundaries from {geojson_path}...")
    
    # Read GeoJSON
    with open(geojson_path, 'r', encoding='utf-8') as f:
        geojson_data = json.load(f)
    
    features = geojson_data.get('features', [])
    print(f"Loaded {len(features)} features from GeoJSON")
    
    # Inspect first feature properties
    if features:
        print(f"Available properties: {list(features[0].get('properties', {}).keys())}")
    
    # Check for required properties
    required_props = ['district', 'st_nm']
    if features:
        props = features[0].get('properties', {})
        missing_props = [prop for prop in required_props if prop not in props]
        if missing_props:
            print(f"ERROR: Missing required properties: {missing_props}")
            sys.exit(1)
    
    # Create registry
    registry = get_spatial_registry()
    
    # Clear existing districts
    registry._districts.clear()
    registry._districts_by_name.clear()
    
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
                print(f"WARNING: Skipping feature at index {idx} - missing district or state name")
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
                print(f"WARNING: Skipping {district_name} - no geometry")
                skipped_count += 1
                continue
            
            geom = shape(geom_data)
            
            # Validate geometry
            if geom is None or geom.is_empty:
                print(f"WARNING: Skipping {district_name} - empty geometry")
                skipped_count += 1
                continue
            
            if not geom.is_valid:
                print(f"WARNING: Invalid geometry for {district_name}, attempting buffer(0) repair...")
                geom = geom.buffer(0)
                if not geom.is_valid:
                    print(f"ERROR: Could not repair geometry for {district_name}")
                    skipped_count += 1
                    continue
            
            # Convert to Polygon if MultiPolygon
            if isinstance(geom, MultiPolygon):
                # Use the largest polygon for simplicity
                geom = max(geom.geoms, key=lambda g: g.area)
            
            # Create district
            district = District(
                district_id=district_id,
                district_name=district_name,
                state_id=state_code if state_code else state_name[:2].upper(),
                state_name=state_name,
                geometry=geom,
                source="india-maps-data",
                source_version=year if year else "2011_c"
            )
            
            registry.register_district(district)
            loaded_count += 1
            
        except Exception as e:
            print(f"ERROR: Failed to load district at index {idx}: {e}")
            skipped_count += 1
    
    # Set source metadata
    registry.set_boundary_source("india-maps-data (udit-001)", "2011_c")
    
    # Print summary
    print(f"\n=== Load Summary ===")
    print(f"Total features in GeoJSON: {len(features)}")
    print(f"Successfully loaded: {loaded_count}")
    print(f"Skipped: {skipped_count}")
    
    info = registry.get_registry_info()
    print(f"Registry districts: {info['district_count']}")
    print(f"Registry states: {info['state_count']}")
    
    # Print sample districts
    print(f"\n=== Sample Districts ===")
    sample_states = registry.get_all_states()[:3]
    for state in sample_states:
        districts = registry.get_districts_in_state(state['state_id'])[:2]
        for district in districts:
            print(f"  {state['state_name']}: {district.district_name} ({district.district_id})")
    
    return registry


if __name__ == "__main__":
    registry = load_india_districts()
    
    # Test point association
    print(f"\n=== Test Point Association ===")
    
    # Test major Indian cities
    test_points = [
        (28.6139, 77.2090, "Delhi (approximate)"),
        (19.0760, 72.8777, "Mumbai"),
        (12.9716, 77.5946, "Bangalore"),
        (28.7041, 77.1025, "Delhi NCR"),
        (22.5726, 88.3639, "Kolkata"),
        (13.0827, 80.2707, "Chennai"),
    ]
    
    for lat, lon, desc in test_points:
        assoc = registry.find_district_for_point(lat, lon)
        print(f"{desc} ({lat}, {lon}): {assoc.status.value}")
        if assoc.status.value == "assigned":
            print(f"  → {assoc.district_name}, {assoc.state_name}")
        elif assoc.status_detail:
            print(f"  → {assoc.status_detail}")
