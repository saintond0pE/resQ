# Data Contract - resQ Heatwave Early Warning System

## Version
Unit 1 - Verified Data Contract

## Primary Weather Source

### Open-Meteo Forecast API
- **Endpoint:** https://api.open-meteo.com/v1/forecast
- **Authentication:** None required (free tier)
- **Rate Limits:** ~1000 requests/day, ~60 requests/minute
- **Coverage:** Global, including India
- **Data Type:** Model-based current and forecast data
- **Important:** Current data is model-based, NOT station observation

### Fallback Source
- **IMD API** (India Meteorological Department)
- **Status:** Identified but not yet implemented
- **Usage:** Where accessible, as secondary source

## MVP Raw Weather Variables

### Required Fields
- `temperature_2m` - Air temperature at 2 meters above ground
- `relative_humidity_2m` - Relative humidity at 2 meters
- `wind_speed_10m` - Wind speed at 10 meters
- `shortwave_radiation` - Global horizontal irradiance
- `forecast_valid_at` - Valid time for the forecast data point
- `retrieved_at` - Timestamp when data was fetched from API
- `latitude` - Location latitude
- `longitude` - Location longitude

### Extended Fields (Should Have)
- `dew_point_2m` - Dew point temperature at 2 meters
- `wind_direction_10m` - Wind direction at 10 meters
- `wind_gusts_10m` - Wind gust speed at 10 meters
- `direct_radiation` - Direct normal irradiance
- `diffuse_radiation` - Diffuse horizontal irradiance
- `pressure_msl` - Mean sea level pressure
- `surface_pressure` - Surface atmospheric pressure
- `cloud_cover` - Total cloud coverage
- `precipitation` - Total precipitation
- `daily_max_temperature` - Daily maximum temperature
- `daily_min_temperature` - Daily minimum temperature

## Canonical Internal Units

### Temperature
- **Canonical Unit:** °C (Celsius)
- **Source Unit:** °C (Open-Meteo)
- **Conversion:** None required

### Relative Humidity
- **Canonical Unit:** % (Percentage)
- **Source Unit:** % (Open-Meteo)
- **Conversion:** None required

### Wind Speed
- **Canonical Unit:** m/s (meters per second)
- **Source Unit:** km/h (Open-Meteo default)
- **Conversion:** Explicitly request m/s from API or convert: m/s = km/h ÷ 3.6

### Pressure
- **Canonical Unit:** hPa (hectopascals)
- **Source Unit:** hPa (Open-Meteo)
- **Conversion:** None required

### Precipitation
- **Canonical Unit:** mm (millimeters)
- **Source Unit:** mm (Open-Meteo)
- **Conversion:** None required

### Radiation
- **Canonical Unit:** W/m² (watts per square meter)
- **Source Unit:** W/m² (Open-Meteo)
- **Conversion:** None required

## Time Handling

### Canonical Format
- **Format:** UTC ISO-8601 (e.g., 2024-08-27T10:30:00Z)
- **Timezone:** UTC (Coordinated Universal Time)
- **Important:** Do NOT store IST as canonical database timestamp

### Time Fields
- `forecast_valid_at` - The time for which the weather forecast is valid
- `retrieved_at` - The timestamp when data was fetched from the API
- **Important:** These two fields must remain distinct
- **Constraint:** Do NOT invent `forecast_generated_at` unless real source field provides it
- **Open-Meteo:** `generationtime_ms` is API processing duration (ms), not forecast generation or model-run time
- **Lineage (Chapter 2 Unit 1):** `forecast_lineage_type=RETRIEVAL`; snapshot id is retrieval lineage, not NWP run identity
- **Horizon:** `forecast_horizon_hours = (forecast_valid_at - retrieved_at)`; may be negative for hours before retrieval

## Space Handling

### Coordinate System
- **System:** WGS84
- **Format:** Decimal degrees
- **Latitude Range:** -90 to +90
- **Longitude Range:** -180 to +180

### Location Fields
- `requested_latitude` - The latitude requested from the API
- `requested_longitude` - The longitude requested from the API
- `returned_latitude` - The latitude of the model-grid location returned by API
- `returned_longitude` - The longitude of the model-grid location returned by API

### Important Distinction
- **Requested Location:** The coordinate submitted to the API (e.g., district centroid)
- **Returned Location:** The actual model-grid location used by Open-Meteo
- **Reason:** Open-Meteo may return data from a nearby grid point, not the exact requested coordinate
- **Requirement:** Both must be preserved to distinguish requested vs actual data location

## Data Structure

### Canonical Weather Record
```
location:
  - latitude
  - longitude
  - source_location_id (optional)

time:
  - forecast_valid_at (UTC ISO-8601)
  - retrieved_at (UTC ISO-8601)

weather:
  - temperature (°C)
  - relative_humidity (%)
  - wind_speed (m/s)
  - shortwave_radiation (W/m²)
  - dew_point (°C, optional)
  - wind_direction (degrees, optional)
  - wind_gust (m/s, optional)
  - direct_radiation (W/m², optional)
  - diffuse_radiation (W/m², optional)
  - pressure (hPa, optional)
  - cloud_cover (% or 0-1, optional)
  - precipitation (mm, optional)
  - daily_max_temperature (°C, optional)
  - daily_min_temperature (°C, optional)

metadata:
  - source (e.g., "open-meteo")
  - model information (if available)
  - requested_latitude
  - requested_longitude
  - returned_latitude
  - returned_longitude
```

## Forecast Structure

### Hourly Records
- **Requirement:** Preserve hourly forecast records as time-series
- **Structure:** One canonical record per valid time
- **Example:**
  - T0: forecast_valid_at = 2024-08-27T12:00:00Z
  - T1: forecast_valid_at = 2024-08-27T13:00:00Z
  - T2: forecast_valid_at = 2024-08-27T14:00:00Z
  - ...
  - Tn: forecast_valid_at = 2024-08-27T+n:00:00Z

### Forecast Horizon
- **Minimum:** 3-5 days
- **Requirement:** Support multi-day forecasts for thermal calculations
- **Open-Meteo Forecast API:** Hourly series typically starts at 00:00 UTC of the current day for `forecast_days=N` (N calendar days), so some valid times precede retrieval
- **Revisions:** The Forecast API does not identify which model run produced a valid time; preserve separate retrieval snapshots instead

## Validation Requirements (Unit 3)

### Structural Validation
- Valid coordinate ranges
- Expected response structure
- Expected arrays exist
- Timestamps align with values
- Required MVP fields can be mapped
- Units are known

### Data Quality Validation
- Scientific validation of values
- Range checks
- Temporal consistency
- Spatial consistency
- Outlier detection

**Note:** Full validation engine belongs to Unit 3. Unit 2 focuses on structural validation only.

## API-Specific Notes

### Open-Meteo
- Current weather is model-based, not observational
- May return different coordinates than requested (grid-based)
- Provides hourly and daily data
- Supports multiple variables in single request
- Rate limits must be respected

### IMD
- Not yet implemented
- Will serve as fallback where accessible
- Implementation details to be determined in future units

## Contract Changes

### Version History
- **Unit 1:** Initial data contract established
- **Unit 2:** [To be updated if implementation reveals necessary corrections]

### Change Process
- Update this document only when implementation reveals necessary corrections
- Document rationale for any changes
- Maintain backward compatibility where possible

### Version History (continued)
- **Chapter 2 Unit 1:** Documented Open-Meteo metadata limits; added retrieval-lineage snapshot fields; duplicate identity includes retrieval snapshot so revised forecasts are not collapsed

