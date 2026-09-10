import { describe, expect, it } from "vitest";
import { BIHAR_DISTRICTS } from "../data/biharDemoData";
import { fetchDistrictDetail, fetchDistricts } from "../services/api";
import { getScoreColor, getScoreRiskClass } from "../utils/geoProjection";

describe("resQ Frontend Unit Tests", () => {
  it("verifies universal RESQ score risk classification thresholds", () => {
    expect(getScoreRiskClass(88)).toBe("EXTREME");
    expect(getScoreRiskClass(82)).toBe("VERY HIGH");
    expect(getScoreRiskClass(65)).toBe("HIGH");
    expect(getScoreRiskClass(38)).toBe("MODERATE");
    expect(getScoreRiskClass(15)).toBe("LOW");
  });

  it("verifies semantic color mapping for risk bands", () => {
    expect(getScoreColor(90)).toBe("#d83a24"); // EXTREME
    expect(getScoreColor(82)).toBe("#ff5a1f"); // VERY HIGH
    expect(getScoreColor(60)).toBe("#ff8c2a"); // HIGH
    expect(getScoreColor(35)).toBe("#ffc857"); // MODERATE
    expect(getScoreColor(10)).toBe("#58b98d"); // LOW
  });

  it("verifies complete 38 Bihar district dataset loading", async () => {
    const districts = await fetchDistricts();
    expect(districts.length).toBe(38);
    const patna = districts.find((d) => d.district_name === "Patna");
    expect(patna).toBeDefined();
    expect(patna?.resq_score).toBe(82.0);
    expect(patna?.risk_level).toBe("VERY HIGH");
  });

  it("verifies Patna detailed intelligence panel structure", async () => {
    const patnaDetail = await fetchDistrictDetail("Patna");
    expect(patnaDetail.district_name).toBe("Patna");
    expect(patnaDetail.resq_score).toBe(82.0);
    expect(patnaDetail.thermal.temperature).toBeDefined();
    expect(patnaDetail.thermal.utci).toBeDefined();
    expect(patnaDetail.actions.citizen.length).toBeGreaterThan(0);
    expect(patnaDetail.drivers.length).toBeGreaterThan(0);
  });

  it("verifies Gaya extreme district score and risk level", async () => {
    const gayaDetail = await fetchDistrictDetail("Gaya");
    expect(gayaDetail.district_name).toBe("Gaya");
    expect(gayaDetail.resq_score).toBe(88.5);
    expect(gayaDetail.risk_level).toBe("EXTREME");
  });
});
