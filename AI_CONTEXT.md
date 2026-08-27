# AI Context - resQ Heatwave Early Warning System

## Project Overview
**Project:** SIH26083 - Heatwave Early Warning System
**Repository:** https://github.com/saintond0pE/resQ
**Purpose:** Early warning system for heatwave risk assessment in India

## Unit 0 Context - Project Vision

### Core Problem Statement
Move beyond "What will the weather be?" toward:
- "What will this weather do to people?"
- "Where will human thermal risk be highest?"
- "Who is most exposed or vulnerable?"
- "When will the risk peak?"
- "What should citizens/authorities do?"

This is a decision-support and early-warning system, NOT merely a weather dashboard.

### Core Value Spine
WEATHER DATA → WEATHER PROCESSING → THERMAL STRESS → EXPOSURE → VULNERABILITY → HUMAN HEAT RISK → FORECAST → EXPLAINABILITY → GEOSPATIAL VISUALIZATION → ACTION RECOMMENDATION → ALERTS

Value proposition: PREDICT → UNDERSTAND → PRIORITIZE → ACT

### Data-First Development Principle
Follow: DATA → COMPUTATION → VERIFIED OUTPUT → UI
NOT: UI → invented numbers → backend redesigned later

### Geographic Model
Coordinate-first hierarchy: INDIA → STATE → DISTRICT → BLOCK/LOCAL → GRID CELL
Weather coordinates must be spatially associated with appropriate geographic units.
Map boundaries are separate from meteorological data.

### Thermal Calculation Requirements
Raw temperature alone is NOT the primary output. Must calculate:
- Heat Index
- WBGT (Wet Bulb Globe Temperature)
- UTCI (Universal Thermal Climate Index)
- Apparent temperature
- Other scientifically defensible thermal measures

Each calculation must specify: INPUTS → METHOD → OUTPUT → UNIT → VALID RANGE → INTERPRETATION → LIMITATIONS

### Human Risk Model
THERMAL HAZARD + EXPOSURE + VULNERABILITY + DURATION + HISTORICAL CONTEXT → HUMAN HEAT-RISK SCORE

Do not invent scientifically unsupported weights merely to produce attractive numbers.

### Two Primary Users
**Citizen:** Personal/local heat risk, dangerous time windows, explanation, preventive guidance
**Authority:** State/district overview, risk map, priority areas, vulnerability, expected peak, intervention recommendations

### Implementation Principles
Prefer: INSPECT → REUSE → EXTEND → VERIFY → FIX → POLISH over REWRITE
Do not introduce new architecture unless justified by specific requirement.
Do not install unnecessary dependencies.
Do not refactor unrelated systems.

### Vertical-Slice Principle
Prove core workflow early: SELECT REGION → RETRIEVE REAL WEATHER → ASSOCIATE WITH GEOGRAPHY → CALCULATE THERMAL STRESS → CALCULATE RISK → DISPLAY RESULT

### Open-Source/Free-First Principle
Strongly prefer free, open-source, open-data, or freely accessible sources for data, libraries, geospatial tooling, backend/frontend tooling, AI tooling.

### Forecasting Window
Target: TODAY → +1 DAY → +2 DAYS → +3 DAYS → +4 DAYS → +5 DAYS
Identify expected peak risk, duration, rapidly worsening conditions, spatial changes, priority areas.

### Explainability
Risk score alone is insufficient. Must explain WHY area is high risk (high temperature, high humidity, low wind, high radiation, prolonged exposure, high vulnerable-population concentration).

## Unit 1 Findings (Data Source Investigation)

### Primary Weather Source
**Open-Meteo Forecast API**
- Free, no API key required
- Global coverage including India
- Hourly and daily forecasts
- Model-based current and forecast data
- Rate limits: ~1000 requests/day, ~60 requests/minute

### Primary Fallback
**IMD API** (India Meteorological Department)
- Where accessible
- Not implemented in Unit 2

### MVP Raw Weather Variables
**Required:**
- temperature_2m
- relative_humidity_2m
- wind_speed_10m
- shortwave_radiation
- forecast_valid_at
- retrieved_at
- latitude
- longitude

**Should Have:**
- dew_point_2m
- wind_direction_10m
- wind_gusts_10m
- direct_radiation
- diffuse_radiation
- pressure_msl / surface_pressure
- cloud_cover
- precipitation
- daily temperature maximum
- daily temperature minimum

### Canonical Internal Units
- Temperature → °C
- Relative humidity → %
- Wind speed → m/s
- Pressure → hPa
- Precipitation → mm
- Radiation → W/m²

### Time Handling
- Store timestamps as UTC ISO-8601
- Do NOT store IST as canonical database timestamp
- Distinguish forecast_valid_at from retrieved_at

### Space Handling
- WGS84 latitude/longitude
- Requested coordinate vs returned model-grid location must remain distinguishable
- District assignment handled later by geographic foundation

