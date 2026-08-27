# TODO - resQ Heatwave Early Warning System

## Unit 1 Status
✅ COMPLETED - Data Source Investigation
- Primary source identified: Open-Meteo Forecast API
- Fallback source identified: IMD API
- MVP variables defined
- Canonical units established
- Data contract finalized

## Unit 2 Status
✅ COMPLETED - Weather Data Ingestion + Canonical Normalization

### Completed
- Persistent context files created (AI_CONTEXT.md, TODO.md, README.md, DATA_CONTRACT.md)
- Project structure set up (FastAPI, SQLite, Pydantic models)
- Open-Meteo client implemented with retry logic
- Raw response parsing and canonical normalization implemented
- Data persistence layer implemented (SQLite with weather_records and raw_weather_responses tables)
- Ingestion pipeline tested successfully with Delhi coordinates (28.6139, 77.2090)
- 16 focused unit tests created and passing (test_weather_parser.py)
- Persistent documentation updated with Unit 2 findings

### Verification
- Real Open-Meteo API request successful
- 120 hourly forecast records retrieved (5 days)
- All MVP fields present and correctly normalized
- Units: °C, %, m/s, W/m² confirmed
- UTC ISO-8601 timestamps confirmed
- Requested vs returned coordinates preserved
- No fake data for missing fields

## Unit 3 Status
✅ COMPLETED - Data Normalization + Validation

### Completed
- Validation layer implemented (validation.py with WeatherValidator class)
- Validation status enumeration: VALID, INVALID, INCOMPLETE
- Physical reasonable ranges established (allowing extreme conditions)
- Database schema enhanced with validation_status, validation_errors, data_type columns
- Current vs forecast data classification implemented
- Duplicate detection/prevention added
- 25 validation unit tests created and passing (test_validation.py)
- Ingestion pipeline integrated with validation
- Unit 2 functionality verified to remain working

### Validation Rules
- Temperature: -80°C to 70°C (allows extreme heat)
- Humidity: 0-100%
- Wind speed: 0-150 m/s (allows extreme winds)
- Pressure: 500-1100 hPa
- Precipitation: 0-1000 mm
- Radiation: 0-1400 W/m²
- Coordinates: latitude -90 to 90, longitude -180 to 180
- Timestamps: timezone-aware UTC required
- No fake data replacement for missing values
- Missing fields create warnings, invalid values create errors

### Data Quality Decisions
- Preserve missingness (no automatic imputation)
- Distinguish VALID, INVALID, INCOMPLETE states
- Track validation errors for debugging
- No rejection of extreme weather within physical ranges
- Unit 2 normalization already correct (no additional conversions needed)

## Unit 4 Status
✅ COMPLETED - Spatial Foundation + Point-to-District Association

### Completed
- Spatial foundation implemented (spatial.py with SpatialRegistry, District, SpatialAssociation)
- Point-to-district association using Shapely for spatial operations
- WGS84 coordinate system (EPSG:4326) for all spatial operations
- Database schema enhanced with district_id, district_name, state_id, state_name, spatial_association_status, spatial_association_detail columns
- Requested vs model coordinates preserved in spatial operations
- Edge case handling (invalid coordinates, boundary points, outside coverage)
- 20 spatial unit tests created and passing (test_spatial.py)
- Ingestion pipeline integrated with spatial association (optional enable_spatial parameter)
- Unit 2/3 functionality verified to remain working

### Spatial Methodology
- Use model coordinates (returned_latitude/longitude) for spatial association
- Shapely contains() for strict containment
- Shapely touches()/intersects() for boundary case detection
- Deterministic behavior for boundary points
- No random assignment for outside coverage points

### Administrative Boundary Sources Identified
- GADM v4.1 (CC BY 4.0) - 676 districts, 36 states/UTs
- India_Official_Boundaries_2019 (GitHub) - 735 districts, 37 states/UTs
- india-geodata (DataMeet) - Openly licensed, multiple formats
- Current implementation: Test registry with simplified Delhi polygons
- Production path: Load actual shapefile/GeoJSON from selected source

### Grid Scalability
- Architecture designed for future grid support
- SpatialRegistry can handle any spatial unit (point, grid cell, district, state)
- Geometry stored separately from weather records
- No hard-coded assumptions about spatial unit type

## Future Units

### Unit 5 - Thermal Engine
- Heat Index calculation
- WBGT (Wet Bulb Globe Temperature)
- UTCI (Universal Thermal Climate Index)
- MRT (Mean Radiant Temperature)
- Thermal stress scoring

### Unit 6 - Risk Engine
- Vulnerability assessment
- Exposure analysis
- Risk score computation
- Alert threshold determination

### Unit 7 - GIS Visualization
- Map rendering capabilities
- District-level risk visualization
- Interactive dashboard

## Known Issues
None identified yet

## Technical Debt
None identified yet
