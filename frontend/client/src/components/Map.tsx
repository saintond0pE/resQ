import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import {
  AlertTriangle,
  Clock,
  Layers3,
  Minus,
  MousePointer2,
  Plus,
  RotateCcw,
  ShieldAlert,
  Thermometer,
  X,
} from "lucide-react";
import biharGeoJsonRaw from "../data/bihar_districts.json";
import { DistrictSummary } from "../types/resq";
import {
  BIHAR_MAP_BOUNDS,
  getGeometryBounds,
  getGeometryCentroid,
  LngLat,
} from "../utils/geoBounds";
import { getScoreColor, getScoreRiskClass } from "../utils/geoProjection";

const biharGeoJson = biharGeoJsonRaw as GeoJSON.FeatureCollection;

const SOURCE_ID = "resq-bihar-districts";
const FILL_LAYER_ID = "districts-fill";
const LINE_LAYER_ID = "districts-line";
const HIGHLIGHT_LAYER_ID = "districts-selected-highlight";
const LABELS_LAYER_ID = "districts-labels";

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

interface HoverInfo {
  x: number;
  y: number;
  district_name: string;
  resq_score: number;
  risk_level: string;
}

/**
 * Enriches static Bihar GeoJSON with live/precomputed district intelligence.
 */
function enrichDistrictFeatures(
  geojson: GeoJSON.FeatureCollection,
  districts: DistrictSummary[]
): GeoJSON.FeatureCollection {
  const districtLookup = new Map<string, DistrictSummary>();
  districts.forEach((d) => {
    districtLookup.set(d.district_name.toLowerCase(), d);
    districtLookup.set(d.district_id, d);
  });

  const enrichedFeatures = geojson.features.map((feature, idx) => {
    const props = feature.properties || {};
    const name = String(props.district || props.district_name || "Unknown");
    const dtCode = String(props.dt_code || "");
    const stCode = String(props.st_code || "10");

    const matched =
      districtLookup.get(name.toLowerCase()) ||
      districtLookup.get(`${stCode}_${dtCode}`) ||
      districtLookup.get(`10_${dtCode}`) ||
      ({
        district_id: `${stCode}_${dtCode || idx}`,
        district_name: name,
        state_id: stCode,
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
      ...feature,
      id: idx + 1,
      properties: {
        ...props,
        district_id: matched.district_id,
        district_name: matched.district_name,
        state_id: matched.state_id,
        state_name: matched.state_name,
        resq_score: matched.resq_score,
        risk_level: matched.risk_level,
        confidence: matched.confidence,
        current_status: matched.current_status || "",
        peak_risk_score: matched.peak_risk_score ?? matched.resq_score,
        peak_valid_at: matched.peak_valid_at || "15:00 IST",
        alert_level: matched.alert_level || "ADVISORY",
        alert_priority: matched.alert_priority || "MEDIUM",
      },
    };
  });

  return {
    ...geojson,
    features: enrichedFeatures,
  };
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
  const containerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const hoveredFeatureIdRef = useRef<number | null>(null);

  const [hoverInfo, setHoverInfo] = useState<HoverInfo | null>(null);
  const [popupPos, setPopupPos] = useState<{ x: number; y: number } | null>(null);
  const [showPopup, setShowPopup] = useState<boolean>(true);

  // Store latest props in refs for event listener closures
  const districtsRef = useRef(districts);
  districtsRef.current = districts;

  const onSelectDistrictRef = useRef(onSelectDistrict);
  onSelectDistrictRef.current = onSelectDistrict;

  const selectedDistrictRef = useRef(selectedDistrict);
  selectedDistrictRef.current = selectedDistrict;

  // Compute enriched GeoJSON
  const enrichedGeoJson = useMemo(() => {
    return enrichDistrictFeatures(biharGeoJson, districts);
  }, [districts]);

  // Track centroid of selected district
  const selectedCentroid = useMemo<LngLat | null>(() => {
    if (!selectedDistrict) return null;
    const feat = biharGeoJson.features.find((f: any) => {
      const p = f.properties || {};
      const name = p.district || p.district_name || "";
      const dtCode = p.dt_code || "";
      return (
        name.toLowerCase() === selectedDistrict.district_name.toLowerCase() ||
        selectedDistrict.district_id === `10_${dtCode}` ||
        selectedDistrict.district_id === p.district_id
      );
    });
    if (feat) {
      return getGeometryCentroid(feat.geometry);
    }
    return [selectedDistrict.longitude, selectedDistrict.latitude];
  }, [selectedDistrict]);

  // Update popup pixel position when map moves/zooms
  const updatePopupPosition = useCallback(() => {
    if (!mapRef.current || !selectedCentroid) {
      setPopupPos(null);
      return;
    }
    try {
      const point = mapRef.current.project(selectedCentroid);
      setPopupPos({ x: point.x, y: point.y });
    } catch {
      setPopupPos(null);
    }
  }, [selectedCentroid]);

  // Initialize MapLibre GL
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        name: "resq-dark-theme",
        sources: {},
        layers: [
          {
            id: "background",
            type: "background",
            paint: {
              "background-color": "#0d1a1e",
            },
          },
        ],
      },
      bounds: BIHAR_MAP_BOUNDS,
      fitBoundsOptions: {
        padding: { top: 40, bottom: 40, left: 30, right: 30 },
      },
      dragPan: true,
      scrollZoom: true,
      doubleClickZoom: true,
      touchZoomRotate: true,
      touchPitch: false,
      attributionControl: false,
    });

    map.on("load", () => {
      // Add GeoJSON source
      map.addSource(SOURCE_ID, {
        type: "geojson",
        data: enrichedGeoJson,
        generateId: false,
      });

      // 1. District Fill / Choropleth Layer
      map.addLayer({
        id: FILL_LAYER_ID,
        type: "fill",
        source: SOURCE_ID,
        paint: {
          "fill-color": [
            "step",
            ["get", "resq_score"],
            "#1c2d32", // default/missing
            0,
            "#58b98d", // LOW (0 - 24)
            25,
            "#ffc857", // MODERATE (25 - 49)
            50,
            "#ff8c2a", // HIGH (50 - 69)
            70,
            "#ff5a1f", // VERY HIGH (70 - 84)
            85,
            "#d83a24", // EXTREME (85 - 100)
          ],
          "fill-opacity": [
            "case",
            ["boolean", ["feature-state", "selected"], false],
            0.92,
            ["boolean", ["feature-state", "hover"], false],
            0.82,
            0.62,
          ],
        },
      });

      // 2. District Boundary Line Layer
      map.addLayer({
        id: LINE_LAYER_ID,
        type: "line",
        source: SOURCE_ID,
        paint: {
          "line-color": "rgba(164, 195, 190, 0.35)",
          "line-width": 1.0,
        },
      });

      // 3. Selected District Highlight Glow Layer
      map.addLayer({
        id: HIGHLIGHT_LAYER_ID,
        type: "line",
        source: SOURCE_ID,
        paint: {
          "line-color": "#ffffff",
          "line-width": 3.0,
          "line-opacity": 0.95,
        },
        filter: ["==", ["get", "district_id"], ""],
      });

      // 4. District Labels Layer
      map.addLayer({
        id: LABELS_LAYER_ID,
        type: "symbol",
        source: SOURCE_ID,
        layout: {
          "text-field": [
            "concat",
            ["upcase", ["get", "district_name"]],
            " · ",
            ["to-string", ["round", ["get", "resq_score"]]],
          ],
          "text-size": [
            "interpolate",
            ["linear"],
            ["zoom"],
            5,
            8,
            7.5,
            10,
            9,
            12,
          ],
          "text-font": ["Open Sans Regular", "Arial Unicode MS Regular"],
          "text-anchor": "center",
          "text-allow-overlap": false,
          "text-ignore-placement": false,
        },
        paint: {
          "text-color": "#eef3ed",
          "text-halo-color": "rgba(10, 22, 26, 0.9)",
          "text-halo-width": 1.5,
        },
      });

      // Hover Interaction
      map.on("mousemove", FILL_LAYER_ID, (e: any) => {
        map.getCanvas().style.cursor = "pointer";

        if (e.features && e.features.length > 0) {
          const feat = e.features[0];
          const props = feat.properties || {};

          // Update feature hover state
          if (
            hoveredFeatureIdRef.current !== null &&
            hoveredFeatureIdRef.current !== feat.id
          ) {
            map.setFeatureState(
              { source: SOURCE_ID, id: hoveredFeatureIdRef.current },
              { hover: false }
            );
          }

          hoveredFeatureIdRef.current = feat.id as number;
          map.setFeatureState(
            { source: SOURCE_ID, id: feat.id as number },
            { hover: true }
          );

          setHoverInfo({
            x: e.point.x,
            y: e.point.y,
            district_name: props.district_name || props.district || "Unknown",
            resq_score: Number(props.resq_score || 0),
            risk_level: props.risk_level || "LOW",
          });
        }
      });

      map.on("mouseleave", FILL_LAYER_ID, () => {
        map.getCanvas().style.cursor = "";
        if (hoveredFeatureIdRef.current !== null) {
          map.setFeatureState(
            { source: SOURCE_ID, id: hoveredFeatureIdRef.current },
            { hover: false }
          );
          hoveredFeatureIdRef.current = null;
        }
        setHoverInfo(null);
      });

      // Click Interaction on individual district feature
      map.on("click", FILL_LAYER_ID, (e: any) => {
        if (e.features && e.features.length > 0) {
          const feat = e.features[0];
          const props = feat.properties || {};
          const districtId = props.district_id;
          const districtName = props.district_name || props.district;

          const currentDistricts = districtsRef.current;
          const matched =
            currentDistricts.find(
              (d) =>
                d.district_id === districtId ||
                d.district_name.toLowerCase() === districtName?.toLowerCase()
            ) ||
            ({
              district_id: districtId,
              district_name: districtName,
              state_id: props.state_id || "10",
              state_name: "Bihar",
              latitude: 25.6,
              longitude: 85.1,
              resq_score: Number(props.resq_score || 50),
              risk_level: props.risk_level || "HIGH",
              confidence: props.confidence || "HIGH",
              current_status: props.current_status || `Heat hazard in ${districtName}`,
              peak_risk_score: Number(props.peak_risk_score || 55),
              peak_valid_at: props.peak_valid_at || "15:00 IST",
              time_to_peak_hours: 3,
              alert_level: props.alert_level || "WATCH",
              alert_priority: props.alert_priority || "MEDIUM",
            } as DistrictSummary);

          // Fly/Fit to district bounds
          const bounds = getGeometryBounds(feat.geometry);
          if (bounds) {
            map.fitBounds(bounds, {
              padding: { top: 90, bottom: 90, left: 70, right: 70 },
              maxZoom: 8.5,
              duration: 800,
            });
          }

          setShowPopup(true);
          onSelectDistrictRef.current(matched);
        }
      });
    });

    // Handle map movement & positioning of popup
    map.on("move", updatePopupPosition);
    map.on("zoom", updatePopupPosition);

    mapRef.current = map;

    // Resize observer to handle dynamic dashboard resizing
    const resizeObserver = new ResizeObserver(() => {
      map.resize();
      updatePopupPosition();
    });
    resizeObserver.observe(containerRef.current);

    return () => {
      resizeObserver.disconnect();
      map.remove();
      mapRef.current = null;
    };
  }, []); // Run once on mount

  // Update GeoJSON source data when districts change
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    const updateSource = () => {
      const source = map.getSource(SOURCE_ID) as
        | maplibregl.GeoJSONSource
        | undefined;
      if (!source) return;
      source.setData(enrichedGeoJson);
    };

    if (map.isStyleLoaded()) {
      updateSource();
    } else {
      map.once("load", updateSource);
    }
  }, [enrichedGeoJson]);

  // Synchronize selection highlight and camera when selectedDistrict changes
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !selectedDistrict) return;

    const applySelection = () => {
      // Update highlight outline layer filter
      if (map.getLayer(HIGHLIGHT_LAYER_ID)) {
        map.setFilter(HIGHLIGHT_LAYER_ID, [
          "any",
          ["==", ["get", "district_id"], selectedDistrict.district_id],
          [
            "==",
            ["downcase", ["get", "district_name"]],
            selectedDistrict.district_name.toLowerCase(),
          ],
        ]);
      }

      // Update feature-state selection across features
      enrichedGeoJson.features.forEach((feat: any) => {
        const p = feat.properties || {};
        const isSel =
          p.district_id === selectedDistrict.district_id ||
          p.district_name?.toLowerCase() ===
            selectedDistrict.district_name.toLowerCase();

        map.setFeatureState(
          { source: SOURCE_ID, id: feat.id },
          { selected: isSel }
        );
      });

      updatePopupPosition();
    };

    if (map.isStyleLoaded()) {
      applySelection();
    } else {
      map.once("load", applySelection);
    }
  }, [selectedDistrict, enrichedGeoJson, updatePopupPosition]);

  // Update layer visibility when props.layers change
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;

    if (map.getLayer(FILL_LAYER_ID)) {
      map.setLayoutProperty(
        FILL_LAYER_ID,
        "visibility",
        layers.riskChoropleth ? "visible" : "none"
      );
    }
    if (map.getLayer(LINE_LAYER_ID)) {
      map.setLayoutProperty(
        LINE_LAYER_ID,
        "visibility",
        layers.boundaries ? "visible" : "none"
      );
    }
    if (map.getLayer(LABELS_LAYER_ID)) {
      map.setLayoutProperty(
        LABELS_LAYER_ID,
        "visibility",
        layers.labels ? "visible" : "none"
      );
    }
  }, [layers]);

  // Zoom and camera control handlers
  const handleZoomIn = () => {
    mapRef.current?.zoomIn({ duration: 300 });
  };

  const handleZoomOut = () => {
    mapRef.current?.zoomOut({ duration: 300 });
  };

  const handleResetView = () => {
    mapRef.current?.fitBounds(BIHAR_MAP_BOUNDS, {
      padding: { top: 40, bottom: 40, left: 30, right: 30 },
      duration: 800,
    });
  };

  const scoreColor = selectedDistrict
    ? getScoreColor(selectedDistrict.resq_score)
    : "#75d7d5";

  return (
    <div
      className="map-canvas relative w-full h-full min-h-[480px] overflow-hidden select-none"
      style={{ touchAction: "none" }}
    >
      {/* Visual background grids (with pointer-events: none to avoid intercepting GIS map gestures) */}
      <div className="map-grid pointer-events-none" />
      <div className="map-vignette pointer-events-none" />
      <div className="map-topo topo-one pointer-events-none" />
      <div className="map-topo topo-two pointer-events-none" />

      {/* MapLibre Canvas Container */}
      <div
        ref={containerRef}
        className="absolute inset-0 w-full h-full cursor-grab active:cursor-grabbing"
        style={{ zIndex: 1 }}
      />

      {/* Header Overlay */}
      <div
        className="map-title pointer-events-none"
        style={{ position: "absolute", top: 15, left: 17, zIndex: 5 }}
      >
        <span className="live-kicker flex items-center gap-1.5">
          <span
            className="status-dot inline-block w-2 h-2 rounded-full"
            style={{
              background: "#75d7d5",
              boxShadow: "0 0 0 3px rgba(117,215,213,0.18)",
            }}
          />
          REAL GIS CHOROPLETH (MAPLIBRE)
        </span>
        <strong>BIHAR · DISTRICT RISK INDEX</strong>
      </div>

      <div
        className="map-subtitle pointer-events-none"
        style={{ position: "absolute", top: 38, left: 17, zIndex: 5 }}
      >
        RESQ SCORE · REAL GEOGRAPHIC BOUNDARIES (CENSUS 2011)
      </div>

      {/* Active Filter Note */}
      <div
        className="map-filter-note pointer-events-none"
        style={{ position: "absolute", top: 18, right: 65, zIndex: 5 }}
      >
        {districts.length === 38 ? "ALL 38 DISTRICTS" : `FILTERED: ${districts.length}`} · BIHAR
      </div>

      {/* Selected District GIS Information Popup */}
      {showPopup && selectedDistrict && popupPos && (
        <div
          className="map-district-popup"
          style={{
            position: "absolute",
            left: `${popupPos.x}px`,
            top: `${popupPos.y}px`,
            transform: "translate(-50%, -115%)",
            zIndex: 15,
            pointerEvents: "auto",
          }}
        >
          <div
            className="popup-inner"
            style={{
              background: "rgba(10, 22, 26, 0.95)",
              border: `1px solid ${scoreColor}`,
              borderRadius: "4px",
              padding: "10px 14px",
              boxShadow: "0 8px 24px rgba(0, 0, 0, 0.65)",
              backdropFilter: "blur(6px)",
              minWidth: "210px",
            }}
          >
            <div className="flex items-center justify-between gap-3 border-b border-slate-700/50 pb-1.5 mb-2">
              <div className="flex items-center gap-1.5">
                <span
                  className="w-2 h-2 rounded-full animate-pulse"
                  style={{ background: scoreColor }}
                />
                <strong className="text-[13px] font-bold tracking-wider text-slate-100 uppercase">
                  {selectedDistrict.district_name}
                </strong>
              </div>
              <button
                onClick={() => setShowPopup(false)}
                className="text-slate-400 hover:text-white p-0.5"
                title="Dismiss popup"
              >
                <X size={13} />
              </button>
            </div>

            <div className="flex items-baseline justify-between mb-2">
              <div>
                <span className="text-[9px] text-slate-400 uppercase tracking-wider block font-mono">
                  RESQ SCORE
                </span>
                <span
                  className="text-2xl font-bold font-mono tracking-tight"
                  style={{ color: scoreColor }}
                >
                  {selectedDistrict.resq_score.toFixed(1)}
                </span>
              </div>
              <div className="text-right">
                <span
                  className="text-[9px] font-mono px-1.5 py-0.5 rounded font-bold uppercase"
                  style={{
                    background: `${scoreColor}22`,
                    color: scoreColor,
                    border: `1px solid ${scoreColor}44`,
                  }}
                >
                  {selectedDistrict.risk_level}
                </span>
                <span className="text-[8px] text-slate-400 block mt-1 font-mono">
                  Confidence: {selectedDistrict.confidence}
                </span>
              </div>
            </div>

            <div className="text-[9px] font-mono text-slate-300 bg-slate-900/60 rounded px-2 py-1 flex items-center justify-between border border-slate-800">
              <span className="flex items-center gap-1 text-slate-400">
                <Clock size={11} className="text-cyan-400" /> PEAK TIME:
              </span>
              <b className="text-slate-200">
                {selectedDistrict.peak_valid_at || "15:00 IST"}
              </b>
            </div>
          </div>
          {/* Arrow pointing down to district centroid */}
          <div
            className="popup-arrow"
            style={{
              width: 0,
              height: 0,
              borderLeft: "6px solid transparent",
              borderRight: "6px solid transparent",
              borderTop: `6px solid ${scoreColor}`,
              margin: "0 auto",
            }}
          />
        </div>
      )}

      {/* Floating Hover Tooltip */}
      {hoverInfo && (
        <div
          className="map-hover-tooltip pointer-events-none"
          style={{
            position: "absolute",
            left: Math.min(hoverInfo.x + 15, (containerRef.current?.clientWidth || 700) - 170),
            top: Math.max(hoverInfo.y - 45, 10),
            background: "rgba(10, 22, 26, 0.94)",
            border: `1px solid ${getScoreColor(hoverInfo.resq_score)}`,
            borderRadius: "4px",
            padding: "6px 10px",
            zIndex: 20,
            boxShadow: "0 4px 14px rgba(0,0,0,0.5)",
            backdropFilter: "blur(4px)",
          }}
        >
          <div style={{ color: "#e5eee9", fontWeight: 700, fontSize: "11px" }}>
            {hoverInfo.district_name.toUpperCase()}
          </div>
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "8px",
              marginTop: "2px",
            }}
          >
            <span
              style={{
                color: getScoreColor(hoverInfo.resq_score),
                fontFamily: "IBM Plex Mono, monospace",
                fontWeight: 700,
                fontSize: "12px",
              }}
            >
              RESQ {hoverInfo.resq_score.toFixed(1)}
            </span>
            <span
              style={{
                fontSize: "8px",
                fontFamily: "IBM Plex Mono, monospace",
                padding: "1px 4px",
                borderRadius: "2px",
                background: "rgba(255,255,255,0.08)",
                color: getScoreColor(hoverInfo.resq_score),
              }}
            >
              {hoverInfo.risk_level}
            </span>
          </div>
        </div>
      )}

      {/* Map Controls */}
      <div className="map-controls" style={{ zIndex: 10 }}>
        <button onClick={handleZoomIn} aria-label="Zoom in" title="Zoom In (+)">
          <Plus size={15} />
        </button>
        <button onClick={handleZoomOut} aria-label="Zoom out" title="Zoom Out (-)">
          <Minus size={15} />
        </button>
        <span className="control-rule" />
        <button
          onClick={handleResetView}
          aria-label="Reset Bihar View"
          title="Fit Bihar Overview"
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
      <div className="map-legend" style={{ zIndex: 10 }}>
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
      <div className="map-footnote pointer-events-none" style={{ zIndex: 10 }}>
        <MousePointer2 size={12} /> PAN · ZOOM · CLICK DISTRICT FOR INTELLIGENCE
      </div>
    </div>
  );
};
