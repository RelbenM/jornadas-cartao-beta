# Relatório de execução

Execução 13/12/2026 | regra beta-1

## Bases

| Base | Linhas |
|---|---|
| cartões | 8.329 |
| propensão | 48.797 |
| churn do associado | 7.131 |
| churn de cartão | 8.162 |
| inadimplência | 3.736 |

## Fotografias

| Base | Data |
|---|---|
| cartões | 12/12/2026 |
| propensão | 13/12/2026 |
| churn | 11/12/2026 |


## Cobertura

- associados na propensão também no churn do associado: 35.7%
- associados com cartão também na propensão: 93.5%
- cartões com registro de churn de cartão: 8.162

## Funil de reconciliação

Total de associados: 19.450

| Jornada | Associados |
|---|---|
| REATIVACAO | 765 |
| OFERTA | 651 |
| BUSCAR_NOVA_OFERTA | 4.700 |
| IGNORAR_ATIVO | 1.090 |
| SEM_ACAO | 12.244 |

- Enviar ao comercial: 1131
- Bloqueados: 285
  - BLOQUEADO_RISCO: 157
  - SEM_SCORE_INAD: 93
  - INADIMPLENTE_ATUAL: 35

Reconciliação: soma das jornadas = total (19450), ok.
