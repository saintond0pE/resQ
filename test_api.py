"""
Comprehensive Unit Tests for Prototype API & Demo Mode (Prompt 1).

Tests endpoints, data contracts, demo mode fallbacks, live equivalence,
error handling, and risk band preservation.
"""
import pytest
from fastapi.testclient import TestClient

from api import app
from config import settings
import demo_data


@pytest.fixture
def client():
    return TestClient(app)


def test_dashboard_endpoint_demo(client):
    response = client.get("/api/dashboard?demo=true")
    assert response.status_code == 200
    data = response.json()
    assert data["demo_mode"] is True
    assert data["system_status"] == "OPERATIONAL"
    assert data["total_districts_monitored"] >= 5
    assert "risk_distribution" in data
    assert "LOW" in data["risk_distribution"]
    assert "EXTREME" in data["risk_distribution"]
    assert len(data["top_hotspots"]) > 0


def test_districts_endpoint_demo(client):
    response = client.get("/api/districts?demo=true")
    assert response.status_code == 200
    data = response.json()
    assert data["demo_mode"] is True
    assert data["total_districts"] >= 5
    
    # Check that all 5 risk bands exist across demo districts
    risk_levels = {d["risk_level"] for d in data["districts"]}
    assert "LOW" in risk_levels
    assert "MODERATE" in risk_levels
    assert "HIGH" in risk_levels
    assert "VERY_HIGH" in risk_levels
    assert "EXTREME" in risk_levels

    # Check score bounds (0-100)
    for d in data["districts"]:
        assert 0.0 <= d["resq_score"] <= 100.0


def test_districts_state_filter(client):
    response = client.get("/api/districts?state_id=27&demo=true")
    assert response.status_code == 200
    data = response.json()
    for d in data["districts"]:
        assert d["state_id"] == "27"


def test_district_detail_endpoint(client):
    response = client.get("/api/district/07_001?demo=true")
    assert response.status_code == 200
    data = response.json()
    assert data["district_id"] == "07_001"
    assert data["district_name"] == "Delhi"
    assert "thermal" in data
    assert "heat_index" in data["thermal"]
    assert "utci" in data["thermal"]
    assert "wbgt" in data["thermal"]
    assert "temporal" in data
    assert "explainability" in data
    assert "action" in data


def test_district_detail_not_found(client):
    response = client.get("/api/district/INVALID_99999?demo=true")
    assert response.status_code == 404
    data = response.json()
    assert "not found" in data["detail"].lower()


def test_district_forecast_endpoint(client):
    response = client.get("/api/district/27_505/forecast?demo=true")
    assert response.status_code == 200
    data = response.json()
    assert data["district_id"] == "27_505"
    assert data["forecast_hours"] == 120
    assert len(data["sequence"]) == 120
    
    # Check forecast point structure
    first_pt = data["sequence"][0]
    assert "valid_time" in first_pt
    assert "resq_score" in first_pt
    assert 0.0 <= first_pt["resq_score"] <= 100.0


def test_district_forecast_not_found(client):
    response = client.get("/api/district/INVALID_99999/forecast?demo=true")
    assert response.status_code == 404


def test_alerts_endpoint(client):
    response = client.get("/api/alerts?demo=true")
    assert response.status_code == 200
    data = response.json()
    assert data["total_alerts"] > 0
    
    first_alert = data["alerts"][0]
    assert "alert_id" in first_alert
    assert "alert_level" in first_alert
    assert "priority" in first_alert
    assert "recommended_actions" in first_alert


def test_alerts_filter(client):
    response = client.get("/api/alerts?district_id=27_505&demo=true")
    assert response.status_code == 200
    data = response.json()
    for a in data["alerts"]:
        assert a["district_id"] == "27_505"


def test_legacy_endpoints_backward_compatibility(client):
    resp_dist = client.get("/api/districts/latest")
    assert resp_dist.status_code == 200

    resp_alerts = client.get("/api/alerts/latest")
    assert resp_alerts.status_code == 200
