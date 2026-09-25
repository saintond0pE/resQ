import React, { useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowUpRight,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  Crosshair,
  Eye,
  Filter,
  Flame,
  Layers3,
  MapPin,
  Maximize2,
  Menu,
  Minus,
  MousePointer2,
  PanelRight,
  Plus,
  Search,
  ShieldAlert,
  SlidersHorizontal,
  Target,
  Thermometer,
  TrendingUp,
  Waves,
  X,
  Zap,
} from "lucide-react";

import { AlertQueueView } from "../components/AlertQueueView";
import { ForecastCyclesView } from "../components/ForecastCyclesView";
import { HelpModal } from "../components/HelpModal";
import { LayersModal } from "../components/LayersModal";
import { MapCanvas } from "../components/Map";
import { BIHAR_DISTRICTS } from "../data/biharDemoData";
import { fetchDistrictDetail, fetchDistrictForecast, fetchDistricts } from "../services/api";
import { DistrictDetail, DistrictSummary, ForecastPoint, RiskLevel } from "../types/resq";
import { getScoreColor } from "../utils/geoProjection";

function StatusDot({ color = "#7bd6a8" }: { color?: string }) {
  return (
    <span
      className="status-dot"
      style={{ background: color, boxShadow: `0 0 0 3px ${color}1c` }}
    />
  );
}

function SectionLabel({
  children,
  trailing,
}: {
  children: React.ReactNode;
  trailing?: React.ReactNode;
}) {
  return (
    <div className="section-label">
      <span>{children}</span>
      {trailing}
    </div>
  );
}

const filters: { label: string; value: RiskLevel | "ALL"; color?: string }[] = [
  { label: "All districts", value: "ALL" },
  { label: "Extreme", value: "EXTREME", color: "#d83a24" },
  { label: "Very high", value: "VERY HIGH", color: "#ff5a1f" },
  { label: "High", value: "HIGH", color: "#ff8c2a" },
  { label: "Moderate", value: "MODERATE", color: "#ffc857" },
  { label: "Low", value: "LOW", color: "#58b98d" },
];

const riskClass = (band: RiskLevel) => band.toLowerCase().replace(" ", "-");

