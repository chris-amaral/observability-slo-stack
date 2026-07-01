"""Serviço FastAPI instrumentado para observabilidade e SLO-as-code.

Expõe métricas Prometheus (Counter e Histogram) rotuladas por método, template
de rota e status. Usamos o TEMPLATE de rota (ex.: /work) e nunca o path bruto
com parâmetros, evitando cardinalidade explosiva e vazamento de PII nos labels.
"""
from __future__ import annotations

import asyncio
import random
import time

from fastapi import FastAPI, Request, Response
from fastapi.responses import PlainTextResponse
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)

# Registry dedicado: facilita teste isolado e evita colisão com o registry global.
REGISTRY = CollectorRegistry()

REQUEST_COUNT = Counter(
    "http_requests_total",
    "Total de requisições HTTP processadas.",
    labelnames=("method", "route", "status"),
    registry=REGISTRY,
)

REQUEST_LATENCY = Histogram(
    "http_request_duration_seconds",
    "Duração das requisições HTTP em segundos.",
    labelnames=("method", "route"),
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
    registry=REGISTRY,
)

app = FastAPI(title="observability-slo-stack", version="1.0.0")

# Prontidão: em cenário real dependeria de checks externos (DB, cache, fila).
_READY = True


def _route_template(request: Request) -> str:
    """Retorna o TEMPLATE da rota (ex.: /items/{id}) e nunca o path com valores.

    Sem match (404), devolvemos um rótulo genérico para não explodir cardinalidade
    nem registrar PII de paths arbitrários enviados por clientes.
    """
    route = request.scope.get("route")
    if route is not None and getattr(route, "path", None):
        return route.path
    return "__unmatched__"


@app.middleware("http")
async def prometheus_middleware(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    route = _route_template(request)
    elapsed = time.perf_counter() - start
    REQUEST_COUNT.labels(
        method=request.method, route=route, status=str(response.status_code)
    ).inc()
    REQUEST_LATENCY.labels(method=request.method, route=route).observe(elapsed)
    return response


@app.get("/healthz", response_class=PlainTextResponse)
async def healthz() -> str:
    """Liveness: processo vivo. Não deve depender de dependências externas."""
    return "ok"


@app.get("/readyz")
async def readyz(response: Response):
    """Readiness: pronto para receber tráfego."""
    if not _READY:
        response.status_code = 503
        return {"status": "not-ready"}
    return {"status": "ready"}


@app.get("/work")
async def work(fail: float = 0.0, max_ms: int = 300):
    """Endpoint de demonstração com latência simulada e erro opcional.

    - `fail`: probabilidade (0..1) de responder 500, para exercitar SLO/alertas.
    - `max_ms`: teto da latência simulada em milissegundos.
    """
    delay = random.uniform(0, max(0, max_ms) / 1000.0)
    await asyncio.sleep(delay)
    if random.random() < fail:
        return Response(content='{"status":"error"}', status_code=500,
                        media_type="application/json")
    return {"status": "done", "latency_ms": round(delay * 1000, 2)}


@app.get("/metrics")
async def metrics() -> Response:
    """Exposição no formato texto do Prometheus."""
    data = generate_latest(REGISTRY)
    return Response(content=data, media_type=CONTENT_TYPE_LATEST)
