import React from 'react';
import { Search, MapPin } from 'lucide-react';
import { DistrictSummary } from '../types/api';

interface DistrictSelectorProps {
  districts: DistrictSummary[];
  selectedDistrictId?: string;
  onSelectDistrict: (districtId: string) => void;
}

export const DistrictSelector: React.FC<DistrictSelectorProps> = ({
  districts,
  selectedDistrictId,
  onSelectDistrict,
}) => {
  const [searchTerm, setSearchTerm] = React.useState('');

  const filtered = districts.filter(
    (d) =>
      d.district_name.toLowerCase().includes(searchTerm.toLowerCase()) ||
      d.state_name.toLowerCase().includes(searchTerm.toLowerCase())
  );

  return (
    <div className="relative">
      <div className="relative flex items-center">
        <Search className="w-4 h-4 absolute left-3 text-slate-500 pointer-events-none" />
        <input
          type="text"
          placeholder="Search district or state..."
          value={searchTerm}
          onChange={(e) => setSearchTerm(e.target.value)}
          className="w-full bg-slate-900 border border-slate-800 rounded-lg pl-9 pr-4 py-2 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-rose-500/80 transition"
        />
      </div>

      {/* Dropdown search results if user types */}
      {searchTerm && (
        <div className="absolute top-full left-0 right-0 mt-1 bg-slate-900 border border-slate-800 rounded-lg shadow-xl max-h-60 overflow-y-auto z-50 p-1">
          {filtered.length === 0 ? (
            <div className="p-3 text-xs text-slate-500 text-center">No matching districts found</div>
          ) : (
            filtered.map((d) => (
              <button
                key={d.district_id}
                onClick={() => {
                  onSelectDistrict(d.district_id);
                  setSearchTerm('');
                }}
                className={`w-full text-left p-2 rounded-md text-xs flex items-center justify-between transition ${
                  selectedDistrictId === d.district_id
                    ? 'bg-rose-950/80 text-rose-300'
                    : 'hover:bg-slate-800 text-slate-300'
                }`}
              >
                <div className="flex items-center space-x-2">
                  <MapPin className="w-3.5 h-3.5 text-slate-500" />
                  <span>{d.district_name}, <span className="text-slate-500">{d.state_name}</span></span>
                </div>
                <span className="font-semibold">{d.resq_score.toFixed(1)}</span>
              </button>
            ))
          )}
        </div>
      )}
    </div>
  );
};
