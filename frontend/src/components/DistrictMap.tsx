import {
  useEffect,
  useRef,
  useState,
  forwardRef,
  useImperativeHandle,
} from 'react';
import * as maplibregl from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';
import centroid from '@turf/centroid';
import { DistrictSummary } from '../types/api';
import { MapTooltip, TooltipData } from './MapTooltip';
import { MapLegend } from './MapLegend';
import { RISK_FILL_COLOR_EXPRESSION } from '../utils/riskColors';

// Vite's raw asset query preserves the repository's single production boundary file.
import districtsGeoJsonRaw from '../../../data/india_districts.geojson?raw';

const districtsGeoJson = JSON.parse(districtsGeoJsonRaw) as GeoJSON.FeatureCollection;

/* ------------------------------------------------------------------ */
/*  Constants                                                          */
/* ------------------------------------------------------------------ */

const INDIA_CENTER: [number, number] = [78.9629, 22.5937];
const INDIA_ZOOM = 4;
const DISTRICT_ZOOM = 8;

const SOURCE_ID = 'resq-districts';
const FILL_LAYER_ID = 'districts-fill';
const LINE_LAYER_ID = 'districts-line';
const HIGHLIGHT_LAYER_ID = 'districts-highlight';

/* ------------------------------------------------------------------ */
/*  Public handle exposed to parent via ref                            */
/* ------------------------------------------------------------------ */

export interface DistrictMapHandle {
  /** Fly to a district by its district_id */
  flyToDistrict: (districtId: string) => void;
}

/* ------------------------------------------------------------------ */
/*  Props                                                              */
/* ------------------------------------------------------------------ */

interface DistrictMapProps {
  /** Array of backend district summaries (used to enrich GeoJSON features) */
  districts: DistrictSummary[];
  /** Currently-selected district_id */
  selectedDistrictId?: string;
  /** Callback when a district polygon is clicked */
  onSelectDistrict?: (id: string) => void;
  /** Whether the system is running in demo mode */
  demoMode?: boolean;
}

/* ------------------------------------------------------------------ */
/*  Helpers                                                            */
/* ------------------------------------------------------------------ */

/**
 * Build a district_id from GeoJSON feature properties, mirroring
 * the Python `load_boundaries.py` logic:
 *   - if st_code AND dt_code exist → `{st_code}_{dt_code}`
 *   - else → `{st_nm}_{district}` with spaces replaced by underscores
 */
function featureDistrictId(props: Record<string, any>): string {
  const stCode = props.st_code;
  const dtCode = props.dt_code;
  if (stCode && dtCode) {
    return `${stCode}_${dtCode}`;
  }
  const stName = (props.st_nm ?? '').replace(/ /g, '_');
  const dtName = (props.district ?? '').replace(/ /g, '_');
  return `${stName}_${dtName}`;
}

function featureDistrictIdAliases(props: Record<string, any>): string[] {
  const stCode = props.st_code;
  const dtCode = props.dt_code;
  if (stCode && dtCode) {
    return [
      `${stCode}_${dtCode}`,
      `${String(stCode).padStart(2, '0')}_${String(dtCode).padStart(3, '0')}`,
    ];
  }
  return [];
}

/**
 * Merge backend district data into a deep-cloned copy of the static GeoJSON.
 * Adds `district_id`, `risk_level`, `resq_score`, `district_name`, `state_name`
 * to each Feature's properties so MapLibre expressions can read them.
 */
function enrichGeoJson(
  geojson: GeoJSON.FeatureCollection,
  districts: DistrictSummary[],
): GeoJSON.FeatureCollection {
  const lookup = new Map<string, DistrictSummary>();
  const nameLookup = new Map<string, DistrictSummary>();
  for (const d of districts) {
    lookup.set(d.district_id, d);
    nameLookup.set(`${d.state_name.toLowerCase()}_${d.district_name.toLowerCase()}`, d);
  }

  const enrichedFeatures = geojson.features.map((feature) => {
    const props = feature.properties ?? {};
    const id = featureDistrictId(props);
    const match =
      lookup.get(id) ??
      featureDistrictIdAliases(props).map((alias) => lookup.get(alias)).find(Boolean) ??
      nameLookup.get(
        `${String(props.st_nm ?? '').toLowerCase()}_${String(props.district ?? '').toLowerCase()}`,
      );

    return {
      ...feature,
      properties: {
        ...props,
        district_id: match?.district_id ?? id,
        risk_level: match?.risk_level ?? null,
        resq_score: match?.resq_score ?? null,
        district_name: match?.district_name ?? props.district ?? 'Unknown',
        state_name: match?.state_name ?? props.st_nm ?? 'Unknown',
      },
    };
  });

  return { ...geojson, features: enrichedFeatures };
}

