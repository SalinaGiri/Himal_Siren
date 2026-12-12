"""API smoke tests. Endpoints that need built results return 503 until `make` has run."""

from __future__ import annotations

from fastapi.testclient import TestClient

from himal_siren import config as C
from himal_siren.api.app import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_edge_simulate_lists_synthetic_scenarios_or_503():
    r = client.get("/edge/simulate")
    if (C.RESULTS / "edge_scenarios.json").exists():
        assert r.status_code == 200 and r.json()["SYNTHETIC"] is True
    else:
        assert r.status_code == 503


def test_unknown_basin_404_or_503():
    r = client.get("/forecast/not_a_basin")
    assert r.status_code in (404, 503)


def test_validation_and_alerts_when_built():
    if not (C.RESULTS / "metrics.json").exists():
        return
    assert client.get("/validation").status_code == 200
    r = client.get("/alerts/bagmati_khokana", params={"cloud_up": False, "mesh_up": False, "edge_score": 0.95})
    assert r.status_code == 200
    j = r.json()
    assert j["level"] == "EVACUATE" and j["mode"] == "C_local_only" and j["channels"] == ["siren"]
