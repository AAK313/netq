import numpy as np
from fastapi.testclient import TestClient

from app import main
from ml.train import generate


class FakeModel:
    def predict_proba(self, X):
        return np.array([[0.2, 0.8]] * len(X))


def fake_load():
    main.state.update(model=FakeModel(), version="1", stats={"sessions": 10})


def test_data():
    df = generate(n=1000)
    assert len(df) == 1000
    assert 0 < df.dropped.mean() < 1


def test_api(monkeypatch):
    monkeypatch.setattr(main, "load_model", fake_load)
    with TestClient(main.app) as c:
        assert c.get("/health").status_code == 200
        assert c.get("/stats").json()["sessions"] == 10
        body = {"region": "cairo", "operator": "op_a",
                "latency_ms": 100, "throughput": 5}
        assert c.post("/predict", json=body).json()["dropped"] is True
        assert c.post("/predict", json={**body, "region": "x"}).status_code == 422
        assert "http_requests_total" in c.get("/metrics").text
