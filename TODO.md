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
- 721 unique districts registered from 760 features: 726 eligible, 34 skipped due to missing properties, 5 duplicate IDs collapsed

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

## Future Units

## Prompt 3 Status
✅ COMPLETED - GIS Intelligence Layer

### Completed
- MapLibre GL JS map uses the existing Census 2011 Indian district GeoJSON.
- Backend district summaries provide RESQ scores and risk bands; the frontend does not calculate risk.
- District polygons support risk colouring, neutral missing-data styling, hover details, click selection, search, and panel synchronization.
- Deterministic demo and live API responses use the same frontend contract, with visible mode status and API failure states.

### Verified Limitations
- The boundary source remains Census 2011 geography with its existing skipped features, district-name collisions, and MultiPolygon limitations.
- Boundary data is bundled from the repository, which produces a large frontend chunk.

## Unit 6 Status
✅ COMPLETED - Thermal Stress Engine

### Completed
- Thermal stress engine implemented in `thermal.py`
- Heat Index calculated with NWS Rothfusz/Steadman formulation where valid
- WBGT screening estimate implemented with explicit estimated provenance
- MRT radiation-adjusted calculation/estimate implemented with explicit status
- UTCI calculated when inputs are available and in domain, using `pythermalcomfort` when installed and operational polynomial fallback otherwise
- Missing inputs remain unavailable rather than becoming fake values
- Thermal hazard score, classification, drivers, methods, units, provenance, and limitations exposed in structured output
- Focused thermal tests created and passing (`test_thermal.py`)

## Unit 7 Status
✅ COMPLETED - Human Heat-Risk Engine

### Completed
- Human risk engine implemented in `risk.py`
- District profile fallback registry implemented in `district_profiles.py`
- Risk combines thermal hazard, exposure, vulnerability, and persistence
- Final human heat-risk score bounded to 0-100
- Category, authority priority level, component scores, drivers, and profile provenance exposed
- Built-in district fallback data clearly marked through `data_provenance`, not treated as official statistics
- Risk monotonicity and zero-hazard behavior tested (`test_risk.py`)

## Unit 8 Status
✅ COMPLETED - Explainability & Decision Support

### Completed
- Recovery Investigation: The previous agent marked Unit 8 as "Chapter 1 Integration, Consolidation, and Audit", but did not build the requested Decision Support Engine.
- Created `decision.py` with `DecisionSupportEngine`, generating explanation drivers, assessing data confidence, generating priority-based stakeholder recommendations, and structuring alert readiness.
- Integrated `DecisionSupportEngine` into `chapter1_pipeline.py`.
- Added Decision Support output columns to the SQLite `WeatherRecordDB` in `database.py`.
- Wrote deterministic tests in `test_decision.py` verifying prioritization rules, confidence downgrades for estimated/missing data, and proportionality of recommendations.
- Updated integration tests in `test_chapter1_pipeline.py`.

### Verification
- Full regression suite run (pytest)
- Result: 117 passed, 2 skipped
- Skipped tests: async ingestion tests (due to missing pytest plugin)

## Chapter 2 Unit 1 Status
✅ COMPLETED - Forecast Intelligence Data Foundation

### Completed
- Inspected Open-Meteo Forecast API response: no model-run / initialization / generation identity
- `generationtime_ms` documented as API processing duration, not forecast generation time
- Retrieval-lineage snapshot model implemented in `forecast.py` (`ForecastSnapshot`, `ForecastSequence`)
- Forecast valid time kept distinct from retrieval time; horizon hours computed from both
- Duplicate detection updated so later retrievals of the same valid time are not collapsed
- Additive SQLite columns: `forecast_snapshot_id`, `forecast_horizon_hours`, `forecast_lineage_type`
- Sequence quality checks flag gaps, duplicates, mixed source/location, invalid timestamps; no interpolation
- Tests in `test_forecast.py`

### Lineage decision
CASE B: retrieval lineage only. Retrieval lineage is not NWP model-run identity.

## Chapter 2 Unit 2 Status
✅ COMPLETED - Point-level Forecast Temporal Analysis

### Completed
- Temporal analysis engine implemented in `temporal.py` with `TemporalAnalysisEngine`
- Trend analysis (rising, falling, stable, rapidly rising, rapidly falling, insufficient data)
- Peak detection (risk, UTCI, WBGT, Heat Index, temperature with correct timestamps and forecast horizons)
- Dangerous heat windows (continuous dangerous periods with gap handling)
- Persistence analysis (isolated, short duration, extended, multi-day, prolonged)
- Risk escalation detection (no escalation, gradual, rapid, severe, insufficient data)
- Nighttime recovery analysis using IST timezone (22:00-06:00 IST = 16:30-00:30 UTC)
- Heat event detection (structured events with start, peak, end, duration, escalation, recovery, persistence)
- Analysis confidence assessment (high, moderate, low, insufficient) based on sequence quality and length
- Metric-specific rapid change thresholds (10.0 for risk scores, 2.0 for thermal indices)
- Forecast horizon hours calculated as retrieval-relative (peak_valid_at - retrieved_at)
- Single-point and short-sequence confidence correctly capped at LOW/MODERATE
- 62 temporal unit tests created and passing in `test_temporal.py`
- All scientific limitations preserved (model-derived data, retrieval lineage not model-run, no physiological claims)