function ForecastChart({
  selected,
  forecastPoints,
}: {
  selected: DistrictSummary;
  forecastPoints: ForecastPoint[];
}) {
  const [focusIndex, setFocusIndex] = useState<number>(2);

  const displayPoints = useMemo(() => {
    if (forecastPoints && forecastPoints.length > 0) return forecastPoints;
    const baseScore = selected.resq_score;
    const baseTemp = 42.0;
    const hours = ["06:00", "10:00", "15:00", "19:00", "22:00", "06:00", "10:00", "15:00"];
    return hours.map((h, idx) => ({
      valid_time: h,
      forecast_valid_at: h,
      resq_score: Math.max(0, Math.min(100, baseScore + (idx === 2 ? 4.5 : idx * 2 - 4))),
      temperature: baseTemp + (idx === 2 ? 3 : 0),
      relative_humidity: 48,
      wind_speed: 2.8,
      apparent_temperature: baseTemp + 4,
      utci: baseTemp + 2,
      wbgt: 32,
      heat_index: 48,
      risk_class: selected.risk_level,
      confidence: "HIGH",
    }));
  }, [selected, forecastPoints]);

  const scores = displayPoints.map((p) => p.resq_score);
  const temps = displayPoints.map((p) => p.apparent_temperature || p.temperature);

  const width = 530;
  const height = 144;
  const count = displayPoints.length;
  const stepX = count > 1 ? (width - 20) / (count - 1) : 58;

  const makePath = (values: number[], scale = 1.1) =>
    values
      .map(
        (val, i) =>
          `${i === 0 ? "M" : "L"} ${i * stepX + 10} ${
            height - Math.min(130, val * scale) - 10
          }`
      )
      .join(" ");

  const peakPoint = useMemo(() => {
    let max = displayPoints[0];
    displayPoints.forEach((p) => {
      if (p.resq_score > max.resq_score) max = p;
    });
    return max;
  }, [displayPoints]);

  return (
    <div className="forecast-area">
      <div className="forecast-meta">
        <div>
          <SectionLabel
            trailing={
              <span className="muted-inline">
                RISK TRAJECTORY · {selected.district_name.toUpperCase()}
              </span>
            }
          >
            WHEN WILL RISK PEAK?
          </SectionLabel>
          <p className="forecast-note">
            Thermal stress builds through afternoon window in{" "}
            <strong>{selected.district_name}</strong>, peaking at{" "}
            <strong>{peakPoint?.valid_time || "15:00 IST"}</strong>.
          </p>
        </div>
        <div className="peak-readout">
          <span>PEAK RESQ</span>
          <strong style={{ color: getScoreColor(peakPoint?.resq_score || selected.resq_score) }}>
            {peakPoint?.resq_score || selected.resq_score}
          </strong>
          <small>{peakPoint?.valid_time || "15:00 IST"}</small>
        </div>
      </div>

      <div className="chart-shell">
        <div className="chart-ylabels">
          <span>100</span>
          <span>75</span>
          <span>50</span>
          <span>25</span>
          <span>0</span>
        </div>
        <svg
          className="forecast-chart"
          viewBox={`0 0 ${width} ${height}`}
          preserveAspectRatio="none"
          onMouseLeave={() => setFocusIndex(2)}
        >
          <defs>
            <linearGradient id="riskFill" x1="0" y1="0" x2="0" y2="1">
              <stop
                offset="0"
                stopColor={getScoreColor(selected.resq_score)}
                stopOpacity=".36"
              />
              <stop
                offset="1"
                stopColor={getScoreColor(selected.resq_score)}
                stopOpacity="0"
              />
            </linearGradient>
          </defs>

          {[20, 50, 80, 110].map((y) => (
            <line
              key={y}
              x1="0"
              x2={width}
              y1={y}
              y2={y}
              className="chart-grid"
            />
          ))}

          <path
            d={`${makePath(scores, 1.1)} L ${width} ${height - 10} L 10 ${
              height - 10
            } Z`}
            fill="url(#riskFill)"
          />
          <path
            d={makePath(scores, 1.1)}
            className="risk-line"
            style={{ stroke: getScoreColor(selected.resq_score) }}
          />
          <path d={makePath(temps, 0.6)} className="temp-line" />

          {/* Focused timeline marker */}
          <line
            x1={focusIndex * stepX + 10}
            x2={focusIndex * stepX + 10}
            y1="4"
            y2="136"
            className="focus-line"
          />

          {displayPoints.map((p, i) => (
            <circle
              key={i}
              cx={i * stepX + 10}
              cy={height - Math.min(130, p.resq_score * 1.1) - 10}
              r={i === focusIndex ? 5 : 3.5}
              className={i === focusIndex ? "chart-point active" : "chart-point"}
              onMouseEnter={() => setFocusIndex(i)}
              style={{ fill: getScoreColor(p.resq_score) }}
            />
          ))}

          <text x="300" y="20" className="peak-label">
            PEAK WINDOW
          </text>
          <text x="300" y="34" className="peak-label-small">
            {peakPoint?.valid_time} · {peakPoint?.resq_score}
          </text>
        </svg>

        <div className="chart-xlabels">
          {displayPoints.slice(0, 5).map((p, idx) => (
            <span key={idx}>
              {idx === 0
                ? "NOW"
                : idx === 1
                ? "RISING"
                : idx === 2
                ? "PEAK"
                : idx === 3
                ? "RECOVERY"
                : "TOMORROW"}
              <br />
              <b>{p.valid_time}</b>
            </span>
          ))}
        </div>
      </div>

      <div className="forecast-key">
        <span>
          <i
            className="key-risk"
            style={{ background: getScoreColor(selected.resq_score) }}
          />{" "}
          RESQ SCORE
        </span>
        <span>
          <i className="key-temp" /> APPARENT TEMPERATURE
        </span>
        <span className="forecast-window">
          <Zap size={12} /> DANGEROUS WINDOW · 12:00—17:00 IST
        </span>
      </div>
    </div>
  );
}

