# SLOs — slo-app

> Autor: Christopher Amaral | Data: 2026-06

SLOs definidos como código e observados pelas recording rules em
`prometheus/rules/recording.yml`. Alertas em `prometheus/rules/slo-alerts.yml`.

## SLI (Service Level Indicators)

| SLI | Definição (PromQL, simplificada) |
|---|---|
| Disponibilidade | `1 - (5xx / total)` de requisições HTTP do serviço |
| Latência | p95 / p99 de `http_request_duration_seconds` |

Requisição "boa" = resposta com status **não-5xx**. Erros 4xx são falha do cliente e
não contam contra o SLO de disponibilidade.

## SLO (Service Level Objectives)

| SLO | Alvo | Janela | Error budget |
|---|---|---|---|
| Disponibilidade | **99,9%** | 30 dias | 0,1% (≈ 43m48s/mês) |
| Latência p99 | < 1s | 5m (sustentado) | — |

## Error budget e política de burn rate

Orçamento de erro = `1 - 0.999 = 0.001`. Alertamos quando a **velocidade de consumo**
(burn rate) ultrapassa múltiplos do orçamento, confirmada em duas janelas:

| Alerta | Burn rate | Janelas (curta e longa) | % do budget consumido | Severidade |
|---|---|---|---|---|
| FastBurn | 14,4x | 5m **e** 1h | ~2% em 1h | critical (page) |
| SlowBurn | 6x | 30m **e** 6h | ~5% em 6h | warning (ticket) |

A dupla janela evita flapping: a curta dá velocidade de detecção, a longa confirma que
o gasto é sustentado antes de acordar o on-call.

## Política de consumo do budget

- Budget **saudável**: entrega de features segue normal.
- Budget **queimando rápido (FastBurn)**: congela deploys de risco, foco em mitigar.
- Budget **esgotado**: freeze de mudanças até restaurar o SLO; postmortem obrigatório.
