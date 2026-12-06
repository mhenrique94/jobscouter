from fastapi.testclient import TestClient
from fastapi import FastAPI
from jobscouter.api.routes.health import router as health_router


app = FastAPI()
app.include_router(health_router, prefix ="/api/v1")

client = TestClient(app)


def test_read_health_get():
    response = client.get("/api/v1/health")
    assert response.status_code ==  200
    data = response.json()

    assert data["status"] == "ok"
    assert isinstance(data["version"], str)