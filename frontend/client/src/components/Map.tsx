import React, { useMemo, useState } from "react";
import {
  Crosshair,
  Flame,
  Layers3,
  Minus,
  MousePointer2,
  Plus,
  RotateCcw,
  Zap,
} from "lucide-react";
import biharGeoJson from "../data/bihar_districts.json";
import { DistrictSummary } from "../types/resq";
import {
  BIHAR_BOUNDS,
  geometryToSvgPath,
  getScoreColor,
  getScoreRiskClass,
  projectCoord,
} from "../utils/geoProjection";

interface MapProps {
  districts: DistrictSummary[];
  selectedDistrict: DistrictSummary | null;
  onSelectDistrict: (district: DistrictSummary) => void;
  layers?: {
    riskChoropleth: boolean;
    boundaries: boolean;
    labels: boolean;
    thermalPoints: boolean;
  };
  onToggleLayers?: () => void;
}

export const MapCanvas: React.FC<MapProps> = ({
  districts,
  selectedDistrict,
  onSelectDistrict,
  layers = {
    riskChoropleth: true,
    boundaries: true,
    labels: true,
    thermalPoints: true,
  },
  onToggleLayers,
}) => {
  const [zoom, setZoom] = useState<number>(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [hoveredDistrict, setHoveredDistrict] = useState<DistrictSummary | null>(null);
  const [mousePos, setMousePos] = useState<{ x: number; y: number }>({ x: 0, y: 0 });

  const mapWidth = 700;
  const mapHeight = 500;

  // Create lookup map for fast district score access
  const districtMap = useMemo(() => {
    const map = new Map<string, DistrictSummary>();
    districts.forEach((d) => {
      map.set(d.district_name.toLowerCase(), d);
      map.set(d.district_id, d);
    });
    return map;
  }, [districts]);

  // Pre-process feature paths with metadata
  const districtFeatures = useMemo(() => {
    return biharGeoJson.features.map((feature: any) => {
      const name = feature.properties?.district || "Unknown";
      const dtCode = feature.properties?.dt_code || "000";
      const matched =
        districtMap.get(name.toLowerCase()) ||
        districtMap.get(`10_${dtCode}`) ||
        ({
          district_id: `10_${dtCode}`,
          district_name: name,
          state_id: "10",
          state_name: "Bihar",
          latitude: 25.6,
          longitude: 85.1,
          resq_score: 50,
          risk_level: "HIGH",
          confidence: "HIGH",
          current_status: `Heat hazard in ${name}`,
          peak_risk_score: 55,
          peak_valid_at: "15:00 IST",
          time_to_peak_hours: 3,
          alert_level: "WATCH",
          alert_priority: "MEDIUM",
        } as DistrictSummary);

      return {
        feature,
        name,
        matched,
      };
    });
  }, [districtMap]);

  const handleZoomIn = () => setZoom((z) => Math.min(z + 0.35, 3.0));
  const handleZoomOut = () => setZoom((z) => Math.max(z - 0.35, 0.8));
  const handleResetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const handleMouseMove = (e: React.MouseEvent<SVGSVGElement, MouseEvent>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    setMousePos({
      x: e.clientX - rect.left,
      y: e.clientY - rect.top,
    });
  };

  return (
    <div className="map-canvas" style={{ position: "relative", overflow: "hidden" }}>
      <div className="map-grid" />
      <div className="map-vignette" />
      <div className="map-topo topo-one" />
      <div className="map-topo topo-two" />

      {/* Map Header Overlay */}
      <div className="map-title">
        <span className="live-kicker">
          <span
            className="status-dot"
            style={{
              background: "#75d7d5",
              boxShadow: "0 0 0 3px rgba(117,215,213,0.18)",
            }}
          />
          REAL GIS CHOROPLETH
        </span>
        <strong>BIHAR · DISTRICT RISK INDEX</strong>
      </div>

      <div className="map-subtitle">
        RESQ SCORE · REAL GEOGRAPHIC BOUNDARIES (CENSUS 2011)
      </div>

      {/* Active Filter Note */}
      <div className="map-filter-note">
        {districts.length === 38 ? "ALL 38 DISTRICTS" : `FILTERED: ${districts.length}`} · BIHAR
      </div>

      {/* SVG Map Canvas */}
      <svg
        className="india-map"
        viewBox={`0 0 ${mapWidth} ${mapHeight}`}
        preserveAspectRatio="xMidYMid meet"
        role="img"
        aria-label="Real Bihar District Choropleth Risk Map"
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setHoveredDistrict(null)}
        style={{ width: "100%", height: "100%", cursor: "pointer" }}
      >
        <defs>
          <filter id="selectedGlow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur stdDeviation="6" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
          <linearGradient id="biharLandFill" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#1a2d33" />
            <stop offset="100%" stopColor="#0f1f24" />
          </linearGradient>
        </defs>

        {/* District Polygons */}
        <g className="bihar-districts-layer">
          {districtFeatures.map(({ feature, name, matched }) => {
            const pathD = geometryToSvgPath(
              feature.geometry,
              mapWidth,
              mapHeight,
              30,
              BIHAR_BOUNDS,
              zoom,
              pan.x,
              pan.y
            );

            const isSelected =
              selectedDistrict &&
              (selectedDistrict.district_name.toLowerCase() === name.toLowerCase() ||
                selectedDistrict.district_id === matched.district_id);

            const isHovered =
              hoveredDistrict &&
              hoveredDistrict.district_name.toLowerCase() === name.toLowerCase();

            const score = matched.resq_score;
            const baseColor = layers.riskChoropleth
              ? getScoreColor(score)
              : "#1e3338";

            let fillOpacity = isSelected ? 0.85 : isHovered ? 0.72 : 0.52;
            if (selectedDistrict && !isSelected) {
              fillOpacity *= 0.85; // Dim non-selected districts slightly
            }

            const strokeColor = isSelected
              ? "#ffffff"
              : isHovered
              ? "#75d7d5"
              : "rgba(164, 195, 190, 0.28)";

            const strokeWidth = isSelected ? 2.5 : isHovered ? 1.8 : 1.0;

            return (
              <g
                key={name}
                className={`district-polygon ${isSelected ? "selected" : ""}`}
                onClick={() => onSelectDistrict(matched)}
                onMouseEnter={() => setHoveredDistrict(matched)}
                tabIndex={0}
                role="button"
                aria-label={`${name}, RESQ Score ${score}, ${matched.risk_level}`}
                style={{ transition: "all 150ms ease" }}
              >
                <path
                  d={pathD}
                  fill={baseColor}
                  fillOpacity={fillOpacity}
                  stroke={strokeColor}
                  strokeWidth={strokeWidth}
                  strokeLinejoin="round"
                  filter={isSelected ? "url(#selectedGlow)" : undefined}
                />
              </g>
            );
          })}
        </g>

        {/* Thermal / Hotspot Markers (Secondary Layer) */}
        {layers.thermalPoints && (
          <g className="thermal-points-layer">
            {districtFeatures.map(({ feature, name, matched }) => {
              if (matched.resq_score < 75) return null;

              // Compute simple centroid coordinate from bounding box or coords
              let coords = feature.geometry.coordinates;
              if (feature.geometry.type === "MultiPolygon") {
                coords = coords[0][0];
              } else {
                coords = coords[0];
              }

              if (!coords || coords.length === 0) return null;
              const lon = coords[0][0];
              const lat = coords[0][1];

              const [px, py] = projectCoord(
                lon,
                lat,
                mapWidth,
                mapHeight,
                30,
                BIHAR_BOUNDS,
                zoom,
                pan.x,
                pan.y
              );

              const isSelected =
                selectedDistrict &&
                selectedDistrict.district_name.toLowerCase() === name.toLowerCase();

              const color = getScoreColor(matched.resq_score);

              return (
                <g key={`point-${name}`} className="hotspot-pulse">
                  <circle
                    cx={px}
                    cy={py}
                    r={isSelected ? 14 : 9}
                    fill={color}
                    opacity={isSelected ? 0.35 : 0.18}
                  />
                  <circle
                    cx={px}
                    cy={py}
                    r={isSelected ? 4.5 : 3}
                    fill="#fff5ea"
                    stroke={color}
                    strokeWidth={1.5}
                  />
                </g>
              );
            })}
          </g>
        )}

        {/* District Labels Layer */}
        {layers.labels && (
          <g className="district-labels-layer" pointerEvents="none">
            {districtFeatures.map(({ feature, name, matched }) => {
              const isSelected =
                selectedDistrict &&
                selectedDistrict.district_name.toLowerCase() === name.toLowerCase();

              // Only show selected label or high risk district labels when zoomed/selected
              if (!isSelected && matched.resq_score < 78 && zoom < 1.3) return null;

              let coords = feature.geometry.coordinates;
              if (feature.geometry.type === "MultiPolygon") coords = coords[0][0];
              else coords = coords[0];
              if (!coords || coords.length === 0) return null;

              const lon = coords[0][0];
              const lat = coords[0][1];
              const [px, py] = projectCoord(
                lon,
                lat,
                mapWidth,
                mapHeight,
                30,
                BIHAR_BOUNDS,
                zoom,
                pan.x,
                pan.y
              );

              return (
                <text
                  key={`label-${name}`}
                  x={px}
                  y={py - 8}
                  textAnchor="middle"
                  className={isSelected ? "selected-map-label" : "district-map-label"}
                  style={{
                    fill: isSelected ? "#ffffff" : "#c2d4d0",
                    fontSize: isSelected ? "10px" : "8px",
                    fontWeight: isSelected ? 700 : 500,
                    fontFamily: "'IBM Plex Mono', monospace",
                    letterSpacing: "0.08em",
                    textShadow: "0 1px 4px rgba(0,0,0,0.9)",
                  }}
                >
                  {name.toUpperCase()} · {matched.resq_score}
                </text>
              );
            })}
          </g>
        )}
      </svg>

      {/* Floating Hover Tooltip */}
      {hoveredDistrict && (
        <div
          className="map-hover-tooltip"
          style={{
            position: "absolute",
            left: Math.min(mousePos.x + 15, mapWidth - 160),
            top: Math.max(mousePos.y - 45, 10),
            background: "rgba(10, 22, 26, 0.92)",
            border: `1px solid ${getScoreColor(hoveredDistrict.resq_score)}`,
            borderRadius: "4px",
            padding: "7px 10px",
            pointerEvents: "none",
            zIndex: 10,
            boxShadow: "0 4px 14px rgba(0,0,0,0.5)",
            backdropFilter: "blur(4px)",
          }}
        >
          <div style={{ color: "#e5eee9", fontWeight: 700, fontSize: "11px" }}>
            {hoveredDistrict.district_name.toUpperCase()}
          </div>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "8px",
              marginTop: "3px",
            }}
          >
            <span
              style={{
                color: getScoreColor(hoveredDistrict.resq_score),
                fontFamily: "IBM Plex Mono, monospace",
                fontWeight: 700,
                fontSize: "13px",
              }}
            >
              RESQ {hoveredDistrict.resq_score}
            </span>
            <span
              style={{
                fontSize: "8px",
                fontFamily: "IBM Plex Mono, monospace",
                padding: "2px 4px",
                borderRadius: "2px",
                background: "rgba(255,255,255,0.08)",
                color: getScoreColor(hoveredDistrict.resq_score),
              }}
            >
              {hoveredDistrict.risk_level}
            </span>
          </div>
        </div>
      )}

      {/* Map Controls */}
      <div className="map-controls">
        <button onClick={handleZoomIn} aria-label="Zoom in" title="Zoom In">
          <Plus size={15} />
        </button>
        <button onClick={handleZoomOut} aria-label="Zoom out" title="Zoom Out">
          <Minus size={15} />
        </button>
        <span className="control-rule" />
        <button
          onClick={handleResetView}
          aria-label="Reset Bihar View"
          title="Fit Bihar"
        >
          <RotateCcw size={14} />
        </button>
        {onToggleLayers && (
          <button
            onClick={onToggleLayers}
            aria-label="Toggle Map Layers"
            title="Map Layers"
          >
            <Layers3 size={15} />
          </button>
        )}
      </div>

      {/* Map Legend */}
      <div className="map-legend">
        <div className="legend-header">
          RESQ SCORE <span>0—100</span>
        </div>
        <div className="legend-bar" />
        <div className="legend-scale">
          <span>LOW</span>
          <span>MOD</span>
          <span>HIGH</span>
          <span>V.HIGH</span>
          <span>EXTREME</span>
        </div>
      </div>

      {/* Map Footnote */}
      <div className="map-footnote">
        <MousePointer2 size={12} /> SELECT DISTRICT FOR INTELLIGENCE
      </div>
    </div>
  );
};
