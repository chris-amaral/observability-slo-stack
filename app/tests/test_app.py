"""Testes do serviço FastAPI instrumentado.

Cobrem health/ready, exposição de métricas e a garantia de que os labels usam
TEMPLATE de rota (sem PII / sem cardinalidade explosiva).
"""
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_healthz():
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.text == "ok"


def test_readyz():
    resp = client.get("/readyz")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ready"


def test_work_ok():
    resp = client.get("/work", params={"max_ms": 5})
    assert resp.status_code == 200
    assert resp.json()["status"] == "done"


def test_metrics_endpoint_exposes_prometheus():
    # Gera ao menos uma requisição contabilizada antes de raspar as métricas.
    client.get("/work", params={"max_ms": 1})
    resp = client.get("/metrics")
    assert resp.status_code == 200
    body = resp.text
    assert "http_requests_total" in body
    assert "http_request_duration_seconds" in body


def test_labels_use_route_template_not_raw_path():
    # Requisição a rota inexistente com "PII" no path não deve virar label.
    client.get("/work", params={"max_ms": 1})
    client.get("/users/cpf-12345678900/orders")  # 404, path com dado sensível
    body = client.get("/metrics").text
    # O template /work deve aparecer; o path bruto sensível NÃO.
    assert 'route="/work"' in body
    assert "cpf-12345678900" not in body
    # Rotas sem match caem no rótulo genérico controlado.
    assert 'route="__unmatched__"' in body
