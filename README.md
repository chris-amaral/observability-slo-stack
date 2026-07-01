# observability-slo-stack

[![CI](https://github.com/chris-amaral/observability-slo-stack/actions/workflows/ci.yml/badge.svg)](https://github.com/chris-amaral/observability-slo-stack/actions/workflows/ci.yml)

Stack de **observabilidade** (Prometheus + Grafana + Loki) com **SLO-as-code** e
alertas de **error budget por burn rate multi-janela**, em torno de um serviço FastAPI
instrumentado. Foco em SRE: métricas RED, SLOs versionados, alertas acionáveis e
runbook operacional.

## Sobre

Um serviço HTTP raramente cai de vez — ele *degrada*. Este projeto mostra como medir
essa degradação com SLI/SLO, alertar sobre o **consumo do orçamento de erro** (e não
sobre thresholds nervosos) e dar ao on-call um runbook no padrão
DETECTAR → MITIGAR → RESOLVER → DOCUMENTAR. Tudo sobe localmente via Docker Compose e
existe como arquitetura-alvo K8s validada no CI.

## O que este projeto demonstra

| Área | Demonstração |
|---|---|
| Instrumentação | `Counter` + `Histogram` Prometheus por método/rota/status, label por **template de rota** (sem PII, sem explosão de cardinalidade) |
| SLO-as-code | Recording rules + SLO 99,9% versionados em `prometheus/rules/` |
| Alertas | Burn rate multi-janela: **FastBurn 14,4x** (5m∧1h) e **SlowBurn 6x** (30m∧6h) |
| Dashboards | Grafana provisionado: RPS, 5xx, p95/p99, burn rate |
| Logs | Loki + Promtail, correlação por label de serviço |
| Kubernetes | Deployment/Service/ServiceMonitor/PrometheusRule (arquitetura-alvo validada) |
| CI/CD | pytest, docker build, kubeconform, Trivy + Checkov |
| Docs SRE | ADR, runbook de alertas, definição de SLO |

## Estrutura

```
app/            Serviço FastAPI instrumentado + testes pytest
prometheus/     prometheus.yml, recording rules, slo-alerts, alertmanager
grafana/        dashboard-slo.json + provisioning (datasource + dashboard)
loki/ promtail/ Configs mínimas de agregação de logs
k8s/            Manifests (arquitetura-alvo) validados por kubeconform
docs/           ADR-001, runbook de alertas, slo.md
docker-compose.yml   Sobe a stack inteira conectada
```

## Como rodar

### Testes da aplicação
```bash
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r app/requirements.txt   # Windows
# (Linux/macOS: .venv/bin/pip install -r app/requirements.txt)
PYTHONPATH=. .venv/Scripts/python.exe -m pytest app/tests -q
```

### Stack completa (Docker)
```bash
docker compose up -d --build
# App:        http://localhost:8000  (/metrics /healthz /readyz /work)
# Prometheus: http://localhost:9090
# Grafana:    http://localhost:3000  (admin / admin) -> dashboard "SLO - slo-app"
# Alertmanager: http://localhost:9093
```

### Simular incidente (exercita o burn rate)
```bash
for i in $(seq 1 600); do curl -s 'http://localhost:8000/work?fail=0.3&max_ms=50' >/dev/null; done
```

## Validação

- **Testes:** `pytest app/tests -q` — 5 testes cobrindo health, ready, exposição de
  métricas e a garantia de que labels usam template de rota (sem PII).
- **Manifests K8s:** `kubeconform -strict -ignore-missing-schemas -summary k8s/`.
- **Compose:** `docker compose config`.
- **CI:** jobs `app-tests`, `docker-build`, `k8s-validate`, `security-scan`.

## Documentação

- [ADR-001 — Decisões técnicas](docs/adr-001-decisoes-tecnicas.md)
- [Runbook de alertas](docs/runbook-alertas.md)
- [Definição de SLO](docs/slo.md)

---

Autor: **Christopher Amaral** (`chris-amaral`).
