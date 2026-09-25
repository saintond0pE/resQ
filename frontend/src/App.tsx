import React, { useEffect, useState, useCallback, useRef } from 'react';
import { Header } from './components/Header';
import { DistrictMap, DistrictMapHandle } from './components/DistrictMap';
import { DistrictSummaryCard } from './components/DistrictSummaryCard';
import { DistrictIntelligencePanel } from './components/DistrictIntelligencePanel';
import { DistrictSelector } from './components/DistrictSelector';
import { ApiClient } from './services/apiClient';
import {
  DashboardSummaryResponse,
  DistrictDetail,
  DistrictForecastResponse,
  DistrictSummary,
} from './types/api';
import { Flame, AlertTriangle } from 'lucide-react';

export const App: React.FC = () => {
  const mapRef = useRef<DistrictMapHandle>(null);
  const [demoMode, setDemoMode] = useState<boolean>(false);
  const [dashboard, setDashboard] = useState<DashboardSummaryResponse | null>(null);
  const [districts, setDistricts] = useState<DistrictSummary[]>([]);
  const [selectedDistrictId, setSelectedDistrictId] = useState<string>('07_001'); // Default Delhi
  const [selectedDetail, setSelectedDetail] = useState<DistrictDetail | null>(null);
  const [selectedForecast, setSelectedForecast] = useState<DistrictForecastResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [panelLoading, setPanelLoading] = useState<boolean>(false);
  const [panelError, setPanelError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Load overall dashboard & district list
  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [dashRes, distRes] = await Promise.all([
        ApiClient.getDashboardSummary(demoMode),
        ApiClient.getDistricts(undefined, demoMode),
      ]);
      setDashboard(dashRes);
      setDistricts(distRes.districts);

      // If selected district is not in new list, pick first
      if (distRes.districts.length > 0) {
        const exists = distRes.districts.some((d) => d.district_id === selectedDistrictId);
        if (!exists) {
          setSelectedDistrictId(distRes.districts[0].district_id);
        }
      }
    } catch (err: any) {
      setError(err.message || 'Failed to load dashboard data.');
    } finally {
      setLoading(false);
    }
  }, [demoMode, selectedDistrictId]);

  // Load detail & forecast for selected district
  useEffect(() => {
    if (!selectedDistrictId) return;

    let isMounted = true;
    setPanelLoading(true);
    setPanelError(null);

    Promise.all([
      ApiClient.getDistrictDetail(selectedDistrictId, demoMode),
      ApiClient.getDistrictForecast(selectedDistrictId, demoMode),
    ])
      .then(([det, fc]) => {
        if (isMounted) {
          setSelectedDetail(det);
          setSelectedForecast(fc);
        }
      })
      .catch((err) => {
        if (isMounted) {
          setPanelError(err.message || 'Failed to load district intelligence.');
        }
      })
      .finally(() => {
        if (isMounted) setPanelLoading(false);
      });

    return () => {
      isMounted = false;
    };
  }, [selectedDistrictId, demoMode]);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const handleToggleDemoMode = () => {
    setDemoMode((prev) => !prev);
  };

  const handleSelectDistrict = useCallback((districtId: string) => {
    setSelectedDistrictId(districtId);
    mapRef.current?.flyToDistrict(districtId);
  }, []);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col font-sans">
      
      {/* Top Header Navigation */}
      <Header
        demoMode={demoMode}
        onToggleDemoMode={handleToggleDemoMode}
        systemStatus={dashboard?.system_status || 'OPERATIONAL'}
        onRefresh={loadData}
        loading={loading}
      />

      {/* Main Container */}
      <main className="flex-1 p-4 lg:p-6 max-w-7xl mx-auto w-full flex flex-col space-y-6">
        
        {/* Error Banner */}
        {error && (
          <div className="bg-rose-950/80 border border-rose-800 text-rose-300 p-4 rounded-xl flex items-center justify-between text-xs">
            <div className="flex items-center space-x-2">
              <AlertTriangle className="w-4 h-4 text-rose-400" />
              <span>{error}</span>
            </div>
            <button
              onClick={loadData}
              className="px-3 py-1 bg-rose-900 hover:bg-rose-800 rounded text-rose-100 font-semibold"
            >
              Retry
            </button>
          </div>
        )}

        {/* Top Summary Bar */}
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <div className="bg-slate-900/80 border border-slate-800 p-3.5 rounded-xl">
            <span className="text-[10px] text-slate-500 uppercase font-semibold block">Monitored Districts</span>
            <span className="text-xl font-bold text-slate-100">
              {dashboard?.total_districts_monitored ?? districts.length}
            </span>
          </div>

          <div className="bg-slate-900/80 border border-slate-800 p-3.5 rounded-xl">
            <span className="text-[10px] text-slate-500 uppercase font-semibold block">Severe / Extreme Hotspots</span>
            <span className="text-xl font-bold text-rose-400">
              {(dashboard?.risk_distribution?.VERY_HIGH ?? 0) + (dashboard?.risk_distribution?.EXTREME ?? 0)}
            </span>
          </div>

          <div className="bg-slate-900/80 border border-slate-800 p-3.5 rounded-xl">
            <span className="text-[10px] text-slate-500 uppercase font-semibold block">Critical Active Alerts</span>
            <span className="text-xl font-bold text-purple-400">
              {dashboard?.active_alert_counts?.CRITICAL ?? 0}
            </span>
          </div>

          <div className="bg-slate-900/80 border border-slate-800 p-3.5 rounded-xl">
            <span className="text-[10px] text-slate-500 uppercase font-semibold block">Data Mode</span>
            <span className="text-sm font-bold text-amber-400 flex items-center mt-1">
              <span className="w-2 h-2 rounded-full bg-amber-400 mr-1.5 animate-pulse" />
              {demoMode ? 'Deterministic Demo' : 'Live API'}
            </span>
          </div>
        </div>

        {/* Dashboard Shell: Grid Layout */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start flex-1">
          
          {/* Left Column: District List & GIS Map Container (8 Cols on Desktop) */}
          <div className="lg:col-span-7 xl:col-span-8 space-y-4 flex flex-col h-full">
            
            {/* Search Bar & Hotspot Quick Rail Header */}
            <div className="flex items-center justify-between gap-4">
              <div className="flex-1 max-w-sm">
                <DistrictSelector
                  districts={districts}
                  selectedDistrictId={selectedDistrictId}
                  onSelectDistrict={handleSelectDistrict}
                />
              </div>

              <div className="flex items-center space-x-1 text-xs text-slate-400">
                <Flame className="w-4 h-4 text-orange-400" />
                <span className="hidden sm:inline font-medium">Hotspots:</span>
                <span className="text-slate-200 font-semibold">{districts.length} Listed</span>
              </div>
            </div>

            {/* GIS Map Canvas */}
            <div className="flex-1">
              <DistrictMap
                ref={mapRef}
                districts={districts}
                selectedDistrictId={selectedDistrictId}
                onSelectDistrict={handleSelectDistrict}
                demoMode={demoMode}
              />
            </div>

            {/* Hotspots Quick Selection Cards Rail */}
            <div>
              <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">
                Priority District Hotspots
              </h3>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                {districts.slice(0, 3).map((d) => (
                  <DistrictSummaryCard
                    key={d.district_id}
                    district={d}
                    selected={selectedDistrictId === d.district_id}
                    onSelect={handleSelectDistrict}
                  />
                ))}
              </div>
            </div>

          </div>

          {/* Right Column: District Intelligence Panel (4 Cols on Desktop) */}
          <div className="lg:col-span-5 xl:col-span-4 h-full min-h-[600px]">
            <DistrictIntelligencePanel
              detail={selectedDetail}
              forecast={selectedForecast}
              loading={panelLoading}
              error={panelError}
            />
          </div>

        </div>

      </main>

      {/* Footer */}
      <footer className="border-t border-slate-800/80 bg-slate-950 py-3 text-center text-xs text-slate-500">
        resQ Heatwave Early Warning System · Prototype Push Prompt 3 (GIS Intelligence Layer)
      </footer>

    </div>
  );
};
