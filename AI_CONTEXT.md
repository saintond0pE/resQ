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

### Current Chapter 1 Attach Points
- Chapter 1 now connects ingestion, normalization, validation, production district association, thermal stress, and human heat-risk scoring.
- Future forecasting, historical analysis, explainability, alerts, GIS visualization, and UI layers should attach to the structured Chapter 1 outputs.
- Current spatial representation remains WEATHER POINT -> DISTRICT. Do not replace this with grids until a later grid-specific unit.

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

## Unit 5 Implementation Decisions

### Real Indian District Geography
- **Boundary source selected:** india-maps-data by udit-001 (GitHub)
- **Source format:** GeoJSON with WGS84 (EPSG:4326) coordinates
- **License:** Open data (source attribution required)
- **Coverage:** 721 districts across 36 states/UTs (Census 2011 administrative boundaries)
- **Data location:** `data/india_districts.geojson` (local file, not remote dependency)
- **Source attribution:** "india-maps-data (udit-001)" with version "2011_c"

### Geometry Validation
- GeoJSON validated on load: checks for required properties (district, st_nm)
- Geometry validation: empty, invalid geometries skipped
- Invalid geometry repair: buffer(0) attempted for self-intersecting polygons
- MultiPolygon handling: largest polygon selected for simplicity
- CRS handling: Data already in WGS84 (EPSG:4326), no transformation needed
- 721 unique districts registered from 760 features: 726 features had required properties, 34 were skipped, and 5 duplicate IDs collapsed to unique registry entries.

### District Identity Preservation
- **District ID:** Combination of state_code + district_code (e.g., "15_261" for Mizoram Aizawl)
- **Fallback ID:** state_name + district_name if codes unavailable
- **State ID:** Official state code from census data (e.g., "07" for Delhi)
- **Source metadata:** district, dt_code, st_nm, st_code, year preserved
- **Canonical representation:** District dataclass with all identifiers preserved

### Production vs Test Geometry Distinction
- **Test registry:** `initialize_test_registry()` - simplified Delhi polygons for unit testing
- **Production registry:** `initialize_production_registry()` - real Indian district boundaries
- **Ingestion parameter:** `use_production_boundaries` flag in WeatherIngestionPipeline
- **No silent fallback:** Production mode fails clearly if boundary file missing
- **Separate initialization:** Test and production registries can be loaded independently
- **Global singleton:** Both use same global registry pattern but with different data

### Point-to-District Association with Real Data
- Verified real-world point associations:
  - Delhi (28.6139, 77.2090) → Delhi district, Delhi state
  - Mumbai (19.0760, 72.8777) → Mumbai district, Maharashtra state
  - Bangalore (12.9716, 77.5946) → Bengaluru Urban district, Karnataka state
  - Kolkata (22.5726, 88.3639) → Kolkata district, West Bengal state
  - Chennai (13.0827, 80.2707) → Chennai district, Tamil Nadu state
- Outside coverage handling: New York coordinates → OUTSIDE_COVERAGE status
- Invalid coordinate handling: Lat/lon out of range → INVALID_COORDINATES status

### Multi-State / India-Wide Design
- **Not state-hardcoded:** System loads all 36 states/UTs from single GeoJSON
- **State queries:** `get_districts_in_state()` supports filtering by state_id
- **State enumeration:** `get_all_states()` returns all loaded states
- **Scalable architecture:** Can load full India dataset without code changes
- **Hackathon focus:** Can filter to specific state for demo without architecture change

### Weather Point Density (Not Implemented)
- **No grid system implemented:** Unit 5 focused only on real district boundaries
- **No interpolation:** Weather points remain as-is from Open-Meteo model grid
- **No district averaging:** Each weather point independently associated with district
- **Future path:** Architecture supports adding grid cells without rewriting district logic

### Production Spatial Tests
- 19 unit tests created in `test_production_spatial.py`
- All tests passing
- Coverage includes:
  - Production registry loading and validation
  - Real district lookup and state queries
  - Real point association for major Indian cities
  - Outside India coverage detection
  - Invalid coordinate handling
  - Source metadata verification
  - Geometry validity checks
  - Production vs test registry separation
  - Error handling (missing file, invalid GeoJSON)
  - Edge cases (boundary points, duplicate names)

### Dependency Decisions
- Added `pyshp==2.3.1` for shapefile reading (initially attempted, later switched to pure JSON)
- Removed `geopandas` dependency (compatibility issues, not needed for GeoJSON)
- Using standard `json` library for GeoJSON parsing (simpler, fewer dependencies)
- Shapely for geometry operations (already present from Unit 4)
- No spatial database required (SQLite sufficient)

### Data Provenance
- **Source:** india-maps-data by udit-001 (GitHub repository)
- **Attribution:** Required in production use
- **Version:** Census 2011 administrative boundaries
- **Administrative level:** District level (lowest level in this dataset)
- **License:** Open data (verify specific license for production deployment)
- **Loading status:** Tracked via registry metadata (district_count, state_count, source, version)

### Important Limitations
- **Census 2011 boundaries:** May not reflect recent administrative changes (new districts, reorganizations)
- **Simplified MultiPolygon:** Using largest polygon only (may lose some geographic detail)
- **No sub-district data:** Dataset only includes district-level boundaries
- **34 features skipped / 5 duplicate IDs:** Some features lacked required properties, and duplicate IDs collapse to unique registry entries.
- **No real-time updates:** Boundary data is static, requires manual update for changes

### Existing Unit 2/3/4 Functionality Verified
- **Unit 2 ingestion:** Existing tests pass (async tests skipped due to missing plugin)
- **Unit 3 validation:** All 25 validation tests passing
- **Unit 4 spatial:** All 20 spatial tests passing with test geometry
- **No regression:** Production spatial addition did not break existing functionality
- **Backward compatible:** Spatial features remain optional in ingestion pipeline

## Unit 6 Implementation Decisions

### Thermal Stress Engine
- Created `thermal.py` with `ThermalStressEngine`, `ThermalIndexResult`, and `ThermalStressRecord`.
- Inputs come only from canonical normalized weather records.
- Heat Index is calculated with the NWS Rothfusz/Steadman formulation when required inputs are available and physically valid.
- WBGT is implemented as an outdoor screening estimate using Stull wet-bulb approximation plus radiation-derived globe temperature.
- MRT is calculated/estimated from air temperature and radiation inputs; when radiation is unavailable, MRT falls back to air temperature with estimated status.
- UTCI is calculated when temperature, humidity, wind, and MRT inputs are inside the accepted UTCI domains; the implementation uses `pythermalcomfort` if installed and an operational polynomial fallback otherwise.
- Missing or invalid required inputs produce unavailable index results, not fake safe values.

### Provenance Rules
- Weather values from Open-Meteo remain MODEL_DERIVED, not station observations.
- Heat Index is CALCULATED.
- WBGT is ESTIMATED because required measured globe temperature is not available.
- MRT is CALCULATED when radiation components are available and ESTIMATED when using shortwave-only or air-temperature fallback paths.
- UTCI status is CALCULATED or ESTIMATED depending on whether its MRT input is calculated or estimated, and UNAVAILABLE when inputs are missing or out of domain.
- Thermal result dictionaries preserve method, unit, classification, provenance, validity, and limitations per index.


## Unit 7 Implementation Decisions

### Human Heat-Risk Engine
- Created `risk.py` with `HumanRiskEngine` and structured risk output.
- Risk combines thermal hazard, exposure, vulnerability, and persistence into a bounded 0-100 score.
- Mathematical properties verified by tests:
  - zero hazard produces zero risk
  - increasing hazard increases risk
  - increasing exposure increases risk
  - increasing vulnerability increases risk
  - increasing persistence increases risk
- Risk output includes category, priority, drivers, component scores, persistence multiplier, and district profile provenance.

