import React from 'react';
import { RISK_BANDS_ORDERED, RISK_COLORS, RISK_LABELS } from '../utils/riskColors';

/**
 * Compact legend showing the risk-band colour swatches.
 * Positioned inside the map container (bottom-right by default via parent CSS).
 */
export const MapLegend: React.FC = () => {
  return (
    <div className="bg-slate-900/90 backdrop-blur-md border border-slate-700/80 rounded-lg p-3 shadow-lg pointer-events-auto select-none">
      <h4 className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-2">
        Risk Level
      </h4>
      <div className="space-y-1.5">
        {RISK_BANDS_ORDERED.map((band) => (
          <div key={band} className="flex items-center space-x-2">
            <span
              className="w-3 h-3 rounded-sm flex-shrink-0 border border-white/10"
              style={{ backgroundColor: RISK_COLORS[band] }}
            />
            <span className="text-[11px] text-slate-300 leading-tight">
              {RISK_LABELS[band]}
            </span>
          </div>
        ))}
        {/* No-data swatch */}
        <div className="flex items-center space-x-2 pt-1 border-t border-slate-700/60">
          <span
            className="w-3 h-3 rounded-sm flex-shrink-0 border border-white/10"
            style={{ backgroundColor: RISK_COLORS.NONE }}
          />
          <span className="text-[11px] text-slate-500 leading-tight">
            No Data
          </span>
        </div>
      </div>
    </div>
  );
};