## Chapter 2 Unit 3 Status
✅ COMPLETED - District-level Forecast Aggregation

### Completed
- Added `district_aggregation.py` with a clean in-memory interface for aggregating point-level temporal assessments belonging to one district.
- Preserves district and state identity; mixed district input is explicitly rejected.
- Reports sampling availability as `NO_COVERAGE`, `SINGLE_POINT`, `SPARSE_MULTI_POINT`, or `MULTI_POINT` using deterministic unique-location thresholds.
- Aggregates worst, median representative, minimum, and spread of sampled point risk without averaging categories.
- Synthesizes sampled peak timing, dangerous-window overlap, persistence, nighttime recovery, and heat events.
- Reports deterministic point agreement plus separate temporal, spatial-representation, and overall district confidence.
- Added focused tests in `test_district_aggregation.py`, including anti-fabrication, provenance, retrieval-lineage, point-independence, and backward-compatibility coverage.

### Architectural decisions
- No ingestion or Chapter 1 pipeline wiring: current ingestion is point-oriented and does not yet execute systematic multi-point district sampling.
- No database persistence: Unit 3 is an in-memory aggregation layer until a real collection workflow warrants persisted district summaries.
- Coverage is a sampled-location count, never a geographic area percentage; no grid sampling or interpolation exists.

### Verification
- Focused Unit 3 suite: 29 passed.
- Full regression suite: 232 passed.

### Key Technical Decisions
- IST timezone conversion for nighttime analysis only (timestamps remain UTC in storage)
- Separate rapid thresholds for risk scores vs thermal indices due to different scales
- Minimum 3 points for trend analysis, 6 points for HIGH confidence
- Gap handling preserves continuity breaks (1-hour tolerance for dangerous windows)
- Forecast horizon is retrieval-relative, NOT model-run identity

### Verification
- All 62 temporal tests passing
- Full regression suite: 201 passed, 2 skipped (async ingestion tests)
- No regressions in existing Units 1-8 functionality

## Chapter 2 Unit 4 Status
✅ COMPLETED - Historical Climatology & Anomaly Context

### Completed
- Added `climatology.py` with data contracts (`ClimatologyBaseline`, `HistoricalAnomalyRecord`, `PointHistoricalContext`, `DistrictHistoricalContext`).
- Implemented `InMemoryClimatologyStore` supporting month and day-of-year baseline lookups with spatial nearest-neighbor resolution.
- Implemented `ClimatologyAnalysisEngine` calculating absolute anomaly, standardized anomaly (z-score where std_dev exists), classification, historical severity flags, and confidence degradation.
- Preserved strict non-interference: `RESQ_SCORE` remains unchanged (0-100 universal operational score).
- Ensured distinct separation between absolute dangerous heat severity and historical unusualness.
- Implemented explicit `UNAVAILABLE` handling when historical climatology is missing without fabricating safe data.
- Built district-level climatology synthesis compatible with Chapter 2 Unit 3 district aggregation semantics.
- Added 13 unit tests in `test_climatology.py` verifying baseline matching, anomaly rules, extremeness detection, confidence degradation, missing data, and district aggregation.

### Verification
- Focused Unit 4 tests: 13 passed.
- Full regression suite: 245 passed.

## Chapter 2 Unit 5 Status
✅ COMPLETED - Forecast Verification & Uncertainty

### Completed
- Added `verification.py` with data contracts (`ReferenceObservation`, `ForecastVerificationRecord`, `VerificationMetricsSummary`, `ForecastRevisionSummary`, `PointVerificationContext`, `DistrictVerificationContext`).
- Implemented `VerificationMatcher` for deterministic spatial/temporal/metric matching between forecast records and reference observations.
- Supported lead-time bucket classification (`0-12h`, `12-24h`, `24-48h`, `48-72h`, `72h+`) and standard aggregate error metrics (MAE, Bias, RMSE), omitting misleading percentage error for temperature °C.
- Implemented `ForecastRevisionAnalyzer` tracking forecast revisions across retrieval snapshots and monitoring predicted risk score changes and risk-class transitions (`MODERATE -> HIGH`).
- Implemented `ForecastUncertaintyEngine` synthesizing empirical error, revision stability, lead time, and sample size into an evidence-based confidence classification (`HIGH`, `MODERATE`, `LOW`, `INSUFFICIENT`).
- Built district-level verification aggregation compatible with Chapter 2 Unit 3 district aggregation semantics.
- Preserved strict non-interference: `RESQ_SCORE` remains unchanged (0-100 universal operational score).
- Added 11 unit tests in `test_verification.py` verifying exact/tolerant matching, error metrics, lead-time buckets, sample size sufficiency, revision tracking, risk transitions, uncertainty signals, and district aggregation.

### Verification
- Focused Unit 5 tests: 11 passed.
- Full regression suite: 256 passed.

## Chapter 2 Unit 6 Status
✅ COMPLETED - State-Level Spatial Intelligence & Coverage Aggregation

### Completed
- Added `state_aggregation.py` with data contracts (`DistrictAnalysisInput`, `DistrictAvailability`, `CoverageMetrics`, `StateRiskDistribution`, `StateRiskSummary`, `StateSeverity`, `SpatialPattern`, `StateTemporalSummary`, `StateHistoricalSummary`, `StateForecastConfidenceSummary`, `StateAggregationResult`).
- Implemented `StateAggregationEngine` connecting State/UT $\rightarrow$ District hierarchy via `SpatialRegistry`.
- Implemented coverage metrics explicitly separating geographic data availability from forecast confidence or accuracy.
- Implemented state-level statistical risk summaries and severity fractions (`HIGH+`, `VERY_HIGH+`, `EXTREME`) computed strictly over analyzed districts.
- Implemented population-weighted representative RESQ score fallback to unweighted district median with explicit labeling when population data is incomplete.
- Implemented deterministic hotspot identification and ranking with alphabetical tie-breaking.
- Implemented state-wide spatial pattern evaluation, temporal indicators, historical anomaly context, and forecast confidence distribution.
- Added cross-module adapter `adapter_from_district_forecast_assessment()` for seamless integration with Unit 3.
- Added 15 comprehensive unit tests in `test_state_aggregation.py` covering single/multi-district aggregation, zero/partial/complete coverage, missing district non-zero risk, population weighting, hotspot ranking, and cross-state mismatch handling.

### Verification
- Focused Unit 6 tests: 15 passed.
- Chapter 2 tests: 152 passed.
- Full regression suite: 271 passed.

## Prototype Pivot — Prompt 1 of 6 Status
✅ COMPLETED - Backend Freeze + Frontend-Ready API + Deterministic Demo Mode

### Completed
- Added deterministic demo data provider (`demo_data.py`) with sample data for Delhi, Nagpur, Mumbai, Bengaluru, and Shimla across all 5 risk bands (LOW, MODERATE, HIGH, VERY_HIGH, EXTREME).
- Configured application `DEMO_MODE=True` in `config.py`.
- Refined FastAPI endpoints in `api.py`:
  - `GET /api/dashboard` (State & National overview)
  - `GET /api/districts` (District summary list)
  - `GET /api/district/{district_id}` (Detail intelligence panel)
  - `GET /api/district/{district_id}/forecast` (120-hr forecast sequence)
  - `GET /api/alerts` (Structured operational alerts list)
- Preserved backward compatibility for legacy endpoints (`/api/districts/latest`, `/api/alerts/latest`).
- Built dedicated API test suite in `test_api.py` (10 tests passing).
- Verified contract equivalence and 0 regressions across all 348 unit tests.

### Intentionally Deferred Work
- Advanced ML training and model calibration (not needed for presentation prototype).
- Adaptive Capacity & Infrastructure Intelligence (hospital beds, cooling shelters real-time sensors).
- Direct SMS/WhatsApp/Push external notification gateways.

## Next Step (Prompt 2 of 6)
- Build React / GIS Frontend Dashboard consuming the resQ backend API contracts.

## Known Issues & Limitations
- UTCI depends on valid input domains and inherits MRT calculation/estimation limitations.
- WBGT and some MRT paths are estimates because measured globe/radiant inputs are unavailable.
- Built-in district vulnerability/exposure profiles are representative fallbacks unless field-level provenance says otherwise.
- Open-Meteo Forecast API does not expose model-run identity; retrieval snapshots are not official run IDs.
- Open-Meteo hourly series typically includes hours from 00:00 UTC of the current day (valid time may precede retrieval).
- `WeatherMetadata.model_info` currently stores `generationtime_ms` (API latency), not a model name or run time.
- Historical climatology stores are currently in-memory abstractions; live integration with IMD/ERA5 gridded datasets requires loading baseline files into the provider store.
- Station observation references require external ingestion or station network integration; missing reference data explicitly returns `UNAVAILABLE` matching status.
- State-level aggregation summarizes districts with valid inputs; statewide weather point sampling and census-calibrated population integration remain future improvements.

## Technical Debt
- Existing Pydantic/SQLAlchemy deprecation warnings remain.
- Production district loader simplifies MultiPolygon geometries to the largest polygon.
- Additive SQLite migration does not create indexes on newly added columns for already-existing databases.