### District Profiles
- Created `district_profiles.py`.
- Current built-in district profiles are representative fallback values unless field-level `data_provenance` states otherwise; they are not official measured district statistics.
- Profiles preserve district/state identity from spatial association where available.

## Unit 8 Explainability & Decision Support
- Investigated the repository and found that the previous agent declared Unit 8 completed without actually implementing explainability and decision support.
- Created `decision.py` housing the `DecisionSupportEngine`.
- **Driver Prioritization**: Extracts environmental, exposure, vulnerability, and persistence drivers from existing data structures and prioritizes them deterministically as Primary, Secondary, or Contextual flags.
- **Confidence Assessment**: Degrades confidence to "MODERATE" if using estimated (WBGT/MRT without radiation) or missing (e.g., no UTCI) thermal inputs, or if using baseline representative demographic profiles rather than real-time data.
- **Action Recommendations**: Generates tailored operational advice for citizens, workers, local authorities, and health services that scales proportionally to the evaluated `PriorityLevel` (Normal to Emergency).
- **Alert Readiness**: Formats the explanation and priority into a distinct title, level, and summary.
- The pipeline output now structurally connects Weather -> Spatial -> Thermal -> Risk -> Decision Support.

### Chapter 1 Status
- READY FOR CHAPTER 2 with known limitations documented below.
- Current implementation is a human heat-risk / decision-support foundation, not a medical diagnostic or mortality prediction system.

### Durable Limitations
- Open-Meteo current and forecast values are model-derived, not station observations.
- Production boundaries use Census 2011 district geometry and may not reflect recent district changes.
- MultiPolygon district geometry is simplified to the largest polygon in the current loader.
- UTCI depends on valid input domains and inherits MRT calculation/estimation limitations.
- WBGT and some MRT paths are estimates, not measurements.
- District vulnerability/exposure profiles are representative fallbacks unless their field-level provenance says otherwise.

### Frontend
- Backend/data correctness first
- Minimal UI changes only if absolutely required
- NOT implemented in Chapter 1

## Chapter 2 Unit 1 — Forecast Intelligence Data Foundation

### Investigation (Open-Meteo Forecast API, live response checked)
Official endpoint: `https://api.open-meteo.com/v1/forecast`

**Available in the actual JSON response:**
- `latitude` / `longitude` — returned model-grid coordinates (may differ from requested)
- `elevation`
- `generationtime_ms` — API **server processing duration in milliseconds**, not NWP generation time
- `utc_offset_seconds`, `timezone`, `timezone_abbreviation`
- `hourly.time` — forecast **valid** timestamps (ISO-8601; typically start at 00:00 UTC of the current day)
- hourly/daily weather variable arrays
- Client-side `retrieved_at` (set by resQ at request time)

**Not available in the Forecast API response (do not invent):**
- NWP model-run ID
- forecast initialization / reference time
- forecast generation timestamp
- revision identity for a given valid time
- which stitched model run produced each hourly step

Open-Meteo documents that the Forecast API **stitches successive model runs** into a continuous series. Official run identity exists on other products (Model Updates `last_run_initialisation_time`, Single Runs API `&run=`), which this unit does **not** call.

Default client horizon remains `forecast_days = min(7, ceil(forecast_hours/24))` (MVP 120 hours → 5 calendar days). Live `forecast_days=5` returned 120 hourly steps from 00:00 UTC today through the last hour of day 4. Hours before retrieval are included; they are not dropped.

### Lineage decision: CASE B — retrieval lineage
- `forecast_lineage_type = RETRIEVAL`
- Snapshot identity: `retr:{source}:{retrieved_at_iso}:{returned_lat}:{returned_lon}`
- Retrieval lineage is **not** model-run identity
- Do not label `retrieved_at` or `generationtime_ms` as forecast generation time
- Existing `WeatherMetadata.model_info` still stores `generationtime_ms` as a string for backward compatibility; treat it as API latency metadata only

