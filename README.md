# Jornadas de cartão (versão beta)

Pipeline em Python que monta, a cada execução, a lista de associados que o time comercial deve abordar sobre cartão de crédito. Para cada associado, a lista informa por que ele foi escolhido, qual ação tomar e em que ordem.

O pipeline cruza cinco bases: cartões, propensão a cartão, churn do associado, churn de cartão e propensão à inadimplência. Com elas, classifica cada associado em **uma única jornada** e gera um arquivo final para o comercial. Um painel Streamlit mostra os indicadores e o andamento da jornada.

Os dados vêm do Denodo, a plataforma de virtualização de dados da cooperativa, consultada por `sql.py`. Para desenvolver e testar sem acesso ao Denodo, o projeto traz dados fictícios no mesmo formato.

## Sumário

- [Objetivo e contexto de negócio](#objetivo-e-contexto-de-negócio)
- [Conceitos e glossário](#conceitos-e-glossário)
- [Arquitetura](#arquitetura)
- [Fontes de dados](#fontes-de-dados)
- [Funcionamento passo a passo](#funcionamento-passo-a-passo)
- [Regras de negócio](#regras-de-negócio)
- [Exemplos](#exemplos)
- [Fonte Denodo e premissas](#fonte-denodo-e-premissas)
- [Configuração](#configuração)
- [Saídas e auditoria](#saídas-e-auditoria)
- [Painel Streamlit](#painel-streamlit)
- [Como rodar](#como-rodar)
- [Testes](#testes)
- [Segurança e privacidade](#segurança-e-privacidade)
- [Limitações e próximos passos](#limitações-e-próximos-passos)
- [Estrutura de pastas](#estrutura-de-pastas)

## Objetivo e contexto de negócio

**Problema.** A cooperativa quer ampliar o uso de cartões de crédito entre os associados, mas a penetração do produto está travada. O time comercial precisa de listas prontas, que digam quem abordar, por que e com qual proposta. Montar essas listas cruzando várias bases à mão é demorado, difícil de repetir e pouco confiável.

**Solução.** Os modelos analíticos da área (propensão, churn e inadimplência), publicados pelo CAS, a fonte corporativa desses modelos, já apontam quem tem chance de contratar, quem está saindo e quem tem risco de não pagar. O pipeline combina esses sinais com a situação dos cartões de cada associado e aplica regras explícitas, em ordem de precedência, para decidir uma jornada por associado.

**Público.** O time comercial, que recebe a lista e faz a abordagem, prevista por WhatsApp. Também atende a gestão, que acompanha os indicadores no painel, e a equipe de dados, que mantém as regras.

**Resultado esperado.** Duas listas de abordagem:

- **Reativação:** associados com cartão ativo que estão saindo da cooperativa ou parando de usar o cartão. A ação proposta é upgrade do cartão ou aumento de limite.
- **Oferta:** associados sem cartão ativo, em risco de sair e com propensão a cartão, desde que o risco de inadimplência seja aceitável.

**Indicadores.** O principal é o **IPP**, índice de penetração do produto: associados com cartão ativo divididos por um denominador. O painel também mostra o **IPP potencial**, que é uma **simulação**: soma aos cartões ativos as ofertas enviadas multiplicadas por uma taxa de conversão escolhida pelo usuário. Os resultados comerciais (contatados, contratações, conversão) ainda não têm fonte e aparecem como "Indeterminado".

**Escopo atual.** O escopo vai da extração até a **validação manual da lista contra o CRM**. Lançar a lista no sistema comercial e enviar mensagens por WhatsApp são as próximas etapas.

## Conceitos e glossário

| Termo | Significado no projeto |
|---|---|
| Associado | Pessoa física ou jurídica da cooperativa, identificada por `cpf_cnpj`. O CPF é padronizado com 11 dígitos e o CNPJ com 14 (`ingest.normalizar_chave`). |
| Cartão ativo | Cartão que atende a todos os filtros de `filtros_ativo`. Na fonte CSV, os filtros são status ATIVO, plástico desbloqueado, cartão físico e funcionalidade M. Na fonte Denodo, é o cartão presente no mês mais recente do histórico (`filtros_ativo_denodo`). |
| Churn do associado | Risco de o associado sair da cooperativa, vindo do modelo de churn do CAS (`flag_churn`). |
| Churn de cartão | Cartão parado há 90 dias (`flag_churn_cartao`). O associado está em churn de cartão quando todos os seus cartões ativos estão em churn. |
| Pré-churn de cartão | Cartão parado há 30 dias (`flag_pre_churn_cartao`). É **apenas informativo**: aparece em `em_pre_churn_cartao` e não gera jornada. |
| Propensão | Score de 0 a 1 que indica a chance de o associado contratar ou usar um produto. A base tem uma linha por associado e produto. |
| Produto normalizado | Nome padronizado do produto na base de propensão (`des_produto_normalizado`), por exemplo `CARTAO_CREDITO` ou `CARTAO_UPGRADE`. A família do produto (`CARTAO`, `SEGURO` etc.) separa o que é cartão. |
| Reativação | Jornada de quem tem cartão ativo e está em churn do associado ou em churn de cartão. |
| Oferta | Jornada de quem não tem cartão ativo, está em churn do associado e tem propensão a cartão. |
| Majoração de limite | Ação de reativação que propõe aumentar o limite (`MAJORACAO_LIMITE`). |
| Upgrade de cartão | Ação de reativação que propõe trocar por um cartão de categoria superior (`UPGRADE_CARTAO`). |
| Supressão | Bloqueio de reenvio: o mesmo associado não recebe a mesma jornada de novo dentro de `dias_supressao`. |
| Grupo de controle | Parte sorteada dos associados enviáveis que não é abordada, para medir o efeito da ação. |
| Prioridade | Ordem de abordagem dentro de cada jornada. O número 1 é o primeiro da fila. |
| Fotografia | Data de referência de cada base. Serve para medir a defasagem em relação à execução. |

## Arquitetura

A imagem abaixo mostra as regras de classificação, das bases até a validação manual:

![Arquitetura das regras](docs/arquitetura_jornadas.png)

O diagrama a seguir mostra as camadas de execução do código:

```mermaid
flowchart TD
    DEN[(Denodo<br>4 tabelas)] --> SQL[sql.py<br>extração]
    FIC[gerar_dados_ficticios.py<br>mesmo formato, dados fictícios] --> ADP
    SQL -->|output/*.csv| ADP[fonte_denodo.py<br>adaptador: 4 tabelas viram 5 entradas]
    CSV[5 CSVs no formato interno] --> ING
    ADP --> ING[ingest.py<br>ingestão e validação]
    ING --> STA[state.py<br>estado do cartão por CPF]
    STA --> RUL[rules.py<br>propensão e regras de jornada]
    RUL --> ENR[enrich.py<br>ação da reativação e filtro de risco]
    ENR --> OUT[output.py<br>envio, supressão, prioridade, controle]
    OUT --> AUD[audit.py<br>funil, defasagem, amostras, relatório]
    AUD --> ARQ[saida_real/ ou saida/]
    ARQ --> PAI[painel Streamlit]
    ARQ --> CRM[validação manual no CRM]
```

A orquestração fica em `jornada_cartao/run.py`. O ponto de entrada para uso diário é `main.py`.

| Módulo | Responsabilidade | Entradas | Saídas |
|---|---|---|---|
| `sql.py` | Montar e executar as 4 consultas no Denodo; testar a conexão | DSN ODBC | 4 DataFrames e `output/*.csv` |
| `gerar_dados_ficticios.py` | Gerar dados fictícios nos dois formatos | número de associados (`--n`) | `data/ficticio/` (5 CSVs) e `data/ficticio_denodo/` (4 CSVs) |
| `jornada_cartao/fonte_denodo.py` | Converter as 4 tabelas do Denodo nas 5 entradas internas e ajustar `filtros_ativo` | 4 DataFrames | 5 DataFrames e `Config` ajustada |
| `jornada_cartao/ingest.py` | Ler CSV, padronizar CPF/CNPJ, validar colunas, chaves nulas e duplicadas, tipar colunas | DataFrames brutos | DataFrames validados |
| `jornada_cartao/state.py` | Marcar cartões ativos e resumir os cartões em uma linha por CPF | cartões e churn de cartão | estado do associado |
| `jornada_cartao/rules.py` | Resumir a propensão por associado (corte de score) e aplicar a matriz de jornadas | estado, propensão, churn do associado | DataFrame com `jornada` e `motivo_reativacao` |
| `jornada_cartao/enrich.py` | Definir a ação da reativação e aplicar o filtro de risco na oferta | DataFrame classificado e inadimplência | `acao`, `motivo_bloqueio`, `status_oferta` |
| `jornada_cartao/output.py` | Decidir o envio, aplicar supressão, calcular prioridade, sortear controle, exportar | DataFrame enriquecido e histórico de envios | `enviar_comercial`, `prioridade`, `grupo`, CSVs |
| `jornada_cartao/audit.py` | Fechar o funil, medir defasagem, sortear amostras, escrever o relatório | DataFrame final | `relatorio.md`, `amostras_conferencia.csv` |
| `jornada_cartao/run.py` | Orquestrar as etapas e oferecer a linha de comando | parâmetros de linha de comando | arquivos de saída |
| `main.py` | Atalho para os modos de uso (testar, Denodo, fictício) | parâmetros de linha de comando | igual a `run.py` |
| `painel/` | Painel Streamlit | `jornadas_completo.csv` | páginas de indicadores |

## Fontes de dados

### Consultas do `sql.py`

As 4 consultas rodam nesta ordem, e cada resultado vira um DataFrame com o mesmo nome do arquivo gravado em `output/`:

| Ordem | DataFrame | Tabela de origem | Para que serve | Como entra no pipeline |
|---|---|---|---|---|
| 1 | `df_propensao_cartao` | `cia_scores_propensao_atual`, filtrada por `des_tipo_familia_normalizado = 'CARTAO'` | Quem tem propensão a cartão, por produto | Vira `propensao` |
| 2 | `df_churn_assoc` | `cia_mpc_mod_churn_atual` | Associados com risco de sair da cooperativa | Vira `churn_associado` |
| 3 | `df_churn_cartoes_historico` | `churn_cartoes_historico`, filtrada pela janela de `ano_mes` | Histórico mensal de cada cartão: limite, uso, churn | Vira `cartoes` e `churn_cartao` |
| 4 | `df_propensao_inad_cartoes` | `cia_ctx_cre_mod_propensao_inad_cartoes_atual` | Propensão à inadimplência no cartão | Vira `inadimplencia` |

**Janela do histórico.** A consulta 3 recebe os parâmetros `filtro_ano_mes_inicial = ANOMES_INICIAL` e `filtro_ano_mes_final = ANOMES_FINAL`, definidos no topo de `sql.py` (hoje 202511 e 202612, no formato AAAAMM).

**Nomes das colunas.** Os nomes de tabelas e colunas foram transcritos de uma foto do arquivo original, que não mostrava os underscores. Se a consulta com underscore falhar, `sql.py` repete automaticamente com os nomes sem underscore (`ano_mes` vira `anomes`). O adaptador aceita as duas formas, porque compara os nomes sem underscore e sem diferenciar maiúsculas.

**Formato dos CSV em `output/`.** São um arquivo por DataFrame (`df_*.csv`), com separador `;`, codificação UTF-8 com BOM (`utf-8-sig`, que abre corretamente no Excel) e cabeçalho com os aliases das consultas.

### Contrato das 5 tabelas internas

O pipeline (`run.executar`) recebe sempre estas 5 tabelas. A fonte CSV as lê diretamente de `data/ficticio/` ou de outra pasta, e a fonte Denodo as monta em `fonte_denodo.converter`. Os nomes de coluna vêm de `jornada_cartao/config.py`.

| Tabela | Grão | Colunas obrigatórias | Colunas opcionais |
|---|---|---|---|
| `cartoes` | 1 linha por cartão | `cpf_cnpj`, `id_cartao`, as colunas de `filtros_ativo` (CSV: `status_cartao`, `bloq_plastico`, `tipo_cartao`, `funcionalidade`), `limite` | `inadimplente`, `data_fotografia` |
| `propensao` | associado x produto | `cpf_cnpj`, `des_familia_normalizado`, `des_produto_normalizado` | `prob_cartao` (score), `data_fotografia` |
| `churn_associado` | 1 linha por associado | `cpf_cnpj`, `flag_churn` | `data_fotografia` |
| `churn_cartao` | 1 linha por cartão | `id_cartao`, `flag_churn_cartao`, `flag_pre_churn_cartao` | `data_fotografia` |
| `inadimplencia` | 1 linha por associado | `cpf_cnpj`, `prob_inadimplencia` | |

Flags aceitam `1`, `true`, `sim` ou `s` como verdadeiro. Números aceitam vírgula ou ponto como separador decimal.

## Funcionamento passo a passo

A ordem abaixo é a ordem real de execução em `run.main` e `run.executar`:

1. **Configuração.** `carregar_config` lê `config.yaml` por cima dos padrões de `config.py`. Uma chave desconhecida interrompe a execução, para que um erro de digitação não passe despercebido.
2. **Leitura da fonte.**
   - `--fonte csv`: lê os 5 CSVs de `--entrada` (padrão `data/ficticio`).
   - `--fonte denodo`: lê os 4 CSVs de `--entrada` (padrão `output`). Com `--consultar-denodo`, executa antes `sql.extrair`. Depois, `fonte_denodo.converter` transforma as 4 tabelas nas 5 entradas.
3. **Validação e tipagem** (`ingest.validar` e `ingest.tipar`), base por base:
   - Confere as colunas obrigatórias e se a base veio vazia. Só a inadimplência pode vir vazia: nesse caso, toda oferta fica `SEM_SCORE_INAD`.
   - Padroniza o CPF/CNPJ.
   - Se mais de 5% das linhas vierem sem chave, a execução para. Abaixo disso, as linhas sem chave são removidas com aviso.
   - Remove chaves duplicadas, mantendo a última, no churn do associado, no churn de cartão e na inadimplência.
   - Converte números, flags e datas.
4. **Estado do cartão** (`state.resumir_cartoes`): junta o churn de cartão aos cartões e marca os ativos. Gera uma linha por CPF com `tem_cartao_ativo`, `qtd_cartoes_ativos`, `limite_ativo_total`, `inadimplente_atual`, `em_churn_cartao` e `em_pre_churn_cartao`.
5. **Propensão por associado** (`rules.preparar_propensao`): filtra a família `CARTAO`, aplica o corte de score e gera uma linha por CPF com `prob_cartao`, `tem_propensao`, `indica_upgrade`, `produto_propenso` e `qtd_produtos_acima_corte`.
6. **Classificação** (`rules.classificar`): une estado, propensão e churn do associado. O universo é a **união** das bases, então um associado pode aparecer em apenas uma delas. A matriz de jornadas é aplicada em seguida.
7. **Enriquecimento da reativação** (`enrich.enriquecer_reativacao`): define a ação e o bloqueio por inadimplência atual.
8. **Enriquecimento da oferta** (`enrich.enriquecer_oferta`): aplica o filtro de risco de inadimplência.
9. **Decisão de envio** (`output.decidir_envio`), seguida de **supressão** (`output.aplicar_supressao`), **prioridade** (`output.calcular_prioridade`) e **grupo de controle** (`output.aplicar_controle`).
10. **Metadados**: datas das fotografias (`data_ref_*`), `data_execucao` e `versao_regra`.
11. **Auditoria** (`audit`): cobertura entre as bases, alertas de defasagem, funil de reconciliação, amostras por jornada e relatório.
12. **Exportação** (`output.exportar`): grava `jornadas_completo.csv`, `lista_comercial.csv`, `relatorio.md` e `amostras_conferencia.csv` em `--saida`.

## Regras de negócio

### Matriz de jornadas

Implementada em `rules.classificar`. A **primeira linha que casar vence**, então cada associado recebe exatamente uma jornada. Nesta tabela, "propensão" é `tem_propensao`: algum produto de cartão com score acima do corte.

| Ordem | Condição | Jornada | Motivo (`motivo_reativacao`) | Vai ao comercial? |
|---|---|---|---|---|
| 1 | cartão ativo **e** (churn do associado **ou** churn de cartão) | `REATIVACAO` | `AMBOS`, `CHURN_ASSOCIADO` ou `CHURN_CARTAO` | sim, se não houver bloqueio |
| 2 | sem cartão ativo **e** churn do associado **e** propensão | `OFERTA` | | sim, se `status_oferta = ELEGIVEL` |
| 3 | sem cartão ativo **e** sem churn do associado **e** propensão | `BUSCAR_NOVA_OFERTA` | | não (rótulo) |
| 4 | cartão ativo **e** propensão (sem churn de nenhum tipo) | `IGNORAR_ATIVO` | | não (rótulo) |
| 5 | demais casos | `SEM_ACAO` | | não |

**Por que essa ordem.** Reter quem já tem cartão e está em risco vem antes de vender um cartão novo. A oferta exige churn do associado porque o objetivo desta versão é usar o cartão como instrumento de retenção. Quem tem propensão mas não está em risco fica marcado como `BUSCAR_NOVA_OFERTA`, um rótulo à espera de uma rotina de outras afinidades. Quem já tem cartão ativo e não está em risco fica como `IGNORAR_ATIVO`, porque não há o que oferecer.

### Cartão ativo e churn de cartão por CPF

- **O que faz:** marca como ativo o cartão que atende a todos os filtros de `filtros_ativo` (`state.marcar_ativos`). Em seguida, agrega o churn de cartão por CPF **considerando só os cartões ativos**: o associado está em churn de cartão quando tem pelo menos um cartão ativo e **todos** os seus cartões ativos estão em churn (`state.resumir_cartoes`).
- **Por que:** quem usa pelo menos um cartão ainda é cliente ativo do produto. Abordá-lo como "parado" seria um erro.
- **Outros detalhes:**
  - O pré-churn segue a mesma agregação, mas só vale quando o associado não está em churn. Ele não gera jornada.
  - Cartão sem registro na base de churn é tratado como sem churn, com aviso no log.
  - `limite_ativo_total` soma o limite só dos cartões ativos.
  - `inadimplente_atual` olha todos os cartões do associado.
- **Parâmetros:** `filtros_ativo` (CSV), `filtros_ativo_denodo` (Denodo), `col_churn_cartao`, `col_pre_churn_cartao`.

### Propensão e corte de score

- **O que faz:** considera só a família `familia_cartao` (`CARTAO`). Um produto é "forte" quando o score é **estritamente maior** que `corte_prop_cartao` (0,50) e, se `produtos_oferta` estiver definido, o produto está nessa lista. `tem_propensao` indica que o associado tem algum produto forte. `indica_upgrade` indica que algum produto de `produtos_upgrade` é forte. `produto_propenso` é o produto de maior score, esteja ele acima do corte ou não.
- **Por que:** a recomendação da área dona do modelo é atuar só acima de 0,50. Um upgrade com score baixo não deve virar ação.
- **Onde:** `rules.preparar_propensao`.
- **Parâmetros:** `corte_prop_cartao`, `produtos_upgrade`, `produtos_oferta`, `familia_cartao`, `col_prop_cartao`. Se `col_prop_cartao` for vazio, todo produto de cartão conta como propensão.

### Reativação: ação e bloqueio

- **O que faz:**
  - Se `indica_upgrade` for verdadeiro, a ação é `UPGRADE_CARTAO`. Caso contrário, é `MAJORACAO_LIMITE`.
  - A majoração para associado com `inadimplente_atual` recebe `motivo_bloqueio = INADIMPLENTE_ATUAL` e não é enviada.
  - O upgrade não passa por esse bloqueio.
- **Por que:** a propensão indica qual produto faz sentido para o associado. Aumentar o limite de quem já está inadimplente aumentaria a exposição ao risco.
- **Onde:** `enrich.enriquecer_reativacao`.
- **Parâmetros:** `produtos_upgrade`, `col_inadimplente`.
- **Na fonte Denodo:** não existe coluna de inadimplência atual, então o bloqueio fica desligado (veja as [premissas](#fonte-denodo-e-premissas)).

### Oferta: filtro de risco

- **O que faz:** o score de inadimplência só é usado na jornada `OFERTA`:

  | Situação | `status_oferta` | Vai ao comercial? |
  |---|---|---|
  | sem score | `SEM_SCORE_INAD` | não |
  | `prob_inadimplencia` > `corte_pd` (0,15) | `BLOQUEADO_RISCO` | não |
  | demais casos | `ELEGIVEL` | sim |

  Para as outras jornadas, `prob_inadimplencia` fica vazia.
- **Por que:** ofertar cartão a quem tem alto risco de não pagar gera perda. Sem score, não há como avaliar o risco, e por isso o associado não é enviado.
- **Onde:** `enrich.enriquecer_oferta`.
- **Parâmetros:** `corte_pd`, `col_pd`.
- **Modo único:** o filtro usa só a probabilidade. Não existe modo por categoria no código.

### Rótulos que não são enviados

`BUSCAR_NOVA_OFERTA` e `IGNORAR_ATIVO` aparecem no arquivo completo e no painel, mas `output.decidir_envio` só envia `REATIVACAO` sem bloqueio e `OFERTA` com `ELEGIVEL`.

### Supressão de reenvio

- **O que faz:** se o associado recebeu a mesma jornada nos últimos `dias_supressao` dias (30), o envio é cancelado com `motivo_bloqueio = SUPRESSAO_RECENTE`.
- **Por que:** evita abordar a mesma pessoa repetidamente pelo mesmo motivo.
- **Onde:** `output.aplicar_supressao`.
- **Como usar:** só funciona quando `--historico-envios` aponta para um CSV com as colunas `cpf_cnpj`, `jornada` e `data_execucao`. Sem esse arquivo, não há supressão.

### Prioridade

- **O que faz:** numera só os associados enviáveis, com uma sequência para cada jornada:

  | Jornada | Ordem |
  |---|---|
  | Reativação | `AMBOS` primeiro; depois, maior `limite_ativo_total x (1 + indica_upgrade)` |
  | Oferta | maior `prob_cartao`; no empate, menor `prob_inadimplencia` |

- **Por que:** na reativação, quem está em risco pelos dois motivos é o caso mais urgente, e um limite maior significa mais relacionamento em jogo. Na oferta, quem tem mais chance de contratar vem primeiro.
- **Onde:** `output.calcular_prioridade`.

### Grupo de controle

- **O que faz:** quando `controle_ativo` é verdadeiro, sorteia com a semente `semente` (42) cerca de `controle_pct` (10%) dos associados. Os enviáveis sorteados recebem `grupo = CONTROLE` e saem da `lista_comercial.csv`. Os demais enviáveis recebem `TRATAMENTO`. O sorteio é reprodutível.
- **Por que:** sem um grupo que não é abordado, não dá para medir se a abordagem aumentou o uso do cartão.
- **Onde:** `output.aplicar_controle` e `output.exportar`.
- **Padrão:** desligado.

## Exemplos

São casos fictícios, tirados dos cenários dos testes. O corte de propensão é 0,50 e o corte de inadimplência é 0,15.

| Associado | Situação | Jornada | Ação / status | Envia? | Por quê |
|---|---|---|---|---|---|
| A | cartão ativo, churn do associado, propensão `CARTAO_UPGRADE` 0,80 | `REATIVACAO` | `UPGRADE_CARTAO` | sim | upgrade com score acima do corte |
| B | cartão ativo, churn do associado, propensão `CARTAO_CREDITO` 0,20 | `REATIVACAO` | `MAJORACAO_LIMITE` | sim | sem upgrade forte, a ação padrão é majoração |
| C | cartão ativo e inadimplente, churn do associado, propensão 0,10 | `REATIVACAO` | `MAJORACAO_LIMITE`, bloqueio `INADIMPLENTE_ATUAL` | não | majoração bloqueada para inadimplente |
| D | cartão cancelado, churn do associado, propensão 0,90, prob. de inadimplência 0,05 | `OFERTA` | `ELEGIVEL` | sim | risco abaixo de 0,15 |
| E | sem cartão, churn do associado, propensão 0,90, prob. de inadimplência 0,40 | `OFERTA` | `BLOQUEADO_RISCO` | não | risco acima de 0,15 |
| F | dois cartões ativos, um parado há 90 dias e outro em uso, sem churn do associado, sem propensão | `SEM_ACAO` | | não | não está em churn de cartão, porque um dos cartões ativos está em uso |

## Fonte Denodo e premissas

### Mapeamento das consultas para o contrato

Implementado em `fonte_denodo.converter`:

| Tabela interna | Origem | Mapeamento |
|---|---|---|
| `cartoes` | `df_churn_cartoes_historico` | Último `ano_mes` de cada `num_cartao`. Os campos são preenchidos assim: <ul><li>`id_cartao` = `num_cartao`</li><li>`status_cartao` = `ATIVO` se o cartão está no mês mais recente; senão, `FORA_DA_BASE`</li><li>`funcionalidade` = `tpo_funcionalidade`</li><li>`limite` = `vlr_limite_total`</li><li>`inadimplente` = 0</li><li>`data_fotografia` = 1º dia do mês mais recente</li></ul> |
| `churn_cartao` | `df_churn_cartoes_historico` (último mês do cartão) | `flag_churn_cartao` = `flg_churn_binario`; `flag_pre_churn_cartao` = churn **ou** `num_proba_churn` >= `corte_pre_churn_cartao` |
| `churn_associado` | `df_churn_assoc` | `flag_churn` = `score_prob_churn` >= `corte_churn_assoc`; `data_fotografia` = `data_atualizacao`. Com mais de uma linha por CPF (uma por cooperativa), fica a de maior score |
| `propensao` | `df_propensao_cartao` | família = `des_tipo_familia_normalizado`; produto = `des_produto_normalizado`; score = coluna de `col_score_propensao_denodo` (`vlr_score_normalizado`); `data_fotografia` = `data_execucao` |
| `inadimplencia` | `df_propensao_inad_cartoes` | `prob_inadimplencia` = `num_score_inadimplencia`, ficando o maior por CPF |

O adaptador também troca `filtros_ativo` por `filtros_ativo_denodo` e converte scores para a escala de 0 a 1: se o máximo passar de 1 e for até 100, divide por 100; acima de 100, divide por 1000. Cada conversão gera um aviso no log.

### Premissas a confirmar

| Premissa | Como está no código | Situação |
|---|---|---|
| Cartão ativo = cartão presente no último `ano_mes` do histórico | `status_cartao = ATIVO` só no mês mais recente | a confirmar: a base não traz status, bloqueio nem tipo do plástico |
| Churn do associado definido por corte no score | `score_prob_churn` >= 0,50; a coluna `des_categoria_prob_churn` não é usada | a confirmar: talvez a categoria seja o critério oficial |
| Inadimplência usada como probabilidade | `num_score_inadimplencia` tratado como probabilidade (quanto maior, pior); `des_score_inadimplencia`, `des_nivel_risco` e `des_classificacao_matriz_inadimplencia` não são usadas | a confirmar: sentido e escala do score |
| Faixas de adimplência ("buckets") | não implementadas (`des_bucket_local` não é usada) | a confirmar |
| Pré-churn de cartão | calculado por `num_proba_churn` >= 0,50, porque não há coluna de 30 dias | a confirmar: é apenas informativo |
| Uso de `flg_churn_cnpj` | não usado | a confirmar |
| Inadimplência atual por cartão | não existe; `inadimplente` = 0 e o bloqueio `INADIMPLENTE_ATUAL` fica desligado | a confirmar a fonte |
| Nome do produto de upgrade | `produtos_upgrade = CARTAO_UPGRADE` | a confirmar o valor real em `des_produto_normalizado` |
| Nomes de tabelas e colunas | transcritos de foto, com tentativa automática sem underscore | confirmar com `python main.py --testar` |

## Configuração

Os valores padrão ficam em `jornada_cartao/config.py` (classe `Config`). O arquivo `config.yaml` sobrescreve qualquer um deles. Os parâmetros marcados com "sim" já aparecem no `config.yaml`.

| Parâmetro | Padrão | No `config.yaml` | Efeito |
|---|---|---|---|
| `corte_prop_cartao` | 0,5 | sim | Score de propensão mínimo (estritamente maior) |
| `corte_pd` | 0,15 | sim | Prob. de inadimplência máxima para ofertar |
| `produtos_upgrade` | `[CARTAO_UPGRADE]` | sim | Produtos que indicam a ação de upgrade |
| `dias_supressao` | 30 | sim | Janela sem reenvio da mesma jornada |
| `defasagem_max_dias` | 3 | sim | Idade máxima de uma base antes de gerar alerta no relatório |
| `controle_ativo` | `false` | sim | Liga o grupo de controle |
| `controle_pct` | 0,10 | sim | Fração sorteada para o controle |
| `semente` | 42 | sim | Semente do sorteio do controle e das amostras |
| `produtos_oferta` | vazio | não | Se definido, só estes produtos contam como propensão |
| `familia_cartao` | `CARTAO` | não | Família de produto considerada |
| `filtros_ativo` | status ATIVO, plástico `00 - DESBLOQUEADO`, `FISICO`, funcionalidade `M` | não | Definição de cartão ativo (fonte CSV) |
| `filtros_ativo_denodo` | status ATIVO | não | Definição de cartão ativo (fonte Denodo) |
| `col_score_propensao_denodo` | `vlr_score_normalizado` | não | Coluna do score de propensão na fonte Denodo |
| `corte_churn_assoc` | 0,5 | não | Score a partir do qual o associado está em churn (Denodo) |
| `corte_pre_churn_cartao` | 0,5 | não | Score a partir do qual o cartão está em pré-churn (Denodo) |
| `amostra_por_jornada` | 20 | não | Tamanho da amostra de conferência por jornada |
| `versao_regra` | `beta-1` | não | Versão gravada em cada linha da saída |
| `chave`, `col_*` | ver `config.py` | não | Nomes das colunas do contrato interno |

Não existe `config_denodo.yaml`: os parâmetros da fonte Denodo ficam na mesma classe `Config` e podem ser colocados no `config.yaml`.

## Saídas e auditoria

### Arquivos gerados

Ficam em `saida_real/` (Denodo, via `main.py`) ou em `saida/` (dados fictícios). Em `run.py`, a pasta é definida por `--saida`.

| Arquivo | Conteúdo |
|---|---|
| `lista_comercial.csv` | Só quem tem `enviar_comercial` (sem o grupo de controle), ordenado por jornada e prioridade |
| `jornadas_completo.csv` | Todos os associados, com todas as colunas abaixo |
| `relatorio.md` | Relatório da execução |
| `amostras_conferencia.csv` | Até `amostra_por_jornada` associados de cada jornada, para conferir no CRM |

### Dicionário de dados de `jornadas_completo.csv`

| Coluna | Descrição |
|---|---|
| `cpf_cnpj` | Documento padronizado (11 ou 14 dígitos) |
| `tem_cartao_ativo`, `qtd_cartoes_ativos`, `limite_ativo_total` | Situação dos cartões ativos |
| `inadimplente_atual` | Algum cartão marcado como inadimplente |
| `em_churn_cartao`, `em_pre_churn_cartao` | Churn (90 dias) e pré-churn (30 dias) de cartão, por CPF |
| `prob_cartao` | Maior score de propensão entre os produtos de cartão |
| `tem_propensao` | Algum produto de cartão com score acima do corte |
| `indica_upgrade` | Produto de upgrade com score acima do corte |
| `produto_propenso` | Produto de maior score |
| `qtd_produtos_acima_corte` | Quantos produtos de cartão passaram do corte |
| `flag_churn`, `em_churn_associado` | Churn do associado, bruto e como booleano |
| `presente_cartoes`, `presente_propensao`, `presente_churn_assoc` | Em quais bases o associado aparece |
| `jornada`, `motivo_reativacao`, `acao` | Resultado da classificação |
| `motivo_bloqueio` | `INADIMPLENTE_ATUAL` ou `SUPRESSAO_RECENTE` |
| `prob_inadimplencia`, `status_oferta` | Risco e status da oferta (só na jornada `OFERTA`) |
| `enviar_comercial`, `prioridade` | Decisão de envio e ordem de abordagem |
| `grupo` | `CONTROLE` ou `TRATAMENTO` (só com `controle_ativo`) |
| `data_ref_cartoes`, `data_ref_propensao`, `data_ref_churn` | Data das fotografias usadas |
| `data_execucao`, `versao_regra` | Quando e com qual versão das regras rodou |

### Relatório (`relatorio.md`)

Gerado por `audit.relatorio`. Contém:

- **Bases:** linhas recebidas de cada base.
- **Fotografias:** data de cada base. Há um alerta para cada base com mais de `defasagem_max_dias` de defasagem (`audit.defasagens`).
- **Cobertura:** fração da propensão que também está no churn do associado, fração dos associados com cartão que também estão na propensão, e cartões com registro de churn de cartão.
- **Funil de reconciliação:** associados por jornada, enviados, bloqueados e os motivos de bloqueio.

`audit.funil` interrompe a execução se a soma das jornadas não bater com o total ou se houver CPF duplicado no resultado. O relatório não tem uma seção separada de diagnóstico.

## Painel Streamlit

Execute com `streamlit run painel/painel_jornadas.py`. A barra lateral tem estes controles:

- **Origem dos dados:**
  - "Saída do Denodo (real)", que lê `saida_real/`
  - "Saída do pipeline (beta)", que lê `saida/`
  - "Dados de demonstração", gerados pelo próprio painel
  - "Enviar arquivo" (CSV ou parquet)
- **Mascarar CPF/CNPJ na tela.**
- **Premissas do IPP:** o denominador (padrão: tamanho da base analisada; informe o oficial) e a conversão assumida nas ofertas (0 a 50%, padrão 10%).

**Página "Painel executivo":**

| Bloco | Conteúdo |
|---|---|
| Penetração do produto | IPP atual, IPP potencial (simulação) e penetração em risco (associados em reativação sobre o denominador) |
| Público e ofertas | público acionável (reativação + oferta), pessoas ofertadas, não ofertadas, limite sob risco e risco médio das ofertas |
| Resultado comercial | contatados, contratações, conversão e cartões reativados, como **Indeterminado** |
| Quem foi e quem não foi | gráficos de foram x não foram, ações enviadas, motivos de bloqueio e limite por ação |
| Pontos de atenção | bloqueados do público acionável e volume de `BUSCAR_NOVA_OFERTA` |

**Página "Jornada":** uma aba por etapa.

| Aba | Conteúdo |
|---|---|
| 1. Levantamento da base | Reconciliação, presença em cada fonte e defasagem das fotografias |
| 2. Classificação | Motivadores, associados por jornada, combinações e tabela de precedência |
| 3. Enriquecimento | Motivo e ação da reativação, bloqueios, distribuição de risco e status da oferta |
| 4. Saída e validação | Amostra para conferir no CRM, lista do comercial e download do CSV |
| 5. Comercial | **Indeterminado**: ainda sem retorno do sistema comercial |
| 6. WhatsApp | **Indeterminado**: envio por WhatsApp fora do escopo atual |

## Como rodar

### Instalação

```bash
pip install -r requirements.txt
```

O `requirements.txt` inclui `pyodbc`, necessário só para a consulta ao Denodo. O painel tem um arquivo próprio, `painel/requirements.txt`, que também traz `pyarrow` para ler arquivos parquet.

### Sem Denodo (dados fictícios)

```bash
python gerar_dados_ficticios.py      # cria data/ficticio/ e data/ficticio_denodo/
python main.py --ficticio            # roda no formato Denodo, com dados fictícios -> saida/
```

### Com Denodo

O padrão é o DSN `DenodoODBC`, configurado em "Fontes de dados ODBC (64 bits)" no Windows. Para outro DSN, defina a variável de ambiente `DENODO_DSN`.

```bash
python main.py --testar              # testa a conexão e as 4 consultas (3 linhas de cada)
python main.py                       # consulta o Denodo e roda o pipeline -> saida_real/
python main.py --sem-consultar       # reaproveita a última extração em output/ -> saida_real/
```

### Execução por fonte, direto pelo `run.py`

```bash
python -m jornada_cartao.run --fonte csv --entrada data/ficticio --saida saida
python -m jornada_cartao.run --fonte denodo --entrada data/ficticio_denodo --saida saida
python -m jornada_cartao.run --fonte denodo --saida saida_real                       # lê output/
python -m jornada_cartao.run --fonte denodo --consultar-denodo --saida saida_real    # consulta e roda
```

Para aplicar a supressão de reenvio, acrescente `--historico-envios caminho/do/historico.csv`.

### Só a extração

```bash
python sql.py --testar
python sql.py                        # grava output/df_*.csv
```

### Painel e testes

```bash
streamlit run painel/painel_jornadas.py
python -m pytest -q
```

## Testes

Os 19 testes ficam em `tests/test_pipeline.py`. Rode com `python -m pytest -q`.

| Tema | Testes |
|---|---|
| Matriz de jornadas e ações | `test_upgrade_vem_do_produto`, `test_majoracao_quando_produto_nao_e_upgrade`, `test_ignorar_ativo_com_propensao`, `test_nova_oferta_nunca_envia`, `test_outra_familia_ignorada_e_churn_de_cartao_isolado` |
| Churn de cartão por CPF | `test_dois_cartoes_um_transacionando_nao_e_churn_de_cartao`, `test_pre_churn_nao_gera_jornada` |
| Risco e bloqueios | `test_oferta_por_risco`, `test_majoracao_bloqueada_para_inadimplente` |
| Corte de propensão | `test_score_de_propensao_so_atua_acima_de_050` |
| Prioridade, supressão e controle | `test_ambos_tem_prioridade`, `test_supressao_por_historico`, `test_controle_reprodutivel` |
| Qualidade e auditoria | `test_funil_fecha_e_chave_unica`, `test_chaves_com_formatos_diferentes`, `test_coluna_obrigatoria_ausente_interrompe` |
| Fonte Denodo | `test_denodo_ficticio_reproduz_funil_da_fonte_csv`, `test_denodo_aceita_colunas_sem_underscore_e_score_0_100` |
| Caminho SQL ponta a ponta | `test_caminho_sql_ponta_a_ponta_com_banco_simulado`: simula o Denodo com SQLite em memória, com tabelas sem underscore, e roda `sql.extrair` e o pipeline |

O painel não tem testes automatizados.

## Segurança e privacidade

- **Dados pessoais.** CPF e CNPJ são dados pessoais. `output/` (extração) e `saida_real/` (resultado real) contêm documentos reais e estão no `.gitignore`. Não envie esses arquivos por e-mail nem os anexe em chamados.
- **Dados versionados.** A pasta `saida/` é versionada porque recebe apenas o resultado dos dados fictícios. Não aponte uma execução real para `saida/`.
- **Credenciais.** Nenhum usuário ou senha fica no código. A conexão usa o DSN configurado na máquina. `sql.py` também aceita a variável de ambiente `DENODO_CONN` com uma string de conexão completa; prefira o DSN.
- **Nunca registrar credenciais.** Nunca coloque credenciais no README, no `config.yaml`, em commits, em capturas de tela ou em fotos da tela.
- **Painel.** Use "Mascarar CPF/CNPJ na tela" ao apresentar ou compartilhar a tela.

## Limitações e próximos passos

- **Validação manual contra o CRM:** conferir `amostras_conferencia.csv` por jornada antes de qualquer envio.
- **Premissas da fonte Denodo:** confirmar os itens "a confirmar" da [tabela de premissas](#premissas-a-confirmar), principalmente a definição de cartão ativo, os critérios de churn e de inadimplência e o nome do produto de upgrade.
- **Pré-churn:** hoje é derivado de um score; falta uma fonte de 30 dias.
- **Cortes:** os cortes (0,50 de propensão, 0,15 de inadimplência e 0,50 de churn) são provisórios e devem ser validados com as áreas donas dos modelos.
- **Defasagem do histórico:** o histórico de cartões é mensal, então o relatório sempre mostra o alerta de defasagem dessa base.
- **Integração comercial e WhatsApp:** lançar a lista no sistema comercial e enviar por WhatsApp (API com template).
- **Medição de resultado:** trazer o retorno do comercial e do WhatsApp para preencher os indicadores "Indeterminado" e usar o grupo de controle para medir o efeito.
- **IPP oficial:** informar o denominador oficial no painel.
- **`BUSCAR_NOVA_OFERTA`:** criar a rotina de outras afinidades para esse público.

## Estrutura de pastas

```text
jornadas-cartao-beta/
├── main.py                     # ponto de entrada (--testar, --ficticio, --sem-consultar)
├── sql.py                      # consultas ao Denodo e extração para output/
├── gerar_dados_ficticios.py    # dados fictícios nos dois formatos
├── config.yaml                 # parâmetros de negócio (sobrescreve config.py)
├── requirements.txt
├── jornada_cartao/             # pipeline
│   ├── config.py               # classe Config e carregar_config
│   ├── fonte_denodo.py         # 4 tabelas do Denodo -> 5 entradas
│   ├── ingest.py               # leitura, CPF/CNPJ, validação, tipagem
│   ├── state.py                # cartão ativo e churn de cartão por CPF
│   ├── rules.py                # propensão e matriz de jornadas
│   ├── enrich.py               # ação da reativação e filtro de risco
│   ├── output.py               # envio, supressão, prioridade, controle, exportação
│   ├── audit.py                # funil, defasagem, amostras, relatório
│   └── run.py                  # orquestração e linha de comando
├── painel/                     # painel Streamlit
│   ├── painel_jornadas.py      # entrada, fonte dos dados, premissas do IPP
│   ├── painel_dados.py         # cálculos dos indicadores e dados de demonstração
│   ├── painel_ui.py            # componentes visuais
│   ├── paginas/executivo.py    # página "Painel executivo"
│   ├── paginas/jornada.py      # página "Jornada" (abas por etapa)
│   └── requirements.txt
├── tests/
│   ├── conftest.py
│   └── test_pipeline.py        # 19 testes
├── data/
│   ├── ficticio/               # 5 CSVs fictícios no formato interno
│   └── ficticio_denodo/        # 4 CSVs fictícios no formato das consultas
├── docs/
│   └── arquitetura_jornadas.png
├── saida/                      # resultado com dados fictícios (versionado)
├── output/                     # extração real do Denodo (fora do Git)
└── saida_real/                 # resultado real (fora do Git)
```
