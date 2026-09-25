import React, { useState } from "react";
import {
  Calendar,
  ChevronRight,
  Clock,
  Flame,
  Search,
  SlidersHorizontal,
  Thermometer,
  TrendingUp,
  Zap,
} from "lucide-react";
import { DistrictSummary } from "../types/resq";
import { getScoreColor } from "../utils/geoProjection";

interface ForecastCyclesViewProps {
  districts: DistrictSummary[];
  onSelectDistrict: (district: DistrictSummary) => void;
}

export const ForecastCyclesView: React.FC<ForecastCyclesViewProps> = ({
  districts,
  onSelectDistrict,
}) => {
  const now = new Date();
  const formatDate = (hoursAhead: number) =>
    new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", timeZone: "Asia/Kolkata" })
      .format(new Date(now.getTime() + hoursAhead * 60 * 60 * 1000))
      .toUpperCase();
  const cycles = [
    "06:00 IST (NOW)",
    "+12H (18:00 IST)",
    `+24H (${formatDate(24)})`,
    `+48H (${formatDate(48)})`,
    `+72H (${formatDate(72)})`,
    "+120H (5 DAYS)",
  ];
  const [selectedCycle, setSelectedCycle] = useState<string>(cycles[0]);
  const [filterText, setFilterText] = useState<string>("");
  const [sortBy, setSortBy] = useState<"score" | "name">("score");

  const filteredDistricts = districts
    .filter((d) => d.district_name.toLowerCase().includes(filterText.toLowerCase()))
    .sort((a, b) => {
      if (sortBy === "score") return b.resq_score - a.resq_score;
      return a.district_name.localeCompare(b.district_name);
    });

  return (
    <div style={{ padding: "20px", display: "grid", gap: "20px", color: "#d9e0dc" }}>
      {/* Header Banner */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          background: "#0b171b",
          border: "1px solid rgba(164,195,190,0.14)",
          padding: "16px 20px",
          borderRadius: "4px",
        }}
      >
        <div>
          <span className="eyebrow">FORECAST CYCLES ENGINE</span>
          <h2
            style={{
              margin: "4px 0 0",
              fontSize: "18px",
              color: "#eef3ed",
              fontFamily: "'Space Grotesk', sans-serif",
            }}
          >
            Multi-Horizon Spatial-Temporal Forecast Analysis
          </h2>
          <p style={{ margin: "4px 0 0", color: "#78908b", fontSize: "11px" }}>
            120-hour forecast projections derived from Open-Meteo NWP model data.
          </p>
        </div>

        <div style={{ display: "flex", gap: "8px" }}>
          {cycles.map((c) => (
            <button
              key={c}
              onClick={() => setSelectedCycle(c)}
              style={{
                padding: "6px 10px",
                borderRadius: "3px",
                border: `1px solid ${
                  selectedCycle === c ? "#75d7d5" : "rgba(164,195,190,0.16)"
                }`,
                background: selectedCycle === c ? "#173236" : "#101f23",
                color: selectedCycle === c ? "#d8f6ed" : "#8ca19e",
                fontFamily: "IBM Plex Mono, monospace",
                fontSize: "9px",
                cursor: "pointer",
              }}
            >
              {c}
            </button>
          ))}
        </div>
      </div>

      {/* Filter & Sort Bar */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "12px",
        }}
      >
        <div
          className="search-box"
          style={{ width: "260px", background: "#0b171b" }}
        >
          <Search size={14} />
          <input
            value={filterText}
            onChange={(e) => setFilterText(e.target.value)}
            placeholder="Search forecast district"
            aria-label="Filter forecast districts"
          />
        </div>

        <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
          <span style={{ fontSize: "10px", color: "#6d8380", fontFamily: "IBM Plex Mono" }}>
            SORT BY:
          </span>
          <button
            onClick={() => setSortBy("score")}
            style={{
              padding: "5px 9px",
              background: sortBy === "score" ? "#173236" : "transparent",
              border: "1px solid rgba(164,195,190,0.16)",
              color: sortBy === "score" ? "#75d7d5" : "#829793",
              borderRadius: "3px",
              fontSize: "9px",
              fontFamily: "IBM Plex Mono",
              cursor: "pointer",
            }}
          >
            PEAK RISK SCORE
          </button>
          <button
            onClick={() => setSortBy("name")}
            style={{
              padding: "5px 9px",
              background: sortBy === "name" ? "#173236" : "transparent",
              border: "1px solid rgba(164,195,190,0.16)",
              color: sortBy === "name" ? "#75d7d5" : "#829793",
              borderRadius: "3px",
              fontSize: "9px",
              fontFamily: "IBM Plex Mono",
              cursor: "pointer",
            }}
          >
            DISTRICT NAME
          </button>
        </div>
      </div>

      {/* District Forecast Grid */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))",
          gap: "14px",
        }}
      >
        {filteredDistricts.map((d) => {
          const color = getScoreColor(d.resq_score);
          return (
            <div
              key={d.district_id}
              onClick={() => onSelectDistrict(d)}
              style={{
                background: "#0d1a1e",
                border: `1px solid rgba(164, 195, 190, 0.14)`,
                borderLeft: `4px solid ${color}`,
                borderRadius: "4px",
                padding: "14px",
                cursor: "pointer",
                transition: "all 140ms ease",
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.borderColor = color;
                e.currentTarget.style.transform = "translateY(-2px)";
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.borderColor = "rgba(164, 195, 190, 0.14)";
                e.currentTarget.style.transform = "none";
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "flex-start",
                }}
              >
                <div>
                  <span className="eyebrow">{d.state_name.toUpperCase()}</span>
                  <h4
                    style={{
                      margin: "2px 0 0",
                      fontSize: "16px",
                      color: "#eef3ed",
                      fontFamily: "'Space Grotesk', sans-serif",
                    }}
                  >
                    {d.district_name}
                  </h4>
                </div>
                <div style={{ textAlign: "right" }}>
                  <strong
                    style={{
                      fontSize: "26px",
                      color: color,
                      fontFamily: "IBM Plex Mono, monospace",
                      lineHeight: 1,
                    }}
                  >
                    {d.resq_score}
                  </strong>
                  <span
                    style={{
                      display: "block",
                      fontSize: "8px",
                      color: "#6d8380",
                      fontFamily: "IBM Plex Mono, monospace",
                      marginTop: "2px",
                    }}
                  >
                    {d.risk_level}
                  </span>
                </div>
              </div>

              <div
                style={{
                  display: "grid",
                  gridTemplateColumns: "1fr 1fr",
                  gap: "8px",
                  marginTop: "12px",
                  paddingTop: "10px",
                  borderTop: "1px solid rgba(164,195,190,0.1)",
                  fontSize: "10px",
                }}
              >
                <div>
                  <span style={{ color: "#6d8380", fontSize: "8px", display: "block" }}>
                    PREDICTED PEAK
                  </span>
                  <strong style={{ color: "#dce7e2", fontFamily: "IBM Plex Mono" }}>
                    {d.peak_risk_score} (15:00)
                  </strong>
                </div>
                <div>
                  <span style={{ color: "#6d8380", fontSize: "8px", display: "block" }}>
                    CONFIDENCE
                  </span>
                  <strong style={{ color: "#78bc9a", fontFamily: "IBM Plex Mono" }}>
                    {d.confidence}
                  </strong>
                </div>
              </div>

              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginTop: "10px",
                  fontSize: "9px",
                  color: "#75d7d5",
                  fontFamily: "IBM Plex Mono, monospace",
                }}
              >
                <span>INSPECT IN INTELLIGENCE PANEL</span>
                <ChevronRight size={14} />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
