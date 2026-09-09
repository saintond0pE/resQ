/**
 * Centralized risk-band colour mapping.
 * Used by MapLibre layer styling, legend, and tooltip.
 */
import { RiskBand } from '../types/api';

export const RISK_COLORS: Record<RiskBand | 'NONE', string> = {
  LOW: '#2ecc71',        // green
  MODERATE: '#f1c40f',   // yellow
  HIGH: '#e67e22',       // orange
  VERY_HIGH: '#e74c3c',  // red-orange
  EXTREME: '#8e44ad',    // dark purple
  NONE: '#7f8c8d',       // neutral grey – missing data
};

export const RISK_LABELS: Record<RiskBand, string> = {
  LOW: 'Low (0–24)',
  MODERATE: 'Moderate (25–49)',
  HIGH: 'High (50–69)',
  VERY_HIGH: 'Very High (70–84)',
  EXTREME: 'Extreme (85–100)',
};

export const RISK_BANDS_ORDERED: RiskBand[] = [
  'LOW',
  'MODERATE',
  'HIGH',
  'VERY_HIGH',
  'EXTREME',
];

/**
 * Returns the hex colour for a given risk level.
 * Falls back to NONE (grey) for unknown values.
 */
export function riskLevelToColor(level: string | undefined | null): string {
  if (!level) return RISK_COLORS.NONE;
  return (RISK_COLORS as Record<string, string>)[level] ?? RISK_COLORS.NONE;
}

/**
 * MapLibre style expression for fill-color based on the 'risk_level' property.
 */
export const RISK_FILL_COLOR_EXPRESSION: any[] = [
  'match',
  ['get', 'risk_level'],
  'LOW', RISK_COLORS.LOW,
  'MODERATE', RISK_COLORS.MODERATE,
  'HIGH', RISK_COLORS.HIGH,
  'VERY_HIGH', RISK_COLORS.VERY_HIGH,
  'EXTREME', RISK_COLORS.EXTREME,
  RISK_COLORS.NONE,  // fallback
];
