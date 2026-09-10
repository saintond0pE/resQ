export type RiskLevel = "EXTREME" | "VERY HIGH" | "HIGH" | "MODERATE" | "LOW";
export type RiskLevelCode = "EXTREME" | "VERY_HIGH" | "HIGH" | "MODERATE" | "LOW";

export interface DistrictSummary {
  district_id: string;
  district_name: string;
  state_id: string;
  state_name: string;
  latitude: number;
  longitude: number;
  resq_score: number;
  risk_level: RiskLevel;
  confidence: string;
  current_status: string;
  peak_risk_score: number;
  peak_valid_at: string;
  time_to_peak_hours: number;
  alert_level: string;
  alert_priority: string;
}

export interface ThermalMetrics {
  temperature: number;
  relative_humidity: number;
  wind_speed: number;
  apparent_temperature: number;
  heat_index: number;
  wbgt: number;
  utci: number;
  mrt: number;
}

export interface TemporalMetrics {
  peak_risk: number;
  peak_valid_at: string;
  time_to_peak_hours: number;
  dangerous_window: string;
  persistence: string;
  escalation_trend: string;
  nighttime_recovery: string;
  nighttime_min_temp: number;
}

export interface HistoricalMetrics {
  anomaly: string;
  baseline_mean: number;
  historical_extreme: number;
  classification: string;
  historical_note: string;
}

export interface ActionPlaybook {
  citizen: string[];
  workers: string[];
  authority: string[];
  health: string[];
}

export interface DistrictDetail {
  district_id: string;
  district_name: string;
  state_id: string;
  state_name: string;
  latitude: number;
  longitude: number;
  resq_score: number;
  risk_level: RiskLevel;
  confidence: string;
  priority: string;
  thermal: ThermalMetrics;
  temporal: TemporalMetrics;
  historical: HistoricalMetrics;
  drivers: string[];
  actions: ActionPlaybook;
  alert_level: string;
  alert_status: string;
  alert_reason: string;
}

export interface ForecastPoint {
  valid_time: string;
  forecast_valid_at: string;
  temperature: number;
  relative_humidity: number;
  wind_speed: number;
  apparent_temperature: number;
  utci: number;
  wbgt: number;
  heat_index: number;
  resq_score: number;
  risk_class: RiskLevel;
  confidence: string;
}

export interface DistrictForecast {
  district_id: string;
  district_name: string;
  state_name: string;
  total_points: number;
  forecast_hours: number;
  sequence: ForecastPoint[];
}

export interface OperationalAlert {
  alert_id: string;
  district_id: string;
  district_name: string;
  state_name: string;
  alert_level: string;
  priority: string;
  status: string;
  reason: string;
  primary_drivers: string[];
  valid_from: string;
  valid_until?: string;
  confidence: string;
  recommended_actions: string[];
}
