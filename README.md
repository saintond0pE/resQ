# resQ - Heatwave Early Warning System

**Project Code:** SIH26083

An early warning system for heatwave risk assessment across India, providing timely alerts and risk information to help communities prepare for extreme heat events.

## Overview

Heatwaves are among the deadliest climate-related hazards. This system combines real-time weather data with thermal comfort indices and vulnerability assessments to provide accurate, localized heatwave risk predictions.

## Architecture

The system is organized into multiple components:

- **Data Ingestion:** Fetches weather data from Open-Meteo Forecast API
- **Thermal Engine:** Calculates thermal comfort indices (Heat Index, WBGT, UTCI)
- **Risk Engine:** Assesses vulnerability and exposure to compute risk scores
- **GIS Foundation:** Handles geographic data and district-level assignments
- **Frontend:** Dashboard for risk visualization and alert dissemination

## Data Sources

### Primary Source
- **Open-Meteo Forecast API** - Free, global coverage, model-based current and forecast data

### Fallback Source
- **IMD API** - India Meteorological Department (where accessible)

## Weather Variables

### Core Variables
- Temperature (2m)
- Relative Humidity (2m)
- Wind Speed (10m)
- Shortwave Radiation
- Forecast timestamps
- Location coordinates

### Extended Variables
- Dew Point
- Wind Direction
- Wind Gusts
- Direct/Diffuse Radiation
- Pressure
- Cloud Cover
- Precipitation
- Daily Temperature Max/Min

## Canonical Units

- Temperature: °C
- Humidity: %
- Wind Speed: m/s
- Pressure: hPa
- Precipitation: mm
- Radiation: W/m²
- Time: UTC ISO-8601
- Space: WGS84 latitude/longitude

## Current Status

**Unit 1:** ✅ Data Source Investigation - COMPLETED
**Unit 2:** 🔄 Weather Data Ingestion - IN PROGRESS

## Development

The project follows a unit-based development approach, with each unit building upon the previous one. See `TODO.md` for detailed progress tracking.

## License

[To be determined]

## Contact

[To be determined]
