from fastapi.testclient import TestClient

from api import app, district_id_from_properties


client = TestClient(app)


def test_geography_reuses_feature_collection_and_adds_stable_join_id():
    response = client.get("/api/v1/geography/districts")
    assert response.status_code == 200
    payload = response.json()
    assert payload["type"] == "FeatureCollection"
    assert len(payload["features"]) == 760
    first = payload["features"][0]["properties"]
    assert first["district_id"] == district_id_from_properties(first)


def test_demo_contract_exposes_all_risk_bands_without_frontend_calculation():
    response = client.get("/api/v1/districts?mode=demo")
    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] == "demo"
    assert "not live observations" in payload["demo_notice"]
    available = [item for item in payload["districts"] if item["data_available"]]
    assert {item["risk_level"] for item in available} == {
        "LOW", "MODERATE", "HIGH", "VERY_HIGH", "EXTREME"
    }
    assert all(0 <= item["resq_score"] <= 100 for item in available)


def test_live_mode_keeps_districts_visible_but_has_no_fabricated_scores():
    response = client.get("/api/v1/districts?mode=live")
    assert response.status_code == 200
    payload = response.json()
    assert payload["mode"] == "live"
    assert all(item["resq_score"] is None for item in payload["districts"])
    assert all(item["risk_level"] is None for item in payload["districts"])


def test_detail_returns_unavailable_live_district_and_demo_intelligence():
    live = client.get("/api/v1/districts/15_261?mode=live")
    demo = client.get("/api/v1/districts/15_261?mode=demo")
    assert live.status_code == 200
    assert live.json()["data_available"] is False
    assert demo.status_code == 200
    assert demo.json()["resq_score"] == 18
    assert demo.json()["risk_level"] == "LOW"