/* ------------------------------------------------------------------ */
/*  Component                                                          */
/* ------------------------------------------------------------------ */

export const DistrictMap = forwardRef<DistrictMapHandle, DistrictMapProps>(
  ({ districts, selectedDistrictId, onSelectDistrict, demoMode }, ref) => {
    const containerRef = useRef<HTMLDivElement>(null);
    const mapRef = useRef<maplibregl.Map | null>(null);
    const districtsRef = useRef(districts);
    const [tooltip, setTooltip] = useState<TooltipData | null>(null);
    const hoveredFeatureId = useRef<string | null>(null);

    districtsRef.current = districts;

    // ----------------------------------------------------------
    //  Expose imperative handle (flyToDistrict)
    // ----------------------------------------------------------
    useImperativeHandle(ref, () => ({
      flyToDistrict(districtId: string) {
        const map = mapRef.current;
        if (!map) return;

        const source = map.getSource(SOURCE_ID) as maplibregl.GeoJSONSource | undefined;
        if (!source) return;

        // Get the internal data – walk the enriched GeoJSON
        const enriched = enrichGeoJson(
          districtsGeoJson as unknown as GeoJSON.FeatureCollection,
          districtsRef.current,
        );
        const feature = enriched.features.find(
          (f) => f.properties?.district_id === districtId,
        );
        if (!feature) return;

        try {
          const center = centroid(feature as GeoJSON.Feature<GeoJSON.Polygon | GeoJSON.MultiPolygon>);
          const [lng, lat] = center.geometry.coordinates;
          map.flyTo({ center: [lng, lat], zoom: DISTRICT_ZOOM, duration: 1200 });
        } catch {
          // Centroid calculation failed — do nothing
        }
      },
    }));

    // ----------------------------------------------------------
    //  Initialise the map (once)
    // ----------------------------------------------------------
    useEffect(() => {
      if (!containerRef.current || mapRef.current) return;

      const map = new maplibregl.Map({
        container: containerRef.current,
        style: {
          version: 8,
          name: 'resq-base',
          sources: {
            'osm-tiles': {
              type: 'raster',
              tiles: [
                'https://a.tile.openstreetmap.org/{z}/{x}/{y}.png',
                'https://b.tile.openstreetmap.org/{z}/{x}/{y}.png',
              ],
              tileSize: 256,
              attribution: '&copy; OpenStreetMap contributors',
            },
          },
          layers: [
            {
              id: 'osm-base',
              type: 'raster',
              source: 'osm-tiles',
              paint: {
                'raster-saturation': -0.7,
                'raster-brightness-max': 0.35,
              },
            },
          ],
        },
        center: INDIA_CENTER,
        zoom: INDIA_ZOOM,
        maxBounds: [
          [60, 5],   // SW
          [100, 40],  // NE
        ],
        attributionControl: false,
      });

      map.addControl(new maplibregl.NavigationControl({ showCompass: true }), 'top-right');
      map.addControl(
        new maplibregl.AttributionControl({ compact: true }),
        'bottom-left',
      );

      map.on('load', () => {
        // Add the district GeoJSON source
        const enriched = enrichGeoJson(
          districtsGeoJson as unknown as GeoJSON.FeatureCollection,
          districtsRef.current,
        );

        map.addSource(SOURCE_ID, {
          type: 'geojson',
          data: enriched,
          generateId: true,
        });

        // Fill layer – risk-band colours
        map.addLayer({
          id: FILL_LAYER_ID,
          type: 'fill',
          source: SOURCE_ID,
          paint: {
            'fill-color': RISK_FILL_COLOR_EXPRESSION as any,
            'fill-opacity': [
              'case',
              ['boolean', ['feature-state', 'hover'], false],
              0.75,
              0.55,
            ],
          },
        });

        // Border lines
        map.addLayer({
          id: LINE_LAYER_ID,
          type: 'line',
          source: SOURCE_ID,
          paint: {
            'line-color': '#475569',
            'line-width': 0.5,
          },
        });

        // Highlight outline for selected district
        map.addLayer({
          id: HIGHLIGHT_LAYER_ID,
          type: 'line',
          source: SOURCE_ID,
          paint: {
            'line-color': '#f43f5e',
            'line-width': 3,
          },
          filter: ['==', ['get', 'district_id'], ''],
        });

        // ---- Hover interaction ----
        map.on('mousemove', FILL_LAYER_ID, (e: any) => {
          map.getCanvas().style.cursor = 'pointer';

          if (e.features && e.features.length > 0) {
            const feat = e.features[0];
            const props = feat.properties ?? {};

            // Clear previous hover state
            if (hoveredFeatureId.current !== null) {
              map.setFeatureState(
                { source: SOURCE_ID, id: Number(hoveredFeatureId.current) },
                { hover: false },
              );
            }

            hoveredFeatureId.current = String(feat.id);
            map.setFeatureState(
              { source: SOURCE_ID, id: feat.id as number },
              { hover: true },
            );

            setTooltip({
              x: e.point.x,
              y: e.point.y,
              districtName: props.district_name ?? props.district ?? 'Unknown',
              stateName: props.state_name ?? props.st_nm ?? '',
              resqScore: props.resq_score != null ? Number(props.resq_score) : null,
              riskLevel: props.risk_level ?? null,
            });
          }
        });

        map.on('mouseleave', FILL_LAYER_ID, () => {
          map.getCanvas().style.cursor = '';
          if (hoveredFeatureId.current !== null) {
            map.setFeatureState(
              { source: SOURCE_ID, id: Number(hoveredFeatureId.current) },
              { hover: false },
            );
            hoveredFeatureId.current = null;
          }
          setTooltip(null);
        });

        // ---- Click interaction ----
        map.on('click', FILL_LAYER_ID, (e) => {
          if (e.features && e.features.length > 0) {
            const props = e.features[0].properties ?? {};
            const id = props.district_id;
            if (id && onSelectDistrict) {
              onSelectDistrict(id);
            }
          }
        });
      });

      mapRef.current = map;

      // Cleanup on unmount
      return () => {
        map.remove();
        mapRef.current = null;
      };
      // eslint-disable-next-line react-hooks/exhaustive-deps
    }, []); // initialise once

    // ----------------------------------------------------------
    //  Update GeoJSON source when districts data changes
    // ----------------------------------------------------------
    useEffect(() => {
      const map = mapRef.current;
      if (!map) return;

      const updateSource = () => {
        const source = map.getSource(SOURCE_ID) as maplibregl.GeoJSONSource | undefined;
        if (!source) return;

        const enriched = enrichGeoJson(
          districtsGeoJson as unknown as GeoJSON.FeatureCollection,
          districts,
        );
        source.setData(enriched);
      };

      if (map.isStyleLoaded()) {
        updateSource();
      } else {
        map.once('idle', updateSource);
      }
    }, [districts]);

    // ----------------------------------------------------------
    //  Update highlight filter when selected district changes
    // ----------------------------------------------------------
    useEffect(() => {
      const map = mapRef.current;
      if (!map || !map.isStyleLoaded()) return;

      if (map.getLayer(HIGHLIGHT_LAYER_ID)) {
        map.setFilter(HIGHLIGHT_LAYER_ID, [
          '==',
          ['get', 'district_id'],
          selectedDistrictId ?? '',
        ]);
      }
    }, [selectedDistrictId]);

    // ----------------------------------------------------------
    //  Responsive resize
    // ----------------------------------------------------------
    useEffect(() => {
      const handleResize = () => {
        mapRef.current?.resize();
      };
      window.addEventListener('resize', handleResize);
      return () => window.removeEventListener('resize', handleResize);
    }, []);

    // ----------------------------------------------------------
    //  Render
    // ----------------------------------------------------------
    return (
      <div className="relative w-full h-[540px] lg:h-full min-h-[460px] rounded-xl overflow-hidden border border-slate-800 shadow-inner">
        {/* Map Canvas */}
        <div ref={containerRef} className="absolute inset-0" />

        {/* Tooltip (positioned absolutely within container) */}
        <MapTooltip data={tooltip} />

        {/* Legend – bottom right */}
        <div className="absolute bottom-3 right-3 z-10 pointer-events-none">
          <MapLegend />
        </div>

        {/* Demo / Live badge – top left */}
        <div className="absolute top-3 left-3 z-10">
          <div
            className={`flex items-center space-x-1.5 px-2.5 py-1 rounded-md text-[10px] font-semibold uppercase tracking-wider border backdrop-blur-md shadow ${
              demoMode
                ? 'bg-amber-950/80 border-amber-700/60 text-amber-300'
                : 'bg-emerald-950/80 border-emerald-700/60 text-emerald-300'
            }`}
          >
            <span
              className={`w-1.5 h-1.5 rounded-full ${
                demoMode ? 'bg-amber-400 animate-pulse' : 'bg-emerald-400'
              }`}
            />
            <span>{demoMode ? 'Demo Mode' : 'Live API'}</span>
          </div>
        </div>
      </div>
    );
  },
);

DistrictMap.displayName = 'DistrictMap';
