import { BIHAR_DISTRICTS, DistrictDetailData } from "../data/biharDemoData";
import {
  DistrictDetail,
  DistrictForecast,
  DistrictSummary,
  ForecastPoint,
  OperationalAlert,
  RiskLevel,
} from "../types/resq";

const API_BASE_URL = "/api";

function formatRiskLevel(code: string): RiskLevel {
  const normalized = code.replace("_", " ").toUpperCase();
  if (normalized === "EXTREME") return "EXTREME";
  if (normalized === "VERY HIGH") return "VERY HIGH";
  if (normalized === "HIGH") return "HIGH";
  if (normalized === "MODERATE") return "MODERATE";
  return "LOW";
}

function mapDetailDataToSummary(d: DistrictDetailData): DistrictSummary {
  return {
    district_id: d.district_id,
    district_name: d.district_name,
    state_id: d.state_id,
    state_name: d.state_name,
    latitude: d.latitude,
    longitude: d.longitude,
    resq_score: d.resq_score,
    risk_level: formatRiskLevel(d.risk_level),
    confidence: d.confidence,
    current_status: d.current_status,
    peak_risk_score: d.peak_risk_score,
    peak_valid_at: d.peak_valid_at,
    time_to_peak_hours: d.time_to_peak_hours,
    alert_level: d.alert_level,
    alert_priority: d.alert_priority,
  };
}

function mapDetailDataToDetail(d: DistrictDetailData): DistrictDetail {
  return {
    district_id: d.district_id,
    district_name: d.district_name,
    state_id: d.state_id,
    state_name: d.state_name,
    latitude: d.latitude,
    longitude: d.longitude,
    resq_score: d.resq_score,
    risk_level: formatRiskLevel(d.risk_level),
    confidence: d.confidence,
    priority: d.alert_priority,
    thermal: d.thermal,
    temporal: d.temporal,
    historical: d.historical,
    drivers: d.drivers,
    actions: d.actions,
    alert_level: d.alert_level,
    alert_status: "ACTIVE",
    alert_reason: `Elevated RESQ score (${d.resq_score}) in ${d.district_name}`,
  };
}

export async function fetchDistricts(): Promise<DistrictSummary[]> {
  try {
    const res = await fetch(`${API_BASE_URL}/districts?state_id=10`);
    if (res.ok) {
      const json = await res.json();
      if (json.districts && json.districts.length > 0) {
        return json.districts.map((d: any) => ({
          ...d,
          risk_level: formatRiskLevel(d.risk_level),
        }));
      }
    }
  } catch (err) {
    // API offline or unreachable, fall back to local Bihar data
  }
  return BIHAR_DISTRICTS.map(mapDetailDataToSummary);
}

export async function fetchDistrictDetail(
  districtNameOrId: string
): Promise<DistrictDetail> {
  const match = BIHAR_DISTRICTS.find(
    (d) =>
      d.district_id === districtNameOrId ||
      d.district_name.toLowerCase() === districtNameOrId.toLowerCase()
  );

  if (match) {
    try {
      const res = await fetch(
        `${API_BASE_URL}/district/${encodeURIComponent(match.district_id)}`
      );
      if (res.ok) {
        const json = await res.json();
        return {
          district_id: json.district_id || match.district_id,
          district_name: json.district_name || match.district_name,
          state_id: match.state_id,
          state_name: match.state_name,
          latitude: match.latitude,
          longitude: match.longitude,
          resq_score: json.risk?.resq_score ?? match.resq_score,
          risk_level: formatRiskLevel(json.risk?.risk_level || match.risk_level),
          confidence: json.risk?.confidence || match.confidence,
          priority: json.risk?.priority || match.alert_priority,
          thermal: json.thermal || match.thermal,
          temporal: json.temporal || match.temporal,
          historical: json.historical || match.historical,
          drivers: json.explainability?.primary_drivers || match.drivers,
          actions: {
            citizen: json.action?.citizen_recommendations || match.actions.citizen,
            workers: match.actions.workers,
            authority: json.action?.authority_recommendations || match.actions.authority,
            health: json.action?.health_recommendations || match.actions.health,
          },
          alert_level: json.alert?.alert_level || match.alert_level,
          alert_status: json.alert?.alert_status || "ACTIVE",
          alert_reason: json.alert?.reason || `RESQ score ${match.resq_score}`,
        };
      }
    } catch (err) {
      // Fall back
    }
    return mapDetailDataToDetail(match);
  }

  // Fallback default (Patna)
  const defaultPatna = BIHAR_DISTRICTS.find((d) => d.district_name === "Patna") || BIHAR_DISTRICTS[0];
  return mapDetailDataToDetail(defaultPatna);
}

