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

## Unit 5 Status
✅ COMPLETED - Real Indian District Geography

### Completed
- Real Indian district boundary source selected (india-maps-data by udit-001)
- GeoJSON boundary data downloaded and stored locally (data/india_districts.geojson)
- 721 districts across 36 states/UTs loaded from Census 2011 administrative boundaries
- Geometry validation implemented (empty, invalid geometries handled)
- CRS verified (WGS84/EPSG:4326, no transformation needed)
- District identity preservation (state_code, district_code, names)
- Production registry initialization function added (initialize_production_registry)
- Production vs test geometry distinction implemented
- Ingestion pipeline updated with use_production_boundaries parameter
- 19 production spatial unit tests created and passing (test_production_spatial.py)
- Real point-to-district association verified for major Indian cities (Delhi, Mumbai, Bangalore, Kolkata, Chennai)
- Unit 2/3/4 functionality verified to remain working

### Boundary Source
- **Source:** india-maps-data by udit-001 (GitHub)
- **Format:** GeoJSON with WGS84 coordinates
- **Coverage:** 721 districts, 36 states/UTs
- **Version:** Census 2011 administrative boundaries
- **License:** Open data (attribution required)
- **Location:** data/india_districts.geojson (local file)

### Geometry Handling
- GeoJSON validation on load (required properties: district, st_nm)
- Invalid geometry repair with buffer(0)
- MultiPolygon handling (largest polygon selected)
- 726 districts loaded from 760 features (34 skipped due to missing properties)

### Production vs Test
- Test registry: initialize_test_registry() - simplified Delhi polygons
- Production registry: initialize_production_registry() - real Indian boundaries
- Ingestion flag: use_production_boundaries parameter
- No silent fallback: production mode fails clearly if file missing

### Verified Point Associations
- Delhi (28.6139, 77.2090) → Delhi district, Delhi state
- Mumbai (19.0760, 72.8777) → Mumbai district, Maharashtra state
- Bangalore (12.9716, 77.5946) → Bengaluru Urban district, Karnataka state
- Kolkata (22.5726, 88.3639) → Kolkata district, West Bengal state
- Chennai (13.0827, 80.2707) → Chennai district, Tamil Nadu state

### Important Limitations
- Census 2011 boundaries may not reflect recent administrative changes
- MultiPolygon simplified to largest polygon only
- No sub-district data available
- 34 features skipped due to missing properties
- Static boundary data (requires manual update for changes)

## Unit 6 Status
✅ COMPLETED - Thermal Stress Engine

### Completed
- Implemented `thermal.py` with `ThermalStressEngine`, `HeatIndexCalculator`, `WBGTCalculator`, `UTCICalculator`, and `MRTCalculator`
- Integrated `ThermalStressEngine` into `WeatherIngestionPipeline` (`enable_thermal` flag)
- Extended SQLite database schema (`WeatherRecordDB`) to persist thermal calculation results and provenance
- Defined input provenance taxonomy: `OBSERVED`, `MODEL_DERIVED`, `CALCULATED`, `ESTIMATED`, `UNAVAILABLE`
- Defined calculation status taxonomy: `CALCULATED`, `ESTIMATED`, `UNAVAILABLE`
- Created product-level unified classification (`LOW`, `MODERATE`, `HIGH`, `VERY_HIGH`, `EXTREME`)
- 18 comprehensive unit tests created and passing in `test_thermal.py`
- All 100 tests passing cleanly across the entire repository test suite

### Known Limitations
- Open-Meteo current data is model-derived, so globe temperature ($T_g$) and Mean Radiant Temperature ($MRT$) are estimated via solar radiation heat balance models rather than direct physical sphere thermometer sensors.
- UTCI is valid within $-50^\circ\text{C} \le T_a \le +50^\circ\text{C}$ and $-30^\circ\text{C} \le MRT - T_a \le +70^\circ\text{C}$. Out-of-bounds inputs return status `UNAVAILABLE`.

## Unit 7 Status
✅ COMPLETED - Human Heat-Risk Engine

### Completed
- Implemented `risk.py` with `HumanRiskEngine`, `HazardCalculator`, `ExposureCalculator`, `VulnerabilityCalculator`, and `PersistenceCalculator`
- Implemented `district_profiles.py` providing demographic, occupational, and socioeconomic profiles with hierarchical fallback
- Integrated risk evaluation into `WeatherIngestionPipeline` (`enable_risk=True` parameter)
- Extended SQLite database schema (`WeatherRecordDB`) with risk scores, priority levels, drivers, and sub-score breakdowns
- Implemented database auto-migration logic in `init_db()`
- Implemented transparent, monotonic mathematical risk formulation ($R = H \times (0.40 + 0.60 \times (0.50 E + 0.50 V)) \times P$)
- 12 comprehensive unit tests created and passing in `test_risk.py`
- All 112 tests passing cleanly across the entire repository test suite

### Known Limitations
- District demographic and vulnerability profiles are based on Census 2011 administrative baselines and representative calibrations. Future units can ingest real-time dynamic micro-census or mobile population mobility layers.
- Adaptive capacity infrastructure (cooling shelters, hospital beds) is supported as an extensible parameter but defaults gracefully when municipal data is unavailable.

## Future Units

### Unit 8 - Explainability & Decision Support / Action Recommendations
- Automated natural-language explainability synthesis from risk drivers
- Sector-specific action recommendations (Citizens, Health authorities, Municipal corporations, Labor departments)
- Dynamic alert thresholds

### Unit 9 - GIS Visualization & Dashboard
- Map rendering capabilities
- District-level choropleth risk visualization
- Interactive temporal forecast slider & heatwave timeline

## Known Issues
None identified yet

## Technical Debt
None identified yet
