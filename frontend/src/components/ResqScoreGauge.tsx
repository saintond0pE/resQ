import React from 'react';
import { ConfidenceLevel, RiskBand } from '../types/api';
import { RiskBadge } from './RiskBadge';

interface ResqScoreGaugeProps {
  score: number;
  riskBand: RiskBand | string;
  confidence?: ConfidenceLevel | string;
  loading?: boolean;
  unavailable?: boolean;
}

export const ResqScoreGauge: React.FC<ResqScoreGaugeProps> = ({
  score,
  riskBand,
  confidence = 'HIGH',
  loading = false,
  unavailable = false,
}) => {
  if (loading) {
    return (
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 animate-pulse flex flex-col items-center justify-center min-h-[140px]">
        <div className="h-8 w-16 bg-slate-800 rounded mb-2" />
        <div className="h-4 w-24 bg-slate-800 rounded" />
      </div>
    );
  }

  if (unavailable) {
    return (
      <div className="bg-slate-900 border border-slate-800 rounded-xl p-4 flex flex-col items-center justify-center min-h-[140px] text-slate-500">
        <span className="text-xl font-bold">N/A</span>
        <span className="text-xs">Data Unavailable</span>
      </div>
    );
  }

  // Determine progress bar / ring colors
  const getColor = (lvl: string) => {
    switch (lvl) {
      case 'EXTREME': return 'from-purple-600 to-rose-600 text-purple-400';
      case 'VERY_HIGH': return 'from-rose-600 to-orange-500 text-rose-400';
      case 'HIGH': return 'from-orange-500 to-amber-500 text-orange-400';
      case 'MODERATE': return 'from-amber-500 to-emerald-500 text-amber-400';
      case 'LOW': default: return 'from-emerald-500 to-teal-500 text-emerald-400';
    }
  };

  const clampedScore = Math.max(0, Math.min(100, score));

  return (
    <div className="bg-slate-900/90 border border-slate-800/80 rounded-xl p-5 shadow-lg relative overflow-hidden backdrop-blur-sm">
      <div className="flex items-start justify-between mb-3">
        <div>
          <span className="text-xs font-semibold text-slate-400 uppercase tracking-wider block">
            RESQ Score (Universal Operational)
          </span>
          <span className="text-xs text-slate-500">Human Heat Risk Index (0–100)</span>
        </div>
        <div className="text-right">
          <span className="text-[10px] text-slate-500 uppercase block font-medium">Confidence</span>
          <span className="text-xs font-semibold text-emerald-400">{confidence}</span>
        </div>
      </div>

      <div className="flex items-baseline gap-4 my-2">
        <div className={`text-4xl font-extrabold tracking-tight bg-gradient-to-r ${getColor(riskBand)} bg-clip-text text-transparent`}>
          {clampedScore.toFixed(1)}
        </div>
        <RiskBadge level={riskBand} size="lg" />
      </div>

      {/* Progress Bar */}
      <div className="w-full bg-slate-800 rounded-full h-2 mt-4 overflow-hidden">
        <div
          className={`h-full bg-gradient-to-r ${getColor(riskBand)} transition-all duration-500 rounded-full`}
          style={{ width: `${clampedScore}%` }}
        />
      </div>

      <div className="flex justify-between text-[10px] text-slate-500 font-mono mt-1">
        <span>0 (LOW)</span>
        <span>50 (HIGH)</span>
        <span>100 (EXTREME)</span>
      </div>
    </div>
  );
};
