# Relatório de execução

Execução 19/12/2026 | regra beta-1

## Bases

| Base | Linhas |
|---|---|
| cartões | 8.329 |
| propensão | 33.742 |
| churn do associado | 7.131 |
| churn de cartão | 8.329 |
| inadimplência | 3.736 |

## Fotografias

| Base | Data |
|---|---|
| cartões | 01/12/2026 |
| propensão | 19/12/2026 |
| churn | 18/12/2026 |

- ALERTA: cartões: fotografia de 01/12/2026 (18 dias de defasagem)

## Cobertura

- associados na propensão também no churn do associado: 35.7%
- associados com cartão também na propensão: 93.5%
- cartões com registro de churn de cartão: 8.329

## Funil de reconciliação

Total de associados: 19.450

| Jornada | Associados |
|---|---|
| REATIVACAO | 765 |
| OFERTA | 649 |
| BUSCAR_NOVA_OFERTA | 4.680 |
| IGNORAR_ATIVO | 1.079 |
| SEM_ACAO | 12.277 |

- Enviar ao comercial: 1164
- Bloqueados: 250
  - BLOQUEADO_RISCO: 157
  - SEM_SCORE_INAD: 93

Reconciliação: soma das jornadas = total (19450), ok.