### Duplicate detection change
Previous identity: location + `forecast_valid_at` + source (collapsed later retrievals of the same valid time).
Current identity: that set plus `forecast_snapshot_id` (or `retrieved_at` if snapshot id is absent).
Same valid time from a later retrieval is a new snapshot, not a duplicate.

### Architecture
- Module: `forecast.py` (no separate analysis/alert layer)
- `ForecastSnapshot`: what the system knew from this source at this retrieval time for **one weather point**
- `ForecastSequence`: chronological valid times for that snapshot
- Sequences are keyed by weather point (returned coordinates), not by district

## Chapter 2 Unit 2 — Point-level Forecast Temporal Analysis

### Implementation
- Module: `temporal.py` with `TemporalAnalysisEngine`
- Analyzes forecast sequences over time for individual weather points
- Point-level analysis only (district aggregation belongs to later units)

### Capabilities Implemented

**Trend Analysis**
- Detects rising, falling, stable, rapidly rising, rapidly falling, or insufficient data
- Metric-specific rapid change thresholds:
  - Risk scores: 10.0 units/hour (0-100 scale)
  - Thermal indices: 2.0 °C/hour
- Uses minimum 3 chronological points for trend analysis

**Peak Detection**
- Detects peak risk, UTCI, WBGT, Heat Index, and temperature
- Correctly identifies peak forecast_valid_at timestamp
- Calculates forecast_horizon_hours as retrieval-relative (peak_valid_at - retrieved_at)
- NOT model-run horizon (no such identity available from Open-Meteo)

**Dangerous Heat Windows**
- Detects continuous periods of dangerous conditions
- Thresholds: HIGH_RISK ≥ 50.0, DANGEROUS_UTCI ≥ 32.0°C, DANGEROUS_WBGT ≥ 29.4°C
- Gap handling: 1-hour tolerance before breaking continuity
- Does not falsely bridge timestamp gaps

**Persistence Analysis**
- Classifies duration: isolated, short duration, extended, multi-day, prolonged
- Uses max consecutive dangerous hours for classification
- Short duration: < 3 hours
- Extended: 3-12 hours
- Multi-day: 12-24 hours
- Prolonged: ≥ 24 hours

**Risk Escalation**
- Detects no escalation, gradual escalation, rapid escalation, severe escalation
- SEVERE requires reaching EXTREME category within 6 hours
- RAPID: reaching VERY_HIGH or EXTREME within 12 hours
- GRADUAL: reaching HIGH/VERY_HIGH/EXTREME over longer period
- Calculates time_to_peak_hours from start to peak

**Nighttime Recovery Analysis**
- Converts UTC timestamps to IST (UTC+5:30) for local nighttime classification
- IST nighttime window: 22:00–06:00 IST = 16:30–00:30 UTC
- Classifies: adequate recovery (< 22°C), limited (22-25°C), poor (25-27°C), severe failure (≥ 27°C)
- Counts repeated hot nights by IST calendar date
- Environmental analysis only (NOT physiological sleep monitoring)

**Heat Event Detection**
- Structured events with start, peak, end, duration
- Includes escalation status, nighttime recovery, persistence category
- Only creates events when dangerous conditions exist

**Analysis Confidence**
- HIGH: ≥ 6 points, no critical issues, good metric completeness
- MODERATE: 3-5 points, or quality issues (gaps, irregular intervals)
- LOW: < 3 points, or critical issues (mixed source/location, invalid timestamps)
- INSUFFICIENT: empty sequences or no usable data

### Scientific Limitations Preserved
- Weather data is model-derived (Open-Meteo), not station observation
- No true forecast model-run identity; uses retrieval lineage
- Nighttime analysis is environmental, NOT physiological
- Forecast horizon is retrieval-relative, NOT model initialization time
- Confidence reflects data quality, NOT meteorological forecast skill

### Tests
- 62 temporal unit tests in `test_temporal.py`
- All tests passing
- Includes timezone helper tests, trend analysis, peak detection, dangerous windows, persistence, escalation, nighttime recovery, heat events, data quality, sequence confidence, scientific integrity, point-level independence, backward compatibility, integration, and edge cases

