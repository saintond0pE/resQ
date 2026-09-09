import React from 'react';
import { ShieldAlert, Activity, RefreshCw } from 'lucide-react';

interface HeaderProps {
  demoMode: boolean;
  onToggleDemoMode: () => void;
  systemStatus?: string;
  onRefresh?: () => void;
  loading?: boolean;
}

export const Header: React.FC<HeaderProps> = ({
  demoMode,
  onToggleDemoMode,
  systemStatus = 'OPERATIONAL',
  onRefresh,
  loading = false,
}) => {
  return (
    <header className="bg-slate-900/95 border-b border-slate-800/80 sticky top-0 z-50 backdrop-blur px-4 py-3 shadow-md">
      <div className="max-w-7xl mx-auto flex items-center justify-between">
        
        {/* Left Branding */}
        <div className="flex items-center space-x-3">
          <div className="p-2 bg-rose-600/20 border border-rose-500/40 rounded-lg text-rose-400">
            <ShieldAlert className="w-6 h-6" />
          </div>
          <div>
            <div className="flex items-center space-x-2">
              <h1 className="text-lg font-bold tracking-tight text-white font-mono">resQ</h1>
              <span className="text-[10px] uppercase font-semibold tracking-wider bg-rose-950/80 text-rose-300 border border-rose-800/50 px-1.5 py-0.5 rounded">
                Early Warning
              </span>
            </div>
            <p className="text-xs text-slate-400">Heatwave Decision-Support Platform · India</p>
          </div>
        </div>

        {/* Center Title */}
        <div className="hidden md:flex items-center space-x-2 text-sm font-medium text-slate-300 bg-slate-950/60 px-4 py-1.5 rounded-full border border-slate-800">
          <Activity className="w-4 h-4 text-emerald-400" />
          <span>Heat Risk Intelligence & Response Engine</span>
        </div>

        {/* Right Status Controls */}
        <div className="flex items-center space-x-3">
          
          {/* Refresh Button */}
          {onRefresh && (
            <button
              onClick={onRefresh}
              disabled={loading}
              className="p-1.5 rounded-lg bg-slate-800 text-slate-300 hover:text-white hover:bg-slate-700 transition disabled:opacity-50"
              title="Refresh Data"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            </button>
          )}

          {/* System Status */}
          <div className="hidden sm:flex items-center space-x-1.5 text-xs bg-slate-950/80 px-2.5 py-1 rounded-md border border-slate-800">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
            <span className="text-slate-400 font-mono">{systemStatus}</span>
          </div>

          {/* Demo Mode Toggle */}
          <button
            onClick={onToggleDemoMode}
            className={`flex items-center space-x-1.5 text-xs px-3 py-1.5 rounded-lg border font-medium transition-all ${
              demoMode
                ? 'bg-amber-950/60 text-amber-300 border-amber-600/50 shadow-amber-950/30'
                : 'bg-slate-800 text-slate-300 border-slate-700 hover:bg-slate-700'
            }`}
          >
            <span className={`w-2 h-2 rounded-full ${demoMode ? 'bg-amber-400' : 'bg-slate-500'}`} />
            <span>{demoMode ? 'DEMO MODE' : 'LIVE API'}</span>
          </button>

        </div>
      </div>
    </header>
  );
};