### Important Constraints
- Open-Meteo current data is model-based, NOT station observation
- Forecast valid time must be distinguished from retrieval time
- Do NOT invent forecast_generated_at unless real source field provides it

## Unit 2 Implementation Decisions

### Architecture
- Python-based backend (FastAPI)
- SQLite database for initial persistence (synchronous)
- Modular structure: client, parser, models, persistence
- Hourly forecast records preserved as time-series
- Pydantic models for data validation

### Open-Meteo Implementation
- Official forecast API endpoint: https://api.open-meteo.com/v1/forecast
- Request wind speed in m/s explicitly (wind_speed_unit=ms)
- Support hourly variables, current data, daily Tmax/Tmin
- 3-5 day forecast horizon (configurable via forecast_hours parameter)
- Coordinates as parameters (not hard-coded)
- Retry logic with exponential backoff (max 3 retries)
- Rate limit respect with small delays between batch requests

### Canonical Weather Schema
- Location: latitude, longitude, source_location_id
- Time: forecast_valid_at, retrieved_at (both UTC ISO-8601)
- Weather: temperature, relative_humidity, wind_speed, shortwave_radiation
- Optional: dew_point, wind_direction, wind_gust, direct_radiation, diffuse_radiation, pressure, cloud_cover, precipitation, daily_max_temperature, daily_min_temperature
- Metadata: source, model info, requested coordinates, returned coordinates

### Requested vs Returned Location
- Preserve both requested_latitude/longitude and returned_latitude/longitude
- Open-Meteo returns actual model-grid coordinates which may differ from requested
- Example: Requested (28.6139, 77.2090) → Returned (28.576448, 77.18678)
- Critical for accurate spatial representation

### Error Handling
- HTTP failure, timeout, malformed response
- Missing expected field, empty response
- Invalid coordinate, API error response
- Partial weather data, unexpected units/format
- No silent fake data replacement
- Empty MVP field arrays → validation error
- Missing optional variable → preserve record as None
- Retry logic for transient failures

### Testing Strategy
- 16 focused unit tests for parser validation
- MVP variable mapping verification
- Unit normalization (°C, %, m/s, W/m²)
- Timestamp correctness (UTC ISO-8601)
- Requested vs returned coordinates distinction
- Missing/invalid data handling
- Live API testing successful with Delhi coordinates
- Fixtures/mocked responses for deterministic tests

### Database Schema
- weather_records table: canonical weather data
- raw_weather_responses table: raw API responses for debugging
- Indexed on: latitude, longitude, forecast_valid_at, retrieved_at, source
- JSON field for raw response storage

## Unit 3 Implementation Decisions

### Validation Layer
- Created `validation.py` with WeatherValidator class
- Validation status enumeration: VALID, INVALID, INCOMPLETE
- Physical reasonable ranges allowing extreme conditions:
  - Temperature: -80°C to 70°C (allows extreme heat/cold)
  - Humidity: 0-100%
  - Wind speed: 0-150 m/s (allows extreme winds)
  - Pressure: 500-1100 hPa
  - Precipitation: 0-1000 mm
  - Radiation: 0-1400 W/m²
- No fake data replacement for missing values
- Missing required fields create warnings, not errors
- Invalid values (negative, out of range, wrong type) create errors

### Database Schema Enhancements
- Added `validation_status` column (indexed)
- Added `validation_errors` column (Text)
- Added `data_type` column (indexed) - distinguishes current vs forecast
- Raw responses preserved in separate table
- Source provenance maintained (source, requested/returned coordinates)

### Current vs Forecast Classification
- Data type classification based on timestamp proximity
- Within 1 hour of current time = CURRENT
- Beyond 1 hour = FORECAST
- Enables downstream queries for current conditions vs forecasts

### Duplicate Detection
- Duplicate check based on: latitude, longitude, forecast_valid_at, source
- Prevents duplicate records on re-ingestion
- Configurable skip_duplicates parameter
- Preserves legitimate records from different forecast runs

### Validation Tests
- 25 unit tests created in `test_validation.py`
- All tests passing
- Coverage includes:
  - Valid record validation
  - Invalid coordinates, temperature, humidity, wind, pressure, precipitation, radiation
  - Missing field handling
  - Non-numeric value detection
  - Timezone-aware timestamp validation
  - UTC timestamp validation
  - Extreme value allowance (within range)
  - Multiple error accumulation
  - Current vs forecast classification
  - Near-future classification
  - Historical data classification

### Data Quality Decisions
- Preserve missingness (no automatic imputation)
- Distinguish VALID, INVALID, INCOMPLETE states
- Track validation errors for debugging
- No rejection of extreme weather conditions (within physical ranges)
- Unit 2 normalization already correct (no additional conversions needed)

## Important Constraints for Future Units