### Verification
- Full regression suite: 201 passed, 2 skipped (async ingestion tests)
- No regressions in existing Units 1-8 functionality
- Gaps are flagged; missing hours are **not** interpolated
- SQLite additive columns: `forecast_snapshot_id`, `forecast_horizon_hours`, `forecast_lineage_type`
- Existing rows kept; `migrate_schema()` ALTERs missing columns

### Horizon
`forecast_horizon_hours = (forecast_valid_at - retrieved_at)` in hours. Negative values mean valid time is before retrieval (common for Open-Meteo 00:00-today hours) and are flagged as `VALID_BEFORE_RETRIEVAL`, not deleted.

## Chapter 2 Unit 3 — District-level Forecast Aggregation

### Architecture and scope
- Module: `district_aggregation.py`, providing `DistrictAggregationEngine.aggregate()` and `DistrictForecastAssessment`.
- Input: multiple **point-level** `ForecastTemporalAssessment` records for one district. The engine rejects mixed district identities rather than merging them.
- This is an in-memory analysis interface. Current ingestion obtains individual weather locations and does not perform systematic district sampling, so it is not automatically invoked by ingestion or Chapter 1 pipelines.
- No database schema was added. Persisting district summaries would be premature while there is no operational multi-point district collection workflow.

### Sampling coverage model
- `NO_COVERAGE`: zero valid unique sampled model locations.
- `SINGLE_POINT`: one location.
- `SPARSE_MULTI_POINT`: two or three locations.
- `MULTI_POINT`: four or more locations.
- These labels describe available sampled locations only; they are never geographic coverage percentages. Duplicate coordinates are collapsed to one location for aggregation.

### Aggregation methodology
- Peak risk is retained as maximum, median representative, minimum, and spread across unique sampled locations. The maximum is the worst sampled point; the median is a representative sampled condition. Risk classes are not averaged.
- Peak timing, dangerous windows, heat events, persistence, and nighttime recovery use the point-level temporal results. Predicted event times remain `forecast_valid_at`; `retrieved_at` is kept only as retrieval lineage.
- `WIDESPREAD_DANGEROUS` requires at least two sampled locations with overlapping dangerous valid hours and at least half of valid sampled locations affected. It remains a sampled-point finding, not a complete district claim.

### Confidence and agreement
- Point agreement is deterministic: `CONSISTENT`, `MODERATE_VARIATION`, `HIGH_VARIATION`, or `INSUFFICIENT_DATA`, based on peak-risk spread, risk-class variety, and peak-time variation.
- Spatial representation confidence combines unique-location count, agreement, and point-level temporal quality. A single point is always `LOW`, never `HIGH`.
- Overall confidence preserves this constraint: high point-level temporal quality cannot compensate for sparse spatial representation.

### Scientific limitations preserved
- Weather remains MODEL_DERIVED forecast data, not station observation data.
- Retrieval snapshots are RETRIEVAL lineage, not meteorological model-run identity.
- Census 2011 district boundaries remain administrative geography.
- No interpolation, fabricated points, grid sampling, live adaptive-capacity data, or district area-coverage percentage is produced.
- Nighttime recovery uses IST environmental thermal conditions and is not physiological sleep monitoring.

## Chapter 2 Unit 4 — Historical Climatology & Anomaly Context

### Architecture and Scope
- Module: `climatology.py`, providing `ClimatologyAnalysisEngine`, `InMemoryClimatologyStore`, and structured context objects (`PointHistoricalContext`, `DistrictHistoricalContext`).
- Focus: Evaluates how unusual current/forecast conditions are relative to historical baselines without modifying `RESQ_SCORE` (0-100 universal operational score).
- Metric prioritization: Air temperature and apparent temperature prioritised; UTCI/WBGT baselines are explicitly marked `UNAVAILABLE` unless valid historical inputs exist.