export default function Home() {
  const [districts, setDistricts] = useState<DistrictSummary[]>([]);
  const [selected, setSelected] = useState<DistrictSummary>(BIHAR_DISTRICTS[0] as any);
  const [districtDetail, setDistrictDetail] = useState<DistrictDetail | null>(null);
  const [forecastPoints, setForecastPoints] = useState<ForecastPoint[]>([]);

  const [activeTab, setActiveTab] = useState<"OVERVIEW" | "DRIVERS" | "ACTION">("OVERVIEW");
  const [activeNav, setActiveNav] = useState<"RISK OVERVIEW" | "FORECAST CYCLES" | "ALERT QUEUE">(
    "RISK OVERVIEW"
  );

  const [filter, setFilter] = useState<RiskLevel | "ALL">("ALL");
  const [search, setSearch] = useState<string>("");
  const [showMobilePanel, setShowMobilePanel] = useState<boolean>(false);
  const [viewMode, setViewMode] = useState<"LIVE DATA" | "DEMO MODE">("DEMO MODE");
  const [notice, setNotice] = useState<string>("");

  const [showHelpModal, setShowHelpModal] = useState<boolean>(false);
  const [showLayersModal, setShowLayersModal] = useState<boolean>(false);

  const [mapLayers, setMapLayers] = useState({
    riskChoropleth: true,
    boundaries: true,
    labels: true,
    thermalPoints: true,
  });

  // Fetch initial district list
  useEffect(() => {
    fetchDistricts().then((data) => {
      setDistricts(data);

      // Default Patna selection
      const patna =
        data.find((d) => d.district_name.toLowerCase() === "patna") || data[0];
      if (patna) {
        setSelected(patna);
      }
    });
  }, []);

  // Fetch detailed intelligence panel data & forecast timeline on district selection
  useEffect(() => {
    if (!selected) return;

    fetchDistrictDetail(selected.district_id || selected.district_name).then(
      (detail) => {
        setDistrictDetail(detail);
      }
    );

    fetchDistrictForecast(selected.district_id || selected.district_name).then(
      (fc) => {
        setForecastPoints(fc);
      }
    );
  }, [selected]);

  const visibleDistricts = useMemo(() => {
    return districts.filter(
      (d) =>
        (filter === "ALL" || d.risk_level === filter) &&
        d.district_name.toLowerCase().includes(search.toLowerCase())
    );
  }, [districts, filter, search]);

  const selectDistrict = (d: DistrictSummary) => {
    setSelected(d);
    setShowMobilePanel(false);
  };

  const showToast = (message: string) => {
    setNotice(message);
    window.setTimeout(() => setNotice(""), 2500);
  };

  const handleToggleLayer = (layerKey: keyof typeof mapLayers) => {
    setMapLayers((prev) => ({ ...prev, [layerKey]: !prev[layerKey] }));
  };

  const handleExportData = () => {
    const exportPayload = {
      timestamp: new Date().toISOString(),
      state: "Bihar",
      selected_district: selected,
      intelligence_detail: districtDetail,
      monitored_districts: visibleDistricts,
    };

    const dataStr =
      "data:text/json;charset=utf-8," +
      encodeURIComponent(JSON.stringify(exportPayload, null, 2));
    const downloadAnchor = document.createElement("a");
    downloadAnchor.setAttribute("href", dataStr);
    downloadAnchor.setAttribute(
      "download",
      `resQ_HeatIntelligence_${selected.district_name}_${new Date().toISOString().slice(0, 10)}.json`
    );
    document.body.appendChild(downloadAnchor);
    downloadAnchor.click();
    downloadAnchor.remove();

    showToast(`Exported heat intelligence report for ${selected.district_name}`);
  };

  const activeAlertsCount = districts.filter((d) => d.resq_score >= 50).length;
  const forecastCycleDate = new Intl.DateTimeFormat("en-GB", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Kolkata",
  })
    .format(new Date())
    .toUpperCase();

  return (
    <div className="app-shell">
      {/* Top Navigation Bar */}
      <header className="topbar">
        <div className="brand-block">
          <div className="brand-mark">
            r<span>e</span>sQ
          </div>
          <div className="brand-divider" />
          <div className="brand-subtitle">
            HEAT RISK
            <br />
            INTELLIGENCE
          </div>
        </div>

        <div className="cycle-block">
          <span className="eyebrow">FORECAST CYCLE</span>
          <strong>
            {forecastCycleDate} <span>·</span> 06:00 IST
          </strong>
          <span className="pipeline">
            <StatusDot /> DATA PIPELINE OPERATIONAL
          </span>
        </div>

        <div className="top-actions">
          <div className="monitored">
            <span className="eyebrow">BIHAR COVERAGE</span>
            <strong>
              38 <small>DISTRICTS</small>
            </strong>
          </div>

          <button
            className={`mode-toggle ${viewMode === "LIVE DATA" ? "live" : ""}`}
            onClick={() =>
              setViewMode(viewMode === "LIVE DATA" ? "DEMO MODE" : "LIVE DATA")
            }
          >
            <span className="mode-dot" /> {viewMode}
          </button>

          <button
            className="icon-button"
            aria-label="Help & Operator Guide"
            onClick={() => setShowHelpModal(true)}
          >
            <CircleHelp size={17} />
          </button>

          <button
            className="icon-button"
            aria-label="Open mobile navigation panel"
            onClick={() => setShowMobilePanel(true)}
          >
            <Menu size={17} />
          </button>
        </div>
      </header>

      {/* Main Workspace Layout */}
      <div className="workspace">
        {/* Left Navigation Sidebar */}
        <aside className="left-rail">
          <div className="rail-top">
            <span className="eyebrow">COMMAND CENTER</span>
            <button
              className="collapse-button"
              onClick={() => showToast("Rail view locked for operational review")}
            >
              <PanelRight size={14} />
            </button>
          </div>

          <nav className="primary-nav">
            <button
              className={`nav-item ${
                activeNav === "RISK OVERVIEW" ? "selected" : ""
              }`}
              onClick={() => setActiveNav("RISK OVERVIEW")}
            >
              <Activity size={15} /> RISK OVERVIEW <span className="nav-count">01</span>
            </button>
            <button
              className={`nav-item ${
                activeNav === "FORECAST CYCLES" ? "selected" : ""
              }`}
              onClick={() => setActiveNav("FORECAST CYCLES")}
            >
              <TrendingUp size={15} /> FORECAST CYCLES
            </button>
            <button
              className={`nav-item ${
                activeNav === "ALERT QUEUE" ? "selected" : ""
              }`}
              onClick={() => setActiveNav("ALERT QUEUE")}
            >
              <ShieldAlert size={15} /> ALERT QUEUE{" "}
              <span className="alert-count">{activeAlertsCount}</span>
            </button>
          </nav>

          {/* Geography Hierarchy */}
          <div className="rail-section">
            <SectionLabel>GEOGRAPHY</SectionLabel>
            <button className="rail-select">
              <MapPin size={13} /> INDIA <ChevronDown size={13} />
            </button>
            <button className="rail-select dim">
              ALL STATES <ChevronRight size={13} />
            </button>
            <button className="rail-select selected">
              <Target size={13} /> BIHAR <ChevronRight size={13} />
            </button>
            <button className="rail-select selected">
              <Target size={13} /> {selected.district_name.toUpperCase()}{" "}
              <span className="rail-score">{selected.resq_score}</span>
            </button>
          </div>

          {/* Search Box */}
          <div className="search-box">
            <Search size={14} />
            <input
              aria-label="Search district"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && visibleDistricts.length > 0) {
                  selectDistrict(visibleDistricts[0]);
                  setSearch("");
                }
              }}
              placeholder="Search district"
            />
            {search && (
              <button onClick={() => setSearch("")} aria-label="Clear search">
                <X size={13} />
              </button>
            )}
          </div>

          {/* Risk Level Filters */}
          <div className="rail-section risk-filter">
            <SectionLabel trailing={<SlidersHorizontal size={13} />}>
              RISK FILTER
            </SectionLabel>
            {filters.map((item) => {
              const count =
                item.value === "ALL"
                  ? districts.length
                  : districts.filter((d) => d.risk_level === item.value).length;

              return (
                <button
                  key={item.value}
                  className={`filter-item ${
                    filter === item.value ? "active" : ""
                  }`}
                  onClick={() => setFilter(item.value)}
                >
                  <span
                    className="filter-swatch"
                    style={{ background: item.color || "#86aab1" }}
                  />
                  {item.label}
                  <span className="filter-number">{count}</span>
                </button>
              );
            })}
          </div>

          <div className="rail-footer">
            <div className="legend-mini">
              <span className="legend-mini-dot" /> SYSTEMS NOMINAL
            </div>
            <span className="version">resQ / 0.9.4</span>
          </div>
        </aside>

        {/* Main Stage View */}
        <main className="main-stage">
          <div className="stage-heading">
            <div>
              <span className="eyebrow">BIHAR · HYPERLOCAL HEAT RISK</span>
              <h1>
                Risk overview <span>/</span> {activeNav.toLowerCase()}
              </h1>
            </div>
            <div className="stage-tools">
              <button onClick={() => setShowLayersModal(true)}>
                <Filter size={14} /> LAYERS
              </button>
              <button onClick={handleExportData}>
                <ArrowUpRight size={14} /> EXPORT
              </button>
            </div>
          </div>

          {activeNav === "RISK OVERVIEW" && (
            <>
              <div className="map-wrap">
                <MapCanvas
                  districts={visibleDistricts.length ? visibleDistricts : districts}
                  selectedDistrict={selected}
                  onSelectDistrict={selectDistrict}
                  layers={mapLayers}
                  onToggleLayers={() => setShowLayersModal(true)}
                />
              </div>

              {/* Bottom Intelligence Summary Strip */}
              <div className="bottom-strip">
                <div className="strip-title">
                  <span className="eyebrow">ANALYTICAL INTELLIGENCE</span>
                  <strong>
                    OBSERVE <span>→</span> UNDERSTAND <span>→</span> PREDICT{" "}
                    <span>→</span> ACT
                  </strong>
                </div>

                <div className="strip-stat">
                  <span className="strip-icon hot">
                    <Flame size={14} />
                  </span>
                  <span>
                    <b>
                      {
                        districts.filter(
                          (d) =>
                            d.risk_level === "EXTREME" ||
                            d.risk_level === "VERY HIGH"
                        ).length
                      }
                    </b>
                    <small>EXTREME / VERY HIGH</small>
                  </span>
                </div>

                <div className="strip-stat">
                  <span className="strip-icon cool">
                    <Thermometer size={14} />
                  </span>
                  <span>
                    <b>
                      {districtDetail?.historical?.anomaly || "+4.2°C"}
                    </b>
                    <small>BASELINE ANOMALY</small>
                  </span>
                </div>

                <div className="strip-stat">
                  <span className="strip-icon cyan">
                    <Waves size={14} />
                  </span>
                  <span>
                    <b>15:00</b>
                    <small>NEXT PEAK WINDOW</small>
                  </span>
                </div>

                <button
                  className="strip-open"
                  onClick={() => setShowMobilePanel(true)}
                >
                  OPEN DISTRICT INTELLIGENCE <ChevronRight size={15} />
                </button>
              </div>
            </>
          )}

          {activeNav === "FORECAST CYCLES" && (
            <ForecastCyclesView
              districts={districts}
              onSelectDistrict={(d) => {
                selectDistrict(d);
                setActiveNav("RISK OVERVIEW");
              }}
            />
          )}

          {activeNav === "ALERT QUEUE" && (
            <AlertQueueView
              districts={districts}
              onSelectDistrict={(d) => {
                selectDistrict(d);
                setActiveNav("RISK OVERVIEW");
              }}
            />
          )}
        </main>

        {/* Right District Intelligence Panel */}
        <aside
          className={`right-panel ${showMobilePanel ? "mobile-open" : ""}`}
        >
          <div className="panel-head">
            <div>
              <span className="eyebrow">SELECTED DISTRICT</span>
              <h2>{selected.district_name}</h2>
              <p>
                {selected.state_name || "Bihar"} <span>·</span> IN{" "}
                <span className="panel-live">
                  <StatusDot /> SELECTED
                </span>
              </p>
            </div>
            <button
              className="panel-close"
              onClick={() => setShowMobilePanel(false)}
            >
              <X size={16} />
            </button>
          </div>

          <div className="panel-tabs">
            {(["OVERVIEW", "DRIVERS", "ACTION"] as const).map((tab) => (
              <button
                key={tab}
                className={activeTab === tab ? "active" : ""}
                onClick={() => setActiveTab(tab)}
              >
                {tab}
              </button>
            ))}
          </div>

          {activeTab === "OVERVIEW" && (
            <>
              {/* Score Meter */}
              <section className="score-section">
                <div className="score-label">
                  RESQ SCORE{" "}
                  <span>CONFIDENCE {districtDetail?.confidence || "HIGH"}</span>
                </div>

                <div className="score-row">
                  <strong style={{ color: getScoreColor(selected.resq_score) }}>
                    {selected.resq_score}
                  </strong>
                  <div className="score-band">
                    <span className={`risk-tag ${riskClass(selected.risk_level)}`}>
                      {selected.risk_level}
                    </span>
                    <small>MODEL OUTPUT / 06:00 IST</small>
                  </div>
                </div>

                <div className="score-scale">
                  <span
                    style={{
                      width: `${selected.resq_score}%`,
                      background: getScoreColor(selected.resq_score),
                    }}
                  />
                  <i style={{ left: `${selected.resq_score}%` }} />
                </div>

                <div className="score-scale-labels">
                  <span>LOW</span>
                  <span>MODERATE</span>
                  <span>HIGH</span>
                  <span>EXTREME</span>
                </div>
              </section>

              {/* Priority Banner */}
              <section className="priority-block">
                <div className="priority-top">
                  <span>
                    <AlertTriangle size={13} /> CURRENT PRIORITY
                  </span>
                  <b>{selected.alert_priority || "P1"}</b>
                </div>
                <strong>Prepare heat-health response</strong>
                <p>
                  Peak thermal stress is expected during the afternoon window in{" "}
                  {selected.district_name}.
                </p>
              </section>

              {/* Thermal Stress Metrics */}
              <section className="metric-section">
                <SectionLabel>THERMAL STRESS METRICS</SectionLabel>
                <div className="metric-grid">
                  <div className="metric">
                    <span>UTCI Index</span>
                    <strong>
                      {districtDetail?.thermal?.utci ?? 44.5}
                      <span>°C</span>
                    </strong>
                    <small>VERY STRONG</small>
                  </div>

                  <div className="metric">
                    <span>WBGT Strain</span>
                    <strong>
                      {districtDetail?.thermal?.wbgt ?? 32.5}
                      <span>°C</span>
                    </strong>
                    <small>HIGH STRAIN</small>
                  </div>

                  <div className="metric">
                    <span>Heat Index</span>
                    <strong>
                      {districtDetail?.thermal?.heat_index ?? 48.2}
                      <span>°C</span>
                    </strong>
                    <small>DANGER</small>
                  </div>
                </div>
              </section>

              {/* Historical Context */}
              <section className="context-section">
                <SectionLabel
                  trailing={
                    <span className="delta">
                      {districtDetail?.historical?.anomaly || "+4.2°C"}
                    </span>
                  }
                >
                  HISTORICAL CONTEXT
                </SectionLabel>
                <div className="context-row">
                  <div className="sparkline">
                    <span />
                    <span />
                    <span />
                    <span />
                    <span />
                    <span />
                    <span className="hot" />
                    <span className="hot" />
                    <span className="hot" />
                  </div>
                  <p>ANOMALY RELATIVE TO 1991—2020 BASELINE</p>
                </div>
              </section>

              {/* Drivers Summary */}
              <section className="drivers-section">
                <SectionLabel
                  trailing={
                    <button
                      className="text-action"
                      onClick={() => setActiveTab("DRIVERS")}
                    >
                      VIEW WHY <ChevronRight size={13} />
                    </button>
                  }
                >
                  WHY IS {selected.district_name.toUpperCase()} AT RISK?
                </SectionLabel>

                <ol>
                  {districtDetail?.drivers ? (
                    districtDetail.drivers.map((drv, idx) => (
                      <li key={idx}>
                        <span>0{idx + 1}</span> {drv}
                      </li>
                    ))
                  ) : (
                    <>
                      <li>
                        <span>01</span>Extreme thermal stress loading
                      </li>
                      <li>
                        <span>02</span>Persistent afternoon heat window
                      </li>
                      <li>
                        <span>03</span>Poor nighttime thermal discharge
                      </li>
                    </>
                  )}
                </ol>
              </section>
            </>
          )}

          {activeTab === "DRIVERS" && (
            <div className="tab-content">
              <SectionLabel>MODEL EXPLANATION</SectionLabel>
              <div className="explain-hero">
                <Zap size={17} />
                <strong>Thermal stress is the lead risk driver.</strong>
                <p>
                  The resQ model combines apparent temperature, humidity,
                  nighttime thermal recovery, exposure, and historical baseline
                  anomalies.
                </p>
              </div>

              <div className="driver-list">
                {districtDetail?.drivers?.map((drv, idx) => (
                  <div key={idx}>
                    <span>0{idx + 1}</span>
                    <b>RISK DRIVER</b>
                    <strong>{drv}</strong>
                  </div>
                )) || (
                  <>
                    <div>
                      <span>01</span>
                      <b>EXTREME THERMAL STRESS</b>
                      <strong>{districtDetail?.thermal?.utci || 44.5}°C UTCI</strong>
                    </div>
                    <div>
                      <span>02</span>
                      <b>CLIMATOLOGICAL ANOMALY</b>
                      <strong>
                        {districtDetail?.historical?.anomaly || "+4.2°C"} ANOMALY
                      </strong>
                    </div>
                  </>
                )}
              </div>
            </div>
          )}

          {activeTab === "ACTION" && (
            <div className="tab-content">
              <SectionLabel>RESPONSE PLAYBOOK</SectionLabel>
              <div className="action-list">
                <div>
                  <span className="action-index">01</span>
                  <p>
                    <b>CITIZEN RESPONSE</b>
                    {districtDetail?.actions?.citizen?.[0] ||
                      "Reduce prolonged outdoor exposure during afternoon peak hours."}
                  </p>
                </div>

                <div>
                  <span className="action-index">02</span>
                  <p>
                    <b>OUTDOOR WORKERS</b>
                    {districtDetail?.actions?.workers?.[0] ||
                      "Schedule high-exertion labor outside peak thermal heat window."}
                  </p>
                </div>

                <div>
                  <span className="action-index">03</span>
                  <p>
                    <b>MUNICIPAL AUTHORITY</b>
                    {districtDetail?.actions?.authority?.[0] ||
                      "Deploy hydrated rest stops and emergency water supply."}
                  </p>
                </div>

                <div>
                  <span className="action-index">04</span>
                  <p>
                    <b>HEALTH SERVICES</b>
                    {districtDetail?.actions?.health?.[0] ||
                      "Increase emergency heat-stroke bed readiness at primary care centers."}
                  </p>
                </div>
              </div>
            </div>
          )}

          <div className="panel-footer">
            <span>
              <Eye size={13} /> PANEL SYNCHRONIZED
            </span>
            <button
              onClick={() =>
                showToast(`Added ${selected.district_name} to priority watchlist`)
              }
            >
              ADD TO WATCHLIST <Plus size={13} />
            </button>
          </div>
        </aside>
      </div>

      {/* Bottom Trajectory Forecast Strip */}
      <section className="forecast-strip">
        <ForecastChart selected={selected} forecastPoints={forecastPoints} />
      </section>

      {/* Modals & Toast Notices */}
      <HelpModal
        isOpen={showHelpModal}
        onClose={() => setShowHelpModal(false)}
      />

      <LayersModal
        isOpen={showLayersModal}
        onClose={() => setShowLayersModal(false)}
        layers={mapLayers}
        onToggleLayer={handleToggleLayer}
      />

      <div className={`toast-note ${notice ? "visible" : ""}`}>{notice}</div>
    </div>
  );
}
