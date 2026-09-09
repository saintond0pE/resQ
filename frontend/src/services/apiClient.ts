import {
  AlertListResponse,
  DashboardSummaryResponse,
  DistrictDetail,
  DistrictForecastResponse,
  DistrictListResponse,
} from '../types/api';

const API_BASE_URL = '/api';

export class ApiClient {
  /**
   * Fetch Dashboard Summary overview.
   */
  static async getDashboardSummary(demo?: boolean): Promise<DashboardSummaryResponse> {
    const url = new URL(`${API_BASE_URL}/dashboard`, window.location.origin);
    if (demo !== undefined) url.searchParams.set('demo', String(demo));
    const res = await fetch(url.toString());
    if (!res.ok) throw new Error(`Dashboard API error: ${res.statusText}`);
    return res.json();
  }

  /**
   * Fetch District List summaries for map and search views.
   */
  static async getDistricts(stateId?: string, demo?: boolean): Promise<DistrictListResponse> {
    const url = new URL(`${API_BASE_URL}/districts`, window.location.origin);
    if (stateId) url.searchParams.set('state_id', stateId);
    if (demo !== undefined) url.searchParams.set('demo', String(demo));
    const res = await fetch(url.toString());
    if (!res.ok) throw new Error(`Districts API error: ${res.statusText}`);
    return res.json();
  }

  /**
   * Fetch District Detail panel breakdown.
   */
  static async getDistrictDetail(districtId: string, demo?: boolean): Promise<DistrictDetail> {
    const url = new URL(`${API_BASE_URL}/district/${districtId}`, window.location.origin);
    if (demo !== undefined) url.searchParams.set('demo', String(demo));
    const res = await fetch(url.toString());
    if (!res.ok) throw new Error(`District detail error: ${res.statusText}`);
    return res.json();
  }

  /**
   * Fetch District Forecast 120-hour timeline sequence.
   */
  static async getDistrictForecast(districtId: string, demo?: boolean): Promise<DistrictForecastResponse> {
    const url = new URL(`${API_BASE_URL}/district/${districtId}/forecast`, window.location.origin);
    if (demo !== undefined) url.searchParams.set('demo', String(demo));
    const res = await fetch(url.toString());
    if (!res.ok) throw new Error(`District forecast error: ${res.statusText}`);
    return res.json();
  }

  /**
   * Fetch Operational Alerts list.
   */
  static async getAlerts(districtId?: string, alertLevel?: string, demo?: boolean): Promise<AlertListResponse> {
    const url = new URL(`${API_BASE_URL}/alerts`, window.location.origin);
    if (districtId) url.searchParams.set('district_id', districtId);
    if (alertLevel) url.searchParams.set('alert_level', alertLevel);
    if (demo !== undefined) url.searchParams.set('demo', String(demo));
    const res = await fetch(url.toString());
    if (!res.ok) throw new Error(`Alerts API error: ${res.statusText}`);
    return res.json();
  }
}