### Key Calculation Rules
- **Absolute Anomaly**: `value - baseline_mean`.
- **Standardized Anomaly (Z-Score)**: `(value - mean) / std_dev` calculated ONLY when empirical `std_dev` is available.
- **Classification**: Threshold-based (`NEAR_NORMAL`, `ABOVE_NORMAL`, `STRONGLY_ABOVE_NORMAL`, `BELOW_NORMAL`, `STRONGLY_BELOW_NORMAL`, `INSUFFICIENT_DATA`). Air temperature `STRONGLY_ABOVE_NORMAL` threshold set to $\ge +4.5^\circ\text{C}$ (aligned with IMD heatwave anomaly criteria).
- **Historical Extremeness**: Separate from absolute dangerous heat. Emits `HISTORICAL_EXTREME_EXCEEDED` or `NEAR_HISTORICAL_EXTREME` only when empirical historical maximum/percentiles exist in baseline.

### District Aggregation Compatibility
- Synthesizes point-level historical contexts into `DistrictHistoricalContext`.
- Tracks `points_with_climatology` and `points_missing_climatology` explicitly.
- Computes representative median anomaly, min/max anomaly spread, point agreement, and district confidence.

## Chapter 2 Unit 5 — Forecast Verification & Uncertainty

### Architecture and Scope
- Module: `verification.py`, providing `VerificationMatcher`, `ForecastRevisionAnalyzer`, `ForecastUncertaintyEngine`, and structured context objects (`ForecastVerificationRecord`, `VerificationMetricsSummary`, `ForecastRevisionSummary`, `PointVerificationContext`, `DistrictVerificationContext`).
- Purpose: Answers "How much should we trust this forecast?" by evaluating historical verification error, forecast revision magnitude, sample count sufficiency, lead-time buckets, and spatial agreement.

### Key Calculation Rules & Principles
- **Verification vs Revision vs Disagreement**:
  - *Forecast Error*: `forecast_value - reference_value` against validated observation reference.
  - *Forecast Revision*: difference between successive retrieval snapshots for the same future valid timestamp.
  - *Spatial Disagreement*: variation across sampled weather points in a district.
- **Lead-Time Buckets**: Categorizes lead time into `0-12h`, `12-24h`, `24-48h`, `48-72h`, `72h+`.
- **Error Metrics**: Calculates signed error (bias), MAE, and RMSE. Percentage error is explicitly omitted for temperature °C to prevent mathematically misleading ratios.
- **Evidence-Based Confidence**: `HIGH`, `MODERATE`, `LOW`, `INSUFFICIENT` classification based on empirical error, revision stability, lead time, and sample size. It is **not** a calibrated probabilistic claim engine.
- **RESQ_SCORE Non-Interference**: Forecast confidence is supporting intelligence and does **not** alter `RESQ_SCORE` (0-100 universal operational score).

## Chapter 2 Unit 6 — State-Level Spatial Intelligence & Coverage Aggregation

### Architecture and Scope
- Module: `state_aggregation.py`, providing `StateAggregationEngine`, `DistrictAnalysisInput`, and `StateAggregationResult`.
- Purpose: Aggregates district-level heat-risk intelligence to the State/UT level, tracking coverage metrics, risk distribution, severity fractions, hotspot rankings, spatial patterns, temporal indicators, and confidence synthesis.
- Hierarchy: State/UT $\rightarrow$ District $\rightarrow$ Weather Point, reusing Census 2011 administrative boundaries via `SpatialRegistry`.

### Key Calculation Rules & Principles
- **State Risk vs Geographic Coverage**: State risk metrics (representative, median, max, min, spread) are computed strictly over analyzed districts. Unavailable districts are explicitly marked `UNAVAILABLE` and never treated as zero or low risk.
- **Coverage Metrics**: Total districts, analyzed districts, unavailable districts, coverage ratio, and coverage percentage represent data availability, not accuracy or forecast confidence.
- **Population Weighting**: Representative score is population-weighted only when valid positive population data is available for all analyzed districts; otherwise, falls back to unweighted district median with explicit labeling.
- **Hotspot Ranking**: Deterministic sorting (descending by `resq_score`, tie-breaking alphabetically by district name / ID).
- **RESQ_SCORE Non-Interference**: Universal operational score remains `RESQ_SCORE = 0–100` (unchanged).

