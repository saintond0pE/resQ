import React from 'react';
import { DistrictSummary } from '../types/api';
import { RiskBadge } from './RiskBadge';

interface DistrictSummaryCardProps {
  district: DistrictSummary;
  selected?: boolean;
  onSelect?: (districtId: string) => void;
}

export const DistrictSummaryCard: React.FC<DistrictSummaryCardProps> = ({
  district,
  selected = false,
  onSelect,
}) => {
  return (
    <div
      onClick={() => onSelect?.(district.district_id)}
      className={`p-3.5 rounded-xl border transition-all cursor-pointer ${
        selected
          ? 'bg-slate-800/90 border-rose-500/60 shadow-lg ring-1 ring-rose-500/30'
          : 'bg-slate-900/70 border-slate-800 hover:border-slate-700 hover:bg-slate-800/50'
      }`}
    >
      <div className="flex items-start justify-between">
        <div>
          <h3 className="font-semibold text-slate-100 text-sm">{district.district_name}</h3>
          <p className="text-xs text-slate-400">{district.state_name}</p>
        </div>
        <RiskBadge level={district.risk_level} size="sm" />
      </div>

      <div className="mt-3 flex items-baseline justify-between pt-2 border-t border-slate-800/60">
        <div>
          <span className="text-[10px] text-slate-500 uppercase block">RESQ Score</span>
          <span className="text-lg font-bold text-slate-100">{district.resq_score.toFixed(1)}</span>
        </div>

        {district.peak_risk_score !== undefined && (
          <div className="text-right">
            <span className="text-[10px] text-slate-500 uppercase block">Peak Expected</span>
            <span className="text-xs font-semibold text-rose-400">{district.peak_risk_score.toFixed(1)}</span>
          </div>
        )}
      </div>
    </div>
  );
};