### Unit 4 (Thermal Engine)
- Depends on validated canonical weather data from Unit 3
- Will calculate: Heat Index, WBGT, UTCI, MRT, thermal stress score
- NOT implemented in Unit 3

### Unit 5 (Risk Engine)
- Depends on thermal calculations
- Will compute vulnerability, exposure, risk scores
- NOT implemented in Unit 3

### Unit 6 (GIS Foundation)
- Will establish geographic foundation
- Will handle district assignment
- Will implement spatial processing
- NOT implemented in Unit 3

## Unit 4 Implementation Decisions

### Spatial Foundation Architecture
- Created `spatial.py` with SpatialRegistry, District, SpatialAssociation classes
- Point-to-district association using Shapely for spatial operations
- WGS84 coordinate system (EPSG:4326) for all spatial operations
- Global singleton registry pattern for boundary data management

### Administrative Boundary Source
- **Selected source:** Shapely library for spatial operations (geometry processing)
- **Future boundary data:** Multiple credible sources identified for production:
  - GADM v4.1 (CC BY 4.0) - 676 districts, 36 states/UTs
  - India_Official_Boundaries_2019 (GitHub) - 735 districts, 37 states/UTs
  - india-geodata (DataMeet) - Openly licensed, multiple formats
- **Current implementation:** Test registry with simplified Delhi district polygons for testing
- **Production path:** Load actual shapefile/GeoJSON from selected source

### Spatial Data Model
- **District:** district_id, district_name, state_id, state_name, geometry (Polygon), source, source_version
- **SpatialAssociation:** district_id, district_name, state_id, state_name, status, status_detail
- **SpatialAssociationStatus:** ASSIGNED, UNASSIGNED, OUTSIDE_COVERAGE, INVALID_COORDINATES, BOUNDARY_CASE

### Point-to-District Methodology
- Use Shapely `contains()` for strict containment
- Use `touches()` and `intersects()` for boundary case detection
- Deterministic behavior: boundary points assigned to touching district
- Outside coverage points marked as OUTSIDE_COVERAGE (not randomly assigned)

### Requested vs Model Coordinate Handling
- **Spatial association uses model coordinates** (returned_latitude/longitude)
- These represent actual weather data location from model grid
- Requested coordinates preserved separately for provenance
- Example: Requested (28.6139, 77.2090) → Model (28.576448, 77.18678) → District assignment uses model coordinates

### Edge Case Handling
- **Invalid coordinates:** Latitude/longitude out of range → INVALID_COORDINATES status
- **Boundary points:** Points on district edge → BOUNDARY_CASE status with detail
- **Outside coverage:** Point not in any registered district → OUTSIDE_COVERAGE status
- **No districts registered:** UNASSIGNED status with explanatory detail
- **No random assignment:** Failed associations remain explicit and traceable

### Database Schema Enhancements
- Added `district_id` column (indexed)
- Added `district_name` column
- Added `state_id` column (indexed)
- Added `state_name` column
- Added `spatial_association_status` column (indexed)
- Added `spatial_association_detail` column (Text)
- All spatial fields nullable (spatial association optional)

### Spatial Integration with Ingestion
- Ingestion pipeline accepts `enable_spatial` parameter
- When enabled, performs point-to-district association for each weather record
- Uses model coordinates (returned_latitude/longitude) for spatial operations
- Spatial information stored alongside weather data
- Backward compatible: spatial disabled by default

### Grid Scalability Design
- Architecture designed for future grid support
- SpatialRegistry can handle any spatial unit (point, grid cell, district, state)
- Geometry stored separately from weather records
- No hard-coded assumptions about spatial unit type
- Future: add grid cells without rewriting data-processing architecture

### Important Unit 3 Flags Preserved
1. **Current/forecast classification:** Uses 1-hour timestamp heuristic (MVP, not scientifically authoritative)
2. **Duplicate detection:** Uses location + valid time + source (may need forecast-run identifier later)
3. **Open-Meteo model-grid coordinates:** Differ from requested coordinates (preserved)
4. **Model-based current data:** Not station observation data

### Dependency Decisions
- Added `shapely==2.0.2` for spatial operations
- Added `numpy<2` to resolve compatibility with Shapely
- No spatial database (PostgreSQL/PostGIS) - SQLite sufficient for current scale
- Geometry stored in memory registry, not in database (lightweight approach)

### Spatial Tests
- 20 unit tests created in `test_spatial.py`
- All tests passing
- Coverage includes:
  - District registration and lookup
  - Point-to-district association (inside, outside)
  - Invalid coordinate handling
  - Boundary case detection
  - State-level queries
  - Registry metadata
  - Test registry initialization
  - Global singleton pattern

### Frontend
- Backend/data correctness first
- Minimal UI changes only if absolutely required
- NOT implemented in Unit 2

## Repository Safety
- Preserve existing functionality
- No unnecessary framework additions
- No duplicate HTTP clients or database layers
- No unrelated code refactoring
- Use existing structure where appropriate