## Chapter 3 Prototype Pivot — Frontend-Ready API & Deterministic Demo Mode

### Architecture & Data Contract Strategy
- **Frontend Consumes Backend Intelligence**: The frontend NEVER calculates `RESQ_SCORE` or thermal indices. All risk logic remains on the backend.
- **REST API Endpoints**:
  - `GET /api/dashboard`: State & National heatwave overview summary.
  - `GET /api/districts`: District summary list for map visualization (`RESQ_SCORE`, band, peak risk, priority).
  - `GET /api/district/{district_id}`: Detail intelligence panel (Thermal indices, temporal persistence, historical anomaly, drivers, recommendations, alert status).
  - `GET /api/district/{district_id}/forecast`: 120-hour forecast time series sequence.
  - `GET /api/alerts`: Active operational alerts list.
- **Deterministic Demo Mode**: `demo_data.py` provides realistic, fixed sample data for 5 Indian districts covering all risk bands (`LOW`, `MODERATE`, `HIGH`, `VERY_HIGH`, `EXTREME`).
- **Contract Equivalence**: Live precomputed data and demo data share the exact same Pydantic response contracts (`DistrictSummary`, `DistrictDetailResponse`, `DistrictForecastResponse`, `AlertListResponse`, `DashboardSummaryResponse`).
- **Deferred Advanced Features**: Advanced ML calibration and Adaptive Capacity & Infrastructure Intelligence are intentionally deferred to prioritize working prototype functionality for the presentation.

## Durable Limitations (must not silently disappear)
1. Open-Meteo current and forecast values are **MODEL_DERIVED**, not station observations.
2. Production boundaries use **Census 2011** district geometry and may not reflect recent district changes.
3. District vulnerability/exposure profiles are **representative fallbacks** unless field-level provenance says otherwise.
4. WBGT and some MRT paths are **ESTIMATED**, not black-globe measurements. Keep CALCULATED / ESTIMATED / MODEL_DERIVED / UNAVAILABLE distinct.
5. Current vs forecast `data_type` uses a **1-hour timestamp proximity heuristic**. It is not forecast lineage. Unit 1 retrieval snapshots are the lineage model; the heuristic remains for Chapter 1 classification only.
6. Duplicate detection now uses retrieval lineage. It still does **not** identify official NWP runs.
7. **No true grid sampling.** District and state aggregation synthesizes explicitly supplied point-level assessments; it does not estimate area coverage, interpolate missing locations, or establish complete district-wide/state-wide conditions.
8. **No live adaptive capacity** (hospitals, shelters, emergency load). Do not fabricate it.
9. `generationtime_ms` is not a model-run timestamp.
10. MultiPolygon district geometry is simplified to the largest polygon in the current loader.
11. UTCI depends on valid input domains and inherits MRT calculation/estimation limitations.
12. **Historical Context Non-Interference**: Historical climatology provides descriptive drivers and anomaly context; it does **not** automatically modify `RESQ_SCORE` in this unit.
13. **Verification Reference Requirement**: Forecast verification requires explicit reference observations (`STATION_OBSERVATION`, `VALIDATED_WEATHER_OBSERVATION`, etc.). Missing reference data yields explicit `UNAVAILABLE` verification results rather than assuming zero error.
14. **State Coverage vs Risk**: State-level aggregation only summarizes districts for which valid inputs exist. It does not solve geographic coverage or imply that unanalyzed districts are safe.

## Repository Safety
- Preserve existing functionality
- No unnecessary framework additions
- No duplicate HTTP clients or database layers
- No unrelated code refactoring
- Use existing structure where appropriate
