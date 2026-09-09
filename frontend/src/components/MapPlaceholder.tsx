import React from 'react';
import { Map, Layers, Compass, Maximize2 } from 'lucide-react';
import { DistrictSummary } from '../types/api';
import { RiskBadge } from './RiskBadge';

interface MapPlaceholderProps {
  districts: DistrictSummary[];
  selectedDistrictId?: string;
  onSelectDistrict?: (id: string) => void;
}

export const MapPlaceholder: React.FC<MapPlaceholderProps> = ({
  districts,
  selectedDistrictId,
  onSelectDistrict,
}) => {
  return (
    <div className="relative w-full h-[540px] lg:h-full min-h-[460px] bg-slate-950 border border-slate-800 rounded-xl overflow-hidden shadow-inner flex flex-col justify-between p-4">
      
      {/* Map Header Overlay */}
      <div className="flex items-center justify-between z-10 bg-slate-900/80 backdrop-blur-md p-3 rounded-lg border border-slate-800 shadow-md">
        <div className="flex items-center space-x-2">
          <Map className="w-5 h-5 text-rose-400" />
          <span className="text-sm font-semibold text-slate-200">India District Heat Risk GIS Map</span>
        </div>
        <div className="flex items-center space-x-2 text-xs text-slate-400">
          <Layers className="w-4 h-4 text-slate-500" />
          <span>Layers: WGS84 Census Boundaries</span>
        </div>
      </div>

      {/* Map Canvas Visual Placeholder Grid */}
      <div className="absolute inset-0 flex flex-col items-center justify-center p-6 text-center z-0">
        
        {/* Decorative Grid Lines */}
        <div className="absolute inset-0 bg-[linear-gradient(to_right,#1e293b_1px,transparent_1px),linear-gradient(to_bottom,#1e293b_1px,transparent_1px)] bg-[size:4rem_4rem] [mask-image:radial-gradient(ellipse_60%_50%_at_50%_50%,#000_70%,transparent_100%)] opacity-30 pointer-events-none" />

        <div className="z-10 max-w-md bg-slate-900/90 border border-slate-800/90 p-6 rounded-2xl shadow-xl backdrop-blur">
          <div className="w-12 h-12 rounded-full bg-rose-950/60 border border-rose-800/60 text-rose-400 flex items-center justify-center mx-auto mb-3">
            <Compass className="w-6 h-6 animate-spin-slow" />
          </div>
          <h3 className="text-base font-semibold text-slate-100 mb-1">
            MapLibre GIS Canvas Ready
          </h3>
          <p className="text-xs text-slate-400 mb-4">
            Prompt 3 will mount the interactive MapLibre vector map layer with real Census 2011 Indian district GeoJSON polygons.
          </p>

          {/* Interactive District Quick-Select Grid */}
          <div className="text-left">
            <span className="text-[10px] text-slate-500 font-semibold uppercase tracking-wider block mb-2">
              Registered District Nodes (Click to Inspect)
            </span>
            <div className="grid grid-cols-2 gap-2">
              {districts.slice(0, 6).map((d) => (
                <button
                  key={d.district_id}
                  onClick={() => onSelectDistrict?.(d.district_id)}
                  className={`p-2 rounded-lg border text-left text-xs transition-all flex items-center justify-between ${
                    selectedDistrictId === d.district_id
                      ? 'bg-rose-950/70 border-rose-500/80 text-rose-200'
                      : 'bg-slate-950/60 border-slate-800 hover:border-slate-700 text-slate-300'
                  }`}
                >
                  <span className="truncate pr-1">{d.district_name}</span>
                  <RiskBadge level={d.risk_level} size="sm" />
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Map Footer Controls Overlay */}
      <div className="flex items-center justify-between z-10 bg-slate-900/80 backdrop-blur-md px-3 py-2 rounded-lg border border-slate-800 text-xs text-slate-400">
        <div className="flex items-center space-x-3">
          <span className="flex items-center"><span className="w-2 h-2 rounded-full bg-emerald-500 mr-1" /> Low</span>
          <span className="flex items-center"><span className="w-2 h-2 rounded-full bg-amber-500 mr-1" /> Mod</span>
          <span className="flex items-center"><span className="w-2 h-2 rounded-full bg-orange-500 mr-1" /> High</span>
          <span className="flex items-center"><span className="w-2 h-2 rounded-full bg-rose-500 mr-1" /> V.High</span>
          <span className="flex items-center"><span className="w-2 h-2 rounded-full bg-purple-500 mr-1" /> Extreme</span>
        </div>
        <button className="p-1 hover:text-white transition" title="Full Screen">
          <Maximize2 className="w-3.5 h-3.5" />
        </button>
      </div>

    </div>
  );
};
