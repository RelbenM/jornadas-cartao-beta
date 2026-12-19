# Jornadas de cartão (versão beta)

Pipeline em Python que cruza cartões, propensões (CAS), churn do associado, churn de cartão e inadimplência, classifica cada associado em **uma jornada** e gera a lista para o time comercial. Um painel Streamlit exibe os indicadores. **Esta versão usa tabelas fictícias**; nenhum dado real.

![Arquitetura](docs/arquitetura_jornadas.png)

## Como rodar

```
pip install -r requirements.txt
python gerar_dados_ficticios.py            # cria data/ficticio/*.csv e data/ficticio_denodo/*.csv
python -m jornada_cartao.run               # cria saida/ (DataFrame, lista, relatório, amostras)
python -m jornada_cartao.run --fonte denodo --entrada data/ficticio_denodo   # mesmo pipeline, formato Denodo
python -m pytest                           # 17 testes
streamlit run painel/painel_jornadas.py    # painel (fonte: "Saída do pipeline (beta)")
```

Com dados reais, aponte `--entrada` para a pasta com os CSVs (mesmos nomes e colunas) e ajuste `config.yaml` / `jornada_cartao/config.py`.

### Fonte Denodo (`sql.py`)

`sql.py` consulta o Denodo pelo DSN `DenodoODBC` (precisa de `pyodbc` e do DSN configurado na máquina; nenhuma senha no código) e grava 4 DataFrames em `output/` (ignorada pelo git: contém CPF/CNPJ reais).

```
python sql.py                                              # extrai para output/
python -m jornada_cartao.run --fonte denodo                # roda o pipeline sobre output/
python -m jornada_cartao.run --fonte denodo --consultar-denodo   # consulta e roda de uma vez
```

`data/ficticio_denodo/` tem as mesmas 4 tabelas, com as mesmas colunas das consultas, geradas a partir dos mesmos dados fictícios: as duas fontes dão o mesmo funil. `jornada_cartao/fonte_denodo.py` faz a conversão:

| DataFrame (sql.py) | Vira | Regra |
|---|---|---|
| `df_churn_cartoes_historico` | `cartoes`, `churn_cartao` | último mês de cada cartão; ativo = presente no mês mais recente; churn = `flg_churn_binario`; pré-churn = `num_proba_churn` >= `corte_pre_churn_cartao` |
| `df_churn_assoc` | `churn_associado` | churn = `score_prob_churn` >= `corte_churn_assoc` (maior score por CPF) |
| `df_propensao_cartao` | `propensao` | `vlr_score_normalizado` como prob. de cartão |
| `df_propensao_inad_cartoes` | `inadimplencia` | `num_score_inadimplencia` como prob. de inadimplência (maior por CPF) |

Nomes de coluna são comparados sem underscores e sem maiúsculas; scores em 0-100 ou 0-1000 viram 0-1. A base Denodo não traz inadimplência atual por cartão, então o bloqueio `INADIMPLENTE_ATUAL` fica desligado nessa fonte.

## Entradas

| Arquivo | Grão | Colunas principais |
|---|---|---|
| `cartoes.csv` | 1 linha por cartão | `cpf_cnpj`, `id_cartao`, `status_cartao`, `bloq_plastico`, `tipo_cartao`, `funcionalidade`, `limite`, `inadimplente`, `data_fotografia` |
| `propensao.csv` | associado x produto | `cpf_cnpj`, `des_familia_normalizado`, `des_produto_normalizado`, `prob_cartao`, `data_fotografia` |
| `churn_associado.csv` | 1 linha por associado | `cpf_cnpj`, `flag_churn`, `data_fotografia` |
| `churn_cartao.csv` | **1 linha por cartão** | `id_cartao`, `flag_churn_cartao` (90 dias), `flag_pre_churn_cartao` (30 dias) |
| `inadimplencia.csv` | 1 linha por associado | `cpf_cnpj`, `prob_inadimplencia` |

## Regras

**Cartão ativo:** status ATIVO, plástico desbloqueado, físico e funcionalidade M. **Churn de cartão por CPF:** só entre cartões ativos; em churn quando todos estão parados (90 dias). Pré-churn (30 dias) é só coluna informativa.

**Propensão:** só a família `CARTAO`. `tem_propensao` = alguma linha com `prob_cartao` >= corte. O **produto** indica a ação da reativação.

| # | Cartão ativo | Churn associado | Churn cartão | Propensão | Jornada | Envia? |
|---|---|---|---|---|---|---|
| 1 | sim | sim | qualquer | qualquer | `REATIVACAO` (`CHURN_ASSOCIADO` ou `AMBOS`) | sim |
| 2 | sim | não | sim | qualquer | `REATIVACAO` (`CHURN_CARTAO`) | sim |
| 3 | não | sim | n/a | sim | `OFERTA` | se o risco for aceitável |
| 4 | não | não | n/a | sim | `BUSCAR_NOVA_OFERTA` (rótulo) | não |
| 5 | sim | não | não | sim | `IGNORAR_ATIVO` | não |
| 6 | demais | | | | `SEM_ACAO` | não |

| Etapa | Regra |
|---|---|
| Ação da reativação | produto `CARTAO_UPGRADE` na propensão => `UPGRADE_CARTAO`; qualquer outro => `MAJORACAO_LIMITE` |
| Bloqueio | majoração para inadimplente atual => `INADIMPLENTE_ATUAL` |
| Oferta | prob. de inadimplência <= 0,15 `ELEGIVEL`; acima `BLOQUEADO_RISCO`; sem score `SEM_SCORE_INAD` (não envia) |
| Supressão | mesmo associado e jornada não reenviado em 30 dias (`SUPRESSAO_RECENTE`) |
| Prioridade | reativação: `AMBOS` primeiro, depois limite x (1 + upgrade); oferta: maior prob. de cartão |

## Saídas (`saida/`)

| Arquivo | Conteúdo |
|---|---|
| `jornadas_completo.csv` | todos os associados com jornada, ação, motivos, probabilidades, datas |
| `lista_comercial.csv` | só quem tem `enviar_comercial` |
| `relatorio.md` | volumes, fotografias, cobertura e funil de reconciliação |
| `amostras_conferencia.csv` | 20 associados por jornada para conferir no CRM |

## Código

| Módulo | Papel |
|---|---|
| `ingest.py` | leitura, normalização de CPF/CNPJ, validação |
| `fonte_denodo.py` | converte os 4 DataFrames de `sql.py` nas 5 entradas |
| `state.py` | cartão ativo e churn de cartão por CPF |
| `rules.py` | propensão por associado e classificação |
| `enrich.py` | ação da reativação e filtro de risco |
| `output.py` | decisão de envio, supressão, prioridade, controle, exportação |
| `audit.py` | funil, defasagem, amostras, relatório |
| `run.py` | orquestração e CLI |

## Limites desta versão

Cortes provisórios; IPP usa a base analisada como denominador (informe o oficial no painel); comercial e WhatsApp aparecem como **Indeterminado**; a regra de churn de cartão por CPF ("todos os ativos") deve ser confirmada.
