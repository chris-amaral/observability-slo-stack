# ADR-001 — Decisões técnicas da stack de observabilidade + SLO-as-code

> Status: Aceito | Data: 2026-06 | Autor: Christopher Amaral

## Contexto

Precisava de uma stack de observabilidade que fosse ao mesmo tempo **didática** e
**operacionalmente correta**: métricas RED (Rate, Errors, Duration), SLOs versionados
como código, alertas que avisam o time no momento certo (nem cedo demais, nem tarde
demais) e logs correlacionáveis. O alvo é um serviço FastAPI, mas as decisões valem
para qualquer serviço HTTP.

Os eixos de decisão foram: (1) como coletar métricas sem estourar cardinalidade nem
vazar PII; (2) como definir SLO e alertar sobre ele; (3) qual stack de logs; (4) como
descrever tudo isso de forma reprodutível (compose local + manifests K8s).

---

## Decisão 1: Instrumentação com `prometheus_client` e label por TEMPLATE de rota

| Opção | Prós | Contras |
|---|---|---|
| Path bruto como label (`/users/123`) | Simples | Cardinalidade infinita, risco de PII no label |
| **Template de rota (`/users/{id}`)** | Cardinalidade limitada, sem PII | Exige extrair a rota do framework |
| APM proprietário (SaaS) | Pronto | Custo, lock-in, dado sai do perímetro |

**Justificativa:** uso `Counter` (`http_requests_total`) e `Histogram`
(`http_request_duration_seconds`) rotulados por `method`, `route` (template) e
`status`. A rota vem do `request.scope["route"].path`, então `/work` é um label e
`/users/cpf-12345678900/orders` nunca vira série temporal — cai num rótulo genérico
`__unmatched__`.

> **Ponto importante:** Na minha vivência em plataforma de pagamentos de alto volume,
> o maior incidente de observabilidade que enfrentei não foi métrica faltando — foi
> métrica sobrando. Alguém rotulou séries com o path completo incluindo IDs de
> transação, e o Prometheus foi de gigabytes para dezenas de gigabytes de TSDB em
> horas, derrubando a própria coleta. Desde então trato cardinalidade e PII em label
> como requisito de segurança, não de performance. É por isso que aqui o teste
> `test_labels_use_route_template_not_raw_path` é bloqueante.

## Decisão 2: Alerta de SLO por BURN RATE multi-janela (não por threshold fixo)

| Opção | Prós | Contras |
|---|---|---|
| Threshold fixo (ex.: erro > 1%) | Trivial | Ruidoso; não fala de budget; flapping |
| Burn rate janela única | Liga o alerta ao SLO | Ou é lento p/ detectar, ou dispara falso |
| **Burn rate multi-janela (curta + longa)** | Rápido em incidente real, silencioso em ruído | Mais PromQL para manter |

**Justificativa:** SLO de disponibilidade **99,9%** → orçamento de erro **0,1%**.
Sigo o método do Google SRE Workbook: **FastBurn 14,4x** confirmado em `5m` **e** `1h`
(consome ~2% do budget/hora → `critical`), e **SlowBurn 6x** confirmado em `30m` **e**
`6h` (degradação lenta → `warning`). A janela curta dá velocidade; a longa filtra
picos transitórios.

> **Ponto importante:** Em ambiente bancário regulado que operei, o time de plantão
> estava exausto de alerta de "erro > X%" que tocava às 3h por um pico de 40 segundos
> e se resolvia sozinho. Migramos os alertas de disponibilidade para burn rate
> multi-janela e o volume de páginas noturnas caiu drasticamente, sem perder nenhum
> incidente real — porque o que importa não é o erro instantâneo, é o quanto do
> orçamento mensal você está queimando. Essa foi uma das mudanças que mais melhorou a
> qualidade de vida do on-call que já implementei.

## Decisão 3: Loki + Promtail para logs (em vez de stack Elastic)

| Opção | Prós | Contras |
|---|---|---|
| ELK/OpenSearch | Busca poderosa | Pesado, caro em RAM/armazenamento |
| **Loki + Promtail** | Barato, indexa por label, integra ao Grafana | Busca full-text mais limitada |
| Só stdout / sem agregação | Zero custo | Sem correlação, inútil em incidente |

**Justificativa:** Loki indexa **labels**, não o conteúdo, o que casa perfeitamente
com o modelo do Prometheus e permite pivotar de uma métrica anômala para os logs do
mesmo serviço no mesmo Grafana. Para um portfólio (e para a maioria dos times) o
custo/benefício supera o Elastic.

> **Ponto importante:** Quando estruturei o Self-Healing em produção, o ganho de
> **-20% de trabalho manual** só foi possível porque métrica e log viviam na mesma
> tela: o alerta de burn rate abria o painel, e do painel eu saltava para os logs
> correlacionados por label de serviço em um clique. Sem essa correlação barata, a
> automação de remediação não teria contexto para agir com segurança.

## Decisão 4: Compose local + manifests K8s validados (arquitetura-alvo)

| Opção | Prós | Contras |
|---|---|---|
| Só docker-compose | Roda na hora | Distante do destino de produção |
| Só manifests K8s | Fiel a produção | Difícil de subir localmente para demo |
| **Ambos** | Demo local + alvo K8s validado no CI | Duas descrições para manter |

**Justificativa:** o `docker-compose.yml` sobe tudo conectado para demonstração; os
manifests em `k8s/` (Deployment, Service, ServiceMonitor, PrometheusRule) representam
a **arquitetura-alvo** validada por `kubeconform -ignore-missing-schemas` no CI —
nunca aplicada em cluster real. ServiceMonitor/PrometheusRule assumem um
`kube-prometheus-stack` no cluster de destino.

> **Ponto importante:** Na reestruturação de CI/CD com etapas de segurança que conduzi
> (+30% de eficiência), aprendi a tratar manifests como código sujeito a lint. Validar
> YAML de K8s no pipeline pegou dezenas de erros de indentação e campos inválidos antes
> de qualquer `kubectl apply`, transformando falha de produção em falha de PR — que é
> onde ela custa mais barato.

---

## Consequências

- **Positivas:** SLO versionado e testável; alertas acionáveis; baixo custo de logs;
  reprodutível local e validado para K8s no CI.
- **Trade-offs:** manter PromQL de burn rate exige disciplina; Loki não substitui
  busca full-text avançada; duas descrições de deploy (compose e K8s).
