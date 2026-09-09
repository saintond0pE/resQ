import React from 'react';
import { RiskBand } from '../types/api';

interface RiskBadgeProps {
  level: RiskBand | string;
  size?: 'sm' | 'md' | 'lg';
}

export const RiskBadge: React.FC<RiskBadgeProps> = ({ level, size = 'md' }) => {
  const getStyle = (lvl: string) => {
    switch (lvl) {
      case 'EXTREME':
        return 'bg-purple-950/80 text-purple-300 border-purple-500/50 shadow-purple-900/30';
      case 'VERY_HIGH':
        return 'bg-rose-950/80 text-rose-300 border-rose-500/50 shadow-rose-900/30';
      case 'HIGH':
        return 'bg-orange-950/80 text-orange-300 border-orange-500/50 shadow-orange-900/30';
      case 'MODERATE':
        return 'bg-amber-950/80 text-amber-300 border-amber-500/50 shadow-amber-900/30';
      case 'LOW':
      default:
        return 'bg-emerald-950/80 text-emerald-300 border-emerald-500/50 shadow-emerald-900/30';
    }
  };

  const getSize = (sz: string) => {
    switch (sz) {
      case 'sm':
        return 'text-xs px-2 py-0.5';
      case 'lg':
        return 'text-sm px-3.5 py-1 font-semibold';
      case 'md':
      default:
        return 'text-xs px-2.5 py-1 font-medium';
    }
  };

  return (
    <span
      className={`inline-flex items-center rounded-full border shadow-sm uppercase tracking-wide transition-all ${getStyle(
        level
      )} ${getSize(size)}`}
    >
      <span className="w-1.5 h-1.5 rounded-full mr-1.5 bg-current animate-pulse" />
      {level.replace('_', ' ')}
    </span>
  );
};
