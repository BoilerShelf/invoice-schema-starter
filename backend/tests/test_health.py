from fastapi.testclient import TestClient

from main import create_app


def test_health_works_without_a_key():
    response = TestClient(create_app()).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
