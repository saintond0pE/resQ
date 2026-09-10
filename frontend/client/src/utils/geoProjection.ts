export interface BoundingBox {
  minLon: number;
  maxLon: number;
  minLat: number;
  maxLat: number;
}

// Bihar bounding box defaults
export const BIHAR_BOUNDS: BoundingBox = {
  minLon: 83.3,
  maxLon: 88.3,
  minLat: 24.2,
  maxLat: 27.6,
};

export function projectCoord(
  lon: number,
  lat: number,
  width: number,
  height: number,
  padding: number = 20,
  bounds: BoundingBox = BIHAR_BOUNDS,
  zoom: number = 1,
  panX: number = 0,
  panY: number = 0
): [number, number] {
  const lonSpan = bounds.maxLon - bounds.minLon;
  const latSpan = bounds.maxLat - bounds.minLat;

  const rawX = ((lon - bounds.minLon) / lonSpan) * (width - 2 * padding) + padding;
  // Latitude goes upwards, SVG Y goes downwards
  const rawY = ((bounds.maxLat - lat) / latSpan) * (height - 2 * padding) + padding;

  const centerX = width / 2;
  const centerY = height / 2;

  const x = (rawX - centerX) * zoom + centerX + panX;
  const y = (rawY - centerY) * zoom + centerY + panY;

  return [Math.round(x * 10) / 10, Math.round(y * 10) / 10];
}

export function geometryToSvgPath(
  geometry: any,
  width: number,
  height: number,
  padding: number = 20,
  bounds: BoundingBox = BIHAR_BOUNDS,
  zoom: number = 1,
  panX: number = 0,
  panY: number = 0
): string {
  if (!geometry || !geometry.coordinates) return "";

  const renderRing = (ring: number[][]) => {
    return ring
      .map((pt, idx) => {
        const [x, y] = projectCoord(
          pt[0],
          pt[1],
          width,
          height,
          padding,
          bounds,
          zoom,
          panX,
          panY
        );
        return `${idx === 0 ? "M" : "L"} ${x} ${y}`;
      })
      .join(" ") + " Z";
  };

  if (geometry.type === "Polygon") {
    return geometry.coordinates.map(renderRing).join(" ");
  } else if (geometry.type === "MultiPolygon") {
    return geometry.coordinates
      .map((polygon: number[][][]) => polygon.map(renderRing).join(" "))
      .join(" ");
  }

  return "";
}

export function getScoreColor(score: number): string {
  if (score >= 85) return "#d83a24"; // EXTREME - deep red/crimson
  if (score >= 70) return "#ff5a1f"; // VERY HIGH - vivid red-orange
  if (score >= 50) return "#ff8c2a"; // HIGH - orange
  if (score >= 25) return "#ffc857"; // MODERATE - yellow/amber
  return "#58b98d";                  // LOW - cool green
}

export function getScoreRiskClass(score: number): "EXTREME" | "VERY HIGH" | "HIGH" | "MODERATE" | "LOW" {
  if (score >= 85) return "EXTREME";
  if (score >= 70) return "VERY HIGH";
  if (score >= 50) return "HIGH";
  if (score >= 25) return "MODERATE";
  return "LOW";
}
