import React from 'react';
import { Thermometer, Clock, AlertTriangle, FileText, UserCheck, CheckCircle, HelpCircle, Sun, Flame } from 'lucide-react';
import { DistrictDetail, DistrictForecastResponse } from '../types/api';
import { ResqScoreGauge } from './ResqScoreGauge';
import { RiskBadge } from './RiskBadge';

interface DistrictIntelligencePanelProps {
  detail: DistrictDetail | null;
  forecast: DistrictForecastResponse | null;
  loading?: boolean;
  error?: string | null;
}

export const DistrictIntelligencePanel: React.FC<DistrictIntelligencePanelProps> = ({
  detail,
  forecast,
  loading = false,
  error = null,
}) => {
  if (loading) {
    return (
      <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-6 h-full flex flex-col items-center justify-center text-center animate-pulse">
        <div className="w-12 h-12 rounded-full bg-slate-800 mb-3" />
        <div className="h-4 w-36 bg-slate-800 rounded mb-2" />
        <div className="h-3 w-48 bg-slate-800 rounded" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-6 h-full flex flex-col items-center justify-center text-center">
        <AlertTriangle className="w-10 h-10 text-rose-500 mb-2" />
        <h3 className="text-sm font-semibold text-slate-200">District Intelligence Unavailable</h3>
        <p className="text-xs text-slate-400 mt-1 max-w-xs">{error}</p>
      </div>
    );
  }

  if (!detail) {
    return (
      <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-6 h-full flex flex-col items-center justify-center text-center">
        <HelpCircle className="w-10 h-10 text-slate-600 mb-2" />
        <h3 className="text-sm font-semibold text-slate-300">No District Selected</h3>
        <p className="text-xs text-slate-500 mt-1 max-w-xs">
          Select a district from the map or hotspot rail to inspect complete heat risk intelligence.
        </p>
      </div>
    );
  }

  return (
    <div className="bg-slate-900/95 border border-slate-800 rounded-xl p-5 shadow-xl h-full overflow-y-auto space-y-6">
      
      {/* IDENTITY HEADER */}
      <div className="flex items-start justify-between pb-3 border-b border-slate-800">
        <div>
          <div className="flex items-center space-x-2">
            <h2 className="text-xl font-bold text-white tracking-tight">{detail.district_name}</h2>
            <span className="text-xs text-slate-400 font-mono">({detail.identity.district_id})</span>
          </div>
          <p className="text-xs text-slate-400">{detail.state_name}, India</p>
        </div>
        <RiskBadge level={detail.risk.risk_level} size="lg" />
      </div>

      {/* RESQ SCORE GAUGE */}
      <ResqScoreGauge
        score={detail.risk.resq_score}
        riskBand={detail.risk.risk_level}
        confidence={detail.risk.confidence}
      />

      {/* ALERT STATUS OVERLAY IF ACTIVE */}
      {detail.alert.alert_level !== 'NONE' && (
        <div className="p-3.5 rounded-lg border bg-rose-950/40 border-rose-800/50 text-rose-300 text-xs space-y-1">
          <div className="flex items-center justify-between font-semibold">
            <span className="flex items-center space-x-1.5">
              <AlertTriangle className="w-4 h-4 text-rose-400" />
              <span>Operational Alert: {detail.alert.alert_level}</span>
            </span>
            <span className="text-[10px] uppercase px-2 py-0.5 rounded bg-rose-900/80 text-rose-200">
              {detail.alert.priority} Priority
            </span>
          </div>
          <p className="text-slate-300 leading-relaxed pt-1">{detail.alert.reason}</p>
        </div>
      )}

      {/* THERMAL STRESS METRICS GRID */}
      <div>
        <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2.5 flex items-center space-x-1.5">
          <Thermometer className="w-3.5 h-3.5 text-rose-400" />
          <span>Thermal Stress Breakdown</span>
        </h3>
        <div className="grid grid-cols-2 gap-2.5">
          <div className="bg-slate-950/70 border border-slate-800/80 p-3 rounded-lg">
            <span className="text-[10px] text-slate-500 uppercase block font-medium">Air Temp</span>
            <span className="text-lg font-bold text-slate-100">{detail.thermal.temperature.toFixed(1)}°C</span>
          </div>
          <div className="bg-slate-950/70 border border-slate-800/80 p-3 rounded-lg">
            <span className="text-[10px] text-slate-500 uppercase block font-medium">Apparent Temp</span>
            <span className="text-lg font-bold text-orange-400">
              {detail.thermal.apparent_temperature?.toFixed(1) ?? 'N/A'}°C
            </span>
          </div>
          <div className="bg-slate-950/70 border border-slate-800/80 p-3 rounded-lg">
            <span className="text-[10px] text-slate-500 uppercase block font-medium">Heat Index (NWS)</span>
            <span className="text-lg font-bold text-amber-400">
              {detail.thermal.heat_index?.toFixed(1) ?? 'N/A'}°C
            </span>
          </div>
          <div className="bg-slate-950/70 border border-slate-800/80 p-3 rounded-lg">
            <span className="text-[10px] text-slate-500 uppercase block font-medium">WBGT (Outdoor)</span>
            <span className="text-lg font-bold text-rose-400">
              {detail.thermal.wbgt?.toFixed(1) ?? 'N/A'}°C
            </span>
          </div>
          <div className="bg-slate-950/70 border border-slate-800/80 p-3 rounded-lg">
            <span className="text-[10px] text-slate-500 uppercase block font-medium">UTCI (Universal)</span>
            <span className="text-lg font-bold text-purple-400">
              {detail.thermal.utci?.toFixed(1) ?? 'N/A'}°C
            </span>
          </div>
          <div className="bg-slate-950/70 border border-slate-800/80 p-3 rounded-lg">
            <span className="text-[10px] text-slate-500 uppercase block font-medium">Mean Radiant (MRT)</span>
            <span className="text-lg font-bold text-yellow-400">
              {detail.thermal.mrt?.toFixed(1) ?? 'N/A'}°C
            </span>
          </div>
        </div>
      </div>

      {/* TEMPORAL PERSISTENCE & NIGHTTIME RECOVERY */}
      <div>
        <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2.5 flex items-center space-x-1.5">
          <Clock className="w-3.5 h-3.5 text-amber-400" />
          <span>Temporal Analysis & Nighttime Recovery</span>
        </h3>
        <div className="bg-slate-950/70 border border-slate-800/80 p-3.5 rounded-lg space-y-2 text-xs">
          <div className="flex justify-between">
            <span className="text-slate-400">Peak Risk Time:</span>
            <span className="font-semibold text-slate-200">{detail.temporal.peak_valid_at}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Persistence Category:</span>
            <span className="font-semibold text-amber-300">{detail.temporal.persistence}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Nighttime Recovery:</span>
            <span className="font-semibold text-rose-300">{detail.temporal.nighttime_recovery}</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Dangerous Window:</span>
            <span className="font-semibold text-slate-200">{detail.temporal.dangerous_window}</span>
          </div>
        </div>
      </div>

      {/* FORECAST SEQUENCE TIMELINE SUMMARY */}
      {forecast && forecast.sequence.length > 0 && (
        <div>
          <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2.5 flex items-center space-x-1.5">
            <Flame className="w-3.5 h-3.5 text-orange-400" />
            <span>120-Hour Forecast Horizon Curve</span>
          </h3>
          <div className="bg-slate-950/70 border border-slate-800/80 p-3 rounded-lg overflow-x-auto">
            <div className="flex space-x-2 min-w-[320px]">
              {forecast.sequence.slice(0, 12).map((pt, idx) => (
                <div key={idx} className="flex-1 text-center bg-slate-900/80 p-2 rounded border border-slate-800">
                  <span className="text-[9px] text-slate-500 block font-mono">
                    +{idx * 2}h
                  </span>
                  <span className="text-xs font-bold text-slate-200 block">
                    {pt.temperature?.toFixed(0)}°
                  </span>
                  <span className="text-[10px] font-semibold text-rose-400 block">
                    {pt.resq_score.toFixed(0)}
                  </span>
                </div>
              ))}
            </div>
            <p className="text-[10px] text-slate-500 mt-2 text-center">
              Displaying next 24h sample sequence points. Full 120h timeline available.
            </p>
          </div>
        </div>
      )}

      {/* HISTORICAL ANOMALY CONTEXT */}
      <div>
        <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2.5 flex items-center space-x-1.5">
          <Sun className="w-3.5 h-3.5 text-yellow-400" />
          <span>Historical Climatology Anomaly</span>
        </h3>
        <div className="bg-slate-950/70 border border-slate-800/80 p-3.5 rounded-lg text-xs space-y-1.5">
          <div className="flex justify-between">
            <span className="text-slate-400">May Baseline Mean:</span>
            <span className="font-semibold text-slate-200">{detail.historical.baseline_mean}°C</span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">Calculated Anomaly:</span>
            <span className="font-bold text-rose-400">{detail.historical.anomaly}</span>
          </div>
          <p className="text-[11px] text-slate-400 pt-1 border-t border-slate-800/60">
            {detail.historical.historical_note || detail.historical.classification}
          </p>
        </div>
      </div>

      {/* EXPLAINABILITY DRIVERS */}
      <div>
        <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2.5 flex items-center space-x-1.5">
          <FileText className="w-3.5 h-3.5 text-emerald-400" />
          <span>Primary Risk Drivers (Why High Risk?)</span>
        </h3>
        <div className="bg-slate-950/70 border border-slate-800/80 p-3 rounded-lg space-y-1.5">
          {detail.explainability.primary_drivers.map((driver, idx) => (
            <div key={idx} className="flex items-center text-xs text-slate-200">
              <CheckCircle className="w-3.5 h-3.5 text-emerald-400 mr-2 shrink-0" />
              <span>{driver}</span>
            </div>
          ))}
          {detail.explainability.contextual_notes && (
            <p className="text-[11px] text-slate-400 pt-1.5 border-t border-slate-800/60">
              {detail.explainability.contextual_notes}
            </p>
          )}
        </div>
      </div>

      {/* RECOMMENDED ACTIONS */}
      <div>
        <h3 className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2.5 flex items-center space-x-1.5">
          <UserCheck className="w-3.5 h-3.5 text-blue-400" />
          <span>Stakeholder Recommended Actions</span>
        </h3>
        <div className="space-y-2">
          
          {/* Citizens */}
          <div className="bg-slate-950/70 border border-slate-800/80 p-3 rounded-lg text-xs">
            <span className="font-semibold text-blue-300 block mb-1">Citizen Guidelines:</span>
            <ul className="list-disc list-inside space-y-1 text-slate-300">
              {detail.action.citizen_recommendations.map((rec, i) => (
                <li key={i}>{rec}</li>
              ))}
            </ul>
          </div>

          {/* Local Authorities */}
          <div className="bg-slate-950/70 border border-slate-800/80 p-3 rounded-lg text-xs">
            <span className="font-semibold text-amber-300 block mb-1">Local Authority Interventions:</span>
            <ul className="list-disc list-inside space-y-1 text-slate-300">
              {detail.action.authority_recommendations.map((rec, i) => (
                <li key={i}>{rec}</li>
              ))}
            </ul>
          </div>

        </div>
      </div>

    </div>
  );
};
