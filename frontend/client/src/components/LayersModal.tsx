import React from "react";
import { Layers3, X, Check } from "lucide-react";

interface LayersModalProps {
  isOpen: boolean;
  onClose: () => void;
  layers: {
    riskChoropleth: boolean;
    boundaries: boolean;
    labels: boolean;
    thermalPoints: boolean;
  };
  onToggleLayer: (layerKey: keyof LayersModalProps["layers"]) => void;
}

export const LayersModal: React.FC<LayersModalProps> = ({
  isOpen,
  onClose,
  layers,
  onToggleLayer,
}) => {
  if (!isOpen) return null;

  const layerOptions: { key: keyof LayersModalProps["layers"]; label: string; desc: string }[] = [
    {
      key: "riskChoropleth",
      label: "RESQ Risk Choropleth",
      desc: "District polygon fills colored by universal RESQ risk score (0-100)",
    },
    {
      key: "boundaries",
      label: "District Boundaries",
      desc: "Vector Census 2011 administrative district borders",
    },
    {
      key: "labels",
      label: "District Name & Score Labels",
      desc: "Overlay labels showing district names and current risk scores",
    },
    {
      key: "thermalPoints",
      label: "Thermal Hotspot Points",
      desc: "Pulsing indicators over severe thermal hazard locations",
    },
  ];

  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        backgroundColor: "rgba(3, 10, 12, 0.75)",
        backdropFilter: "blur(4px)",
        display: "grid",
        placeItems: "center",
        zIndex: 50,
        padding: "20px",
      }}
      onClick={onClose}
    >
      <div
        style={{
          width: "min(460px, 92vw)",
          background: "#0f1c21",
          border: "1px solid rgba(164, 195, 190, 0.22)",
          borderRadius: "6px",
          padding: "20px",
          color: "#d9e0dc",
          boxShadow: "0 20px 40px rgba(0,0,0,0.6)",
        }}
        onClick={(e) => e.stopPropagation()}
      >
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
            <Layers3 size={18} color="#75d7d5" />
            <h3 style={{ margin: 0, fontSize: "14px", color: "#eef3ed", fontFamily: "'Space Grotesk', sans-serif" }}>
              Map Layer Controls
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
            <X size={16} />
          </button>
        </div>

        <div style={{ marginTop: "16px", display: "grid", gap: "10px" }}>
          {layerOptions.map((opt) => {
            const active = layers[opt.key];
            return (
              <div
                key={opt.key}
                onClick={() => onToggleLayer(opt.key)}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  padding: "12px",
                  background: active ? "rgba(117,215,213,0.08)" : "#132328",
                  border: `1px solid ${active ? "rgba(117,215,213,0.3)" : "rgba(164,195,190,0.12)"}`,
                  borderRadius: "4px",
                  cursor: "pointer",
                  transition: "all 140ms ease",
                }}
              >
                <div>
                  <div style={{ fontWeight: 600, color: active ? "#d8f6ed" : "#b0c2be", fontSize: "12px" }}>
                    {opt.label}
                  </div>
                  <div style={{ fontSize: "9px", color: "#6e8782", marginTop: "2px" }}>
                    {opt.desc}
                  </div>
                </div>
                <div
                  style={{
                    width: "20px",
                    height: "20px",
                    borderRadius: "3px",
                    background: active ? "#75d7d5" : "transparent",
                    border: `1px solid ${active ? "#75d7d5" : "#5d7773"}`,
                    display: "grid",
                    placeItems: "center",
                    color: "#071113",
                  }}
                >
                  {active && <Check size={14} strokeWidth={3} />}
                </div>
              </div>
            );
          })}
        </div>

        <div style={{ marginTop: "18px", display: "flex", justifyContent: "flex-end" }}>
          <button
            onClick={onClose}
            style={{
              background: "#173236",
              border: "1px solid #75d7d5",
              color: "#d8f6ed",
              padding: "6px 14px",
              borderRadius: "4px",
              fontFamily: "IBM Plex Mono, monospace",
              fontSize: "10px",
              cursor: "pointer",
            }}
          >
            APPLY LAYERS
          </button>
        </div>
      </div>
    </div>
  );
};
