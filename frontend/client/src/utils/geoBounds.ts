/**
 * Utility functions for computing bounding boxes and centroids of GeoJSON geometries.
 */

export type LngLat = [number, number];
export type LngLatBounds = [LngLat, LngLat]; // [[minLng, minLat], [maxLng, maxLat]]

export const BIHAR_MAP_BOUNDS: LngLatBounds = [
  [83.3, 24.2], // SW [lng, lat]
  [88.3, 27.6], // NE [lng, lat]
];

/**
 * Calculates the bounding box of a GeoJSON Polygon or MultiPolygon geometry.
 * Returns [[minLng, minLat], [maxLng, maxLat]].
 */
export function getGeometryBounds(geometry: any): LngLatBounds | null {
  if (!geometry || !geometry.coordinates) return null;

  let minLng = Infinity;
  let maxLng = -Infinity;
  let minLat = Infinity;
  let maxLat = -Infinity;

  const processCoord = (coord: number[]) => {
    if (coord && coord.length >= 2) {
      const lng = coord[0];
      const lat = coord[1];
      if (lng < minLng) minLng = lng;
      if (lng > maxLng) maxLng = lng;
      if (lat < minLat) minLat = lat;
      if (lat > maxLat) maxLat = lat;
    }
  };

  if (geometry.type === "Polygon") {
    geometry.coordinates.forEach((ring: number[][]) => {
      ring.forEach(processCoord);
    });
  } else if (geometry.type === "MultiPolygon") {
    geometry.coordinates.forEach((poly: number[][][]) => {
      poly.forEach((ring: number[][]) => {
        ring.forEach(processCoord);
      });
    });
  } else {
    return null;
  }

  if (minLng === Infinity || minLat === Infinity) return null;

  return [
    [minLng, minLat],
    [maxLng, maxLat],
  ];
}

/**
 * Calculates the center point of a GeoJSON Polygon or MultiPolygon geometry.
 */
export function getGeometryCentroid(geometry: any): LngLat | null {
  const bounds = getGeometryBounds(geometry);
  if (!bounds) return null;

  const [[minLng, minLat], [maxLng, maxLat]] = bounds;
  return [(minLng + maxLng) / 2, (minLat + maxLat) / 2];
}
