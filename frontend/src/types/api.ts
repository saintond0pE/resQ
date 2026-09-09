/**
 * Data contracts matching Prompt 1 REST API schemas.
 */

export type RiskBand = 'LOW' | 'MODERATE' | 'HIGH' | 'VERY_HIGH' | 'EXTREME';
export type ConfidenceLevel = 'HIGH' | 'MODERATE' | 'LOW' | 'INSUFFICIENT';
export type AlertLevel = 'NONE' | 'ADVISORY' | 'WATCH' | 'WARNING' | 'SEVERE_WARNING';
export type PriorityLevel = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';

export interface DistrictSummary {
  district_id: string;
  district_name: string;
  state_id: string;
  state_name: string;
  latitude: number;
  longitude: number;
  resq_score: number;
  risk_level: RiskBand;
  confidence: ConfidenceLevel;
  current_status?: string;
  peak_risk_score?: number;
  peak_valid_at?: string;
  time_to_peak_hours?: number;
  alert_level?: AlertLevel;
  alert_priority?: PriorityLevel;
}

export interface DistrictListResponse {
  demo_mode: boolean;
  total_districts: number;
  districts: DistrictSummary[];
}

export interface DistrictDetail {
  demo_mode: boolean;
  district_id: string;
  district_name: string;
  state_name: string;
  identity: {
    district_id: string;
    district_name: string;
    state_id: string;
    state_name: string;
    latitude: number;
    longitude: number;
  };
  risk: {
    resq_score: number;
    risk_level: RiskBand;
    confidence: ConfidenceLevel;
    priority: PriorityLevel;
  };
  thermal: {
    temperature: number;
    relative_humidity: number;
    wind_speed: number;
    apparent_temperature?: number;
    heat_index?: number;
    wbgt?: number;
    utci?: number;
    mrt?: number;
  };
  temporal: {
    peak_risk: number;
    peak_valid_at: string;
    time_to_peak_hours: number;
    dangerous_window: string;
    persistence: string;
    escalation_trend: string;
    nighttime_recovery: string;
    nighttime_min_temp?: number;
  };
  historical: {
    anomaly: string;
    baseline_mean: number;
    historical_extreme: number;
    classification: string;
    historical_note?: string;
  };
  explainability: {
    primary_drivers: string[];
    secondary_drivers: string[];
    contextual_notes?: string;
  };
  action: {
    citizen_recommendations: string[];
    authority_recommendations: string[];
    health_recommendations: string[];
  };
  alert: {
    alert_level: AlertLevel;
    alert_status: string;
    priority: PriorityLevel;
    reason: string;
  };
}

export interface ForecastTimePoint {
  valid_time: string;
  forecast_valid_at: string;
  retrieved_at?: string;
  lineage_type?: string;
  temperature?: number;
  relative_humidity?: number;
  wind_speed?: number;
  apparent_temperature?: number;
  utci?: number;
  wbgt?: number;
  heat_index?: number;
  resq_score: number;
  risk_class: RiskBand;
  confidence: ConfidenceLevel;
}

export interface DistrictForecastResponse {
  demo_mode: boolean;
  district_id: string;
  district_name: string;
  state_name: string;
  total_points: number;
  forecast_hours: number;
  retrieved_at?: string;
  sequence: ForecastTimePoint[];
}

export interface AlertTrigger {
  type: string;
  detail: string;
}

export interface OperationalAlertItem {
  alert_id: string;
  district_id: string;
  district_name: string;
  state_id?: string;
  state_name: string;
  alert_level: AlertLevel;
  priority: PriorityLevel;
  status: string;
  reason: string;
  triggers: AlertTrigger[];
  primary_drivers: string[];
  valid_from: string;
  valid_until?: string;
  confidence: ConfidenceLevel;
  recommended_actions: string[];
}

export interface AlertListResponse {
  demo_mode: boolean;
  total_alerts: number;
  alerts: OperationalAlertItem[];
}

export interface DashboardSummaryResponse {
  system_status: string;
  demo_mode: boolean;
  updated_at: string;
  total_districts_monitored: number;
  analyzed_districts_count: number;
  risk_distribution: Record<RiskBand, number>;
  active_alert_counts: Record<PriorityLevel, number>;
  top_hotspots: DistrictSummary[];
}
