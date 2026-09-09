import React from 'react';
import { riskLevelToColor } from '../utils/riskColors';

export interface TooltipData {
  x: number;
  y: number;
  districtName: string;
  stateName: string;
  resqScore: number | null;
  riskLevel: string | null;
}

interface MapTooltipProps {
  data: TooltipData | null;
}

/**
 * Lightweight tooltip rendered at mouse coordinates over the map canvas.
 */
export const MapTooltip: React.FC<MapTooltipProps> = ({ data }) => {
  if (!data) return null;

  const hasData = data.resqScore !== null && data.riskLevel !== null;
  const color = riskLevelToColor(data.riskLevel);

  return (
    <div
      className="absolute z-50 pointer-events-none transition-opacity duration-100"
      style={{
        left: data.x + 12,
        top: data.y - 12,
      }}
    >
      <div className="bg-slate-900/95 backdrop-blur-md border border-slate-700/80 rounded-lg px-3 py-2 shadow-xl min-w-[160px]">
        <div className="text-xs font-semibold text-slate-100 leading-tight">
          {data.districtName}
        </div>
        <div className="text-[10px] text-slate-400 mb-1.5">
          {data.stateName}
        </div>

        {hasData ? (
          <div className="flex items-center justify-between">
            <span className="text-[10px] text-slate-400">RESQ Score</span>
            <div className="flex items-center space-x-1.5">
              <span
                className="w-2 h-2 rounded-full"
                style={{ backgroundColor: color }}
              />
              <span className="text-xs font-bold text-slate-100">
                {data.resqScore!.toFixed(1)}
              </span>
              <span className="text-[10px] text-slate-400 uppercase">
                {data.riskLevel!.replace('_', ' ')}
              </span>
            </div>
          </div>
        ) : (
          <div className="text-[10px] text-slate-500 italic">
            Data unavailable
          </div>
        )}
      </div>
    </div>
  );
};
