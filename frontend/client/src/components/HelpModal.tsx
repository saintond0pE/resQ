import React from "react";
import { CircleHelp, X, Zap, ShieldAlert, Activity, Thermometer } from "lucide-react";

interface HelpModalProps {
  isOpen: boolean;
  onClose: () => void;
}

export const HelpModal: React.FC<HelpModalProps> = ({ isOpen, onClose }) => {
  if (!isOpen) return null;

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        backgroundColor: "rgba(3, 10, 12, 0.78)",
        backdropFilter: "blur(6px)",
        display: "grid",
        placeItems: "center",
        zIndex: 50,
        padding: "20px",
      }}
      onClick={onClose}
    >
      <div
        style={{
          width: "min(560px, 94vw)",
          background: "#0f1c21",
          border: "1px solid rgba(164, 195, 190, 0.22)",
          borderRadius: "6px",
          padding: "24px",
          color: "#d9e0dc",
          boxShadow: "0 20px 40px rgba(0,0,0,0.6)",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
            <CircleHelp size={20} color="#75d7d5" />
            <h3 style={{ margin: 0, fontSize: "16px", color: "#eef3ed", fontFamily: "'Space Grotesk', sans-serif" }}>
              resQ Operator Guide & Methodology
            </h3>
          </div>
          <button
            onClick={onClose}
            style={{
              background: "transparent",
              border: 0,
              color: "#78908b",
              cursor: "pointer",
              padding: "4px",
            }}
          >
            <X size={18} />
          </button>
        </div>

        <div style={{ marginTop: "18px", display: "grid", gap: "14px", fontSize: "11px", color: "#a5b8b3", lineHeight: 1.5 }}>
          <div style={{ background: "#15252a", padding: "12px", borderRadius: "4px", borderLeft: "3px solid #75d7d5" }}>
            <strong style={{ color: "#dcece7", display: "block", marginBottom: "4px" }}>Universal RESQ Score (0–100)</strong>
            Quantifies human heat risk by integrating thermal stress (UTCI, WBGT, Heat Index), environmental exposure, historical climatological anomalies, and temporal persistence.
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "10px" }}>
            <div style={{ background: "#122125", padding: "10px", borderRadius: "4px" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "6px", color: "#ff8754", fontWeight: 700, marginBottom: "4px" }}>
                <Thermometer size={14} /> Thermal Indices
              </div>
              UTCI (Universal Thermal Climate Index), WBGT (Wet Bulb Globe Temp), and NWS Heat Index measure human physiological heat strain.
            </div>

            <div style={{ background: "#122125", padding: "10px", borderRadius: "4px" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "6px", color: "#75d7d5", fontWeight: 700, marginBottom: "4px" }}>
                <Activity size={14} /> GIS Choropleth
              </div>
              Interactive Bihar district vector map. Click any district to update national risk analytics, drivers, response playbook, and trajectory graph.
            </div>
          </div>

          <div style={{ background: "#122125", padding: "10px", borderRadius: "4px" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "6px", color: "#ff7545", fontWeight: 700, marginBottom: "4px" }}>
              <ShieldAlert size={14} /> Operational Response
            </div>
            Provides targeted action recommendations for Citizens, Outdoor Workers, Municipal Authorities, and Health Services based on priority band.
          </div>
        </div>

        <div style={{ marginTop: "20px", display: "flex", justifyContent: "flex-end" }}>
          <button
            onClick={onClose}
            style={{
              background: "#173236",
              border: "1px solid #75d7d5",
              color: "#d8f6ed",
              padding: "7px 16px",
              borderRadius: "4px",
              fontFamily: "IBM Plex Mono, monospace",
              fontSize: "10px",
              cursor: "pointer",
            }}
          >
            CLOSE GUIDE
          </button>
        </div>
      </div>
    </div>
  );
};
