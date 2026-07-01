# Runbook — Alertas de SLO (slo-app)

> Autor: Christopher Amaral | Padrão: DETECTAR → MITIGAR → RESOLVER → DOCUMENTAR

Este runbook cobre os alertas definidos em `prometheus/rules/slo-alerts.yml` e
`k8s/prometheusrule.yaml`. Todo alerta traz o link para a seção correspondente aqui.

Endpoints úteis (compose local):
- Prometheus: http://localhost:9090
- Alertmanager: http://localhost:9093
- Grafana (dashboard "SLO - slo-app"): http://localhost:3000
- App: http://localhost:8000 (`/metrics`, `/healthz`, `/readyz`, `/work`)

---

## SLOErrorBudget-FastBurn

Queima acelerada do orçamento de erro (razão de erro > 14,4x o budget em 5m **e** 1h).
Severidade **critical** — acorda o on-call.

### DETECTAR
```bash
# Confirmar a queima nas duas janelas usadas pelo alerta:
curl -s 'http://localhost:9090/api/v1/query?query=job:slo_error_ratio:ratio5m' | jq '.data.result'
curl -s 'http://localhost:9090/api/v1/query?query=job:slo_error_ratio:ratio1h' | jq '.data.result'
# Ver quais status dominam os erros:
curl -s 'http://localhost:9090/api/v1/query?query=sum by (status)(rate(http_requests_total{service="slo-app"}[5m]))' | jq
```
No Grafana, painel "Burn rate multi-janela": linha acima de 14,4.

### MITIGAR
- Se um deploy recente coincide com o início: **rollback imediato**.
  ```bash
  kubectl -n observability rollout undo deployment/slo-app
  ```
- Se dependência externa: acionar circuit breaker / degradar funcionalidade não-crítica.
- Congelar novos deploys enquanto o budget estiver queimando.

### RESOLVER
- Identificar a causa raiz (log correlacionado no Loki pelo label `service`).
- Corrigir e reimplantar; validar que `ratio5m` voltou abaixo do orçamento.
  ```bash
  kubectl -n observability rollout status deployment/slo-app
  ```

### DOCUMENTAR
- Registrar timeline, causa raiz e ação no postmortem (obrigatório para critical).
- Registrar quanto do error budget foi consumido no mês.

---

## SLOErrorBudget-SlowBurn

Degradação lenta e persistente (razão de erro > 6x o budget em 30m **e** 6h).
Severidade **warning** — abre ticket, não acorda ninguém.

### DETECTAR
```bash
curl -s 'http://localhost:9090/api/v1/query?query=job:slo_error_ratio:ratio30m' | jq '.data.result'
curl -s 'http://localhost:9090/api/v1/query?query=job:slo_error_ratio:ratio6h'  | jq '.data.result'
```

### MITIGAR
- Sem urgência de page, mas priorizar no fluxo do time: erro de baixa taxa e longa
  duração consome budget silenciosamente.
- Verificar tendência (deploy gradual? crescimento de tráfego em endpoint específico?).

### RESOLVER
- Tratar a causa (bug intermitente, timeout de dependência, retry mal configurado).
- Confirmar retorno ao baseline nas duas janelas.

### DOCUMENTAR
- Registrar no ticket a causa e o consumo de budget. Postmortem se recorrente.

---

## SLOLatencyP99High

p99 (5m) de latência > 1s sustentado por 10m. Severidade **warning**.

### DETECTAR
```bash
curl -s 'http://localhost:9090/api/v1/query?query=job:http_request_duration:p99_5m' | jq '.data.result'
```
Grafana, painel "Latência p95 / p99".

### MITIGAR
- Verificar saturação (CPU/memória do pod), dependências lentas, fila crescente.
  ```bash
  kubectl -n observability top pods -l app.kubernetes.io/name=slo-app
  ```
- Escalar horizontalmente se saturação for a causa (`kubectl scale`).

### RESOLVER
- Otimizar caminho quente / corrigir dependência lenta; confirmar p99 abaixo do alvo.

### DOCUMENTAR
- Anotar causa e correção; avaliar ajustar `resources` ou HPA no Deployment.

---

## Simular um incidente localmente (demo)

O endpoint `/work` aceita `fail` (probabilidade de 500) e `max_ms` (latência):
```bash
# Gera ~30% de 5xx por 1 minuto para exercitar o FastBurn:
for i in $(seq 1 600); do curl -s 'http://localhost:8000/work?fail=0.3&max_ms=50' >/dev/null; done
```
Observar o painel de burn rate subir e o alerta transitar para "firing" no Alertmanager.
