// Allow importing .geojson files as JSON modules
declare module '*.geojson' {
  const value: GeoJSON.FeatureCollection;
  export default value;
}