export async function fetchDistrictForecast(
  districtNameOrId: string
): Promise<ForecastPoint[]> {
  const match = BIHAR_DISTRICTS.find(
    (d) =>
      d.district_id === districtNameOrId ||
      d.district_name.toLowerCase() === districtNameOrId.toLowerCase()
  ) || BIHAR_DISTRICTS[0];

  try {
    const res = await fetch(
      `${API_BASE_URL}/district/${encodeURIComponent(match.district_id)}/forecast`
    );
    if (res.ok) {
      const json = await res.json();
      if (json.sequence && json.sequence.length > 0) {
        return json.sequence.map((p: any) => ({
          ...p,
          risk_class: formatRiskLevel(p.risk_class || p.risk_level),
        }));
      }
    }
  } catch (err) {
    // API fallback
  }

  // Generate deterministic forecast sequence for Bihar district
  const points: ForecastPoint[] = [];
  const baseResq = match.resq_score;
  const baseTemp = match.thermal.temperature;
  const hours = [6, 10, 15, 19, 22, 28, 34, 39, 44, 48];

  for (let i = 0; i < hours.length; i++) {
    const h = hours[i];
    const diurnal = Math.sin(((h - 6) * Math.PI) / 12);
    const scoreVar = diurnal * 12;
    const tempVar = diurnal * 4.5;
    const currentScore = Math.max(0, Math.min(100, Math.round(baseResq + scoreVar)));

    let riskClass: RiskLevel = "LOW";
    if (currentScore >= 85) riskClass = "EXTREME";
    else if (currentScore >= 70) riskClass = "VERY HIGH";
    else if (currentScore >= 50) riskClass = "HIGH";
    else if (currentScore >= 25) riskClass = "MODERATE";

    const validTimeStr = `${String(h % 24).padStart(2, "0")}:00 IST`;

    points.push({
      valid_time: validTimeStr,
      forecast_valid_at: validTimeStr,
      temperature: Math.round((baseTemp + tempVar) * 10) / 10,
      relative_humidity: match.thermal.relative_humidity,
      wind_speed: match.thermal.wind_speed,
      apparent_temperature: Math.round((match.thermal.apparent_temperature + tempVar) * 10) / 10,
      utci: Math.round((match.thermal.utci + tempVar) * 10) / 10,
      wbgt: match.thermal.wbgt,
      heat_index: match.thermal.heat_index,
      resq_score: currentScore,
      risk_class: riskClass,
      confidence: "HIGH",
    });
  }

  return points;
}

export async function fetchOperationalAlerts(): Promise<OperationalAlert[]> {
  try {
    const res = await fetch(`${API_BASE_URL}/alerts`);
    if (res.ok) {
      const json = await res.json();
      if (json.alerts && json.alerts.length > 0) {
        return json.alerts;
      }
    }
  } catch (err) {
    // Fall back
  }

  // Fallback generated alert list from BIHAR_DISTRICTS
  return BIHAR_DISTRICTS.filter((d) => d.resq_score >= 50).map((d) => ({
    alert_id: `ALT-BIHAR-${d.district_id}`,
    district_id: d.district_id,
    district_name: d.district_name,
    state_name: "Bihar",
    alert_level: d.alert_level,
    priority: d.alert_priority,
    status: "ACTIVE",
    reason: `Elevated RESQ heat risk score (${d.resq_score}/100) in ${d.district_name}`,
    primary_drivers: d.drivers,
    valid_from: "06:00 IST",
    valid_until: "22:00 IST",
    confidence: d.confidence,
    recommended_actions: d.actions.citizen,
  }));
}
