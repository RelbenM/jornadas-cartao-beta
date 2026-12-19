"""
Consultas ao Denodo (DSN=DenodoODBC) e extração dos DataFrames para a pasta output/.

ATENÇÃO: as consultas foram transcritas de uma foto do sql.py original. A foto perdeu os
underscores dos nomes (ex.: "des_produto_normalizado" aparecia como "desprodutonormalizado"),
então tabelas e colunas foram reconstruídas em snake_case por inferência. Se algum nome divergir
do seu arquivo, corrija as listas abaixo ou cole suas strings de consulta no lugar.
O restante do pipeline não depende da grafia exata dos aliases: jornada_cartao/fonte_denodo.py
compara os nomes de coluna sem underscores e em minúsculas.

Uso:
    python sql.py                                          # extrai as 4 bases e grava CSV em output/
    python -m jornada_cartao.run --fonte denodo            # roda o pipeline sobre output/
    python -m jornada_cartao.run --fonte denodo --consultar-denodo   # consulta e roda de uma vez
    python -m jornada_cartao.run --fonte denodo --entrada data/ficticio_denodo   # mesmo formato, dados fictícios
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

DSN = "DenodoODBC"

# Janela da base histórica de churn de cartões (anomes AAAAMM)
ANOMES_INICIAL = 202511
ANOMES_FINAL = 202612


def _select(tabela: str, colunas: list[str], where: str | None = None) -> str:
    """Monta 'SELECT tabela.coluna AS coluna, ... FROM tabela [WHERE ...]'."""
    campos = ",\n    ".join(f"{tabela}.{c} AS {c}" for c in colunas)
    sql = f"SELECT\n    {campos}\nFROM {tabela}"
    if where:
        sql += f"\nWHERE {where}"
    return sql


# ───────────────────────── 3º: histórico de churn de cartões (1 linha por cartão e mês)
TABELA_CHURN_CARTOES = "churn_cartoes_historico"
COLUNAS_CHURN_CARTOES = [
    "ano_mes", "num_cartao", "cpf_cnpj", "num_proba_churn", "flg_churn_binario", "des_faixa_churn",
    "flg_churn_cnpj", "qtd_compras_mes", "num_slope_vlr_tx_rotativo", "num_meses_historico",
    "num_score_principalidade", "vlr_limite_total", "vlr_limite_disponivel_total", "des_nivel_risco",
    "des_score", "num_slope_qtd_compras_mes", "vlr_margem_contribuicao_cartoes", "qtd_recusas",
    "num_slope_limite_cheque", "des_bucket_local", "num_slope_media_vlr_compras_mes", "flg_cartao_novo",
    "qtd_estabelecimentos_mes", "num_slope_qtd_estabelecimentos_mes", "num_media_vlr_compras_mes",
    "num_slope_vlr_limite_total", "num_slope_total_sicredi_outros_creditos",
    "num_slope_qtd_compras_credito_d", "flg_digital_acessou_30d", "tpo_pessoa", "cod_central",
    "des_central", "cod_cooperativa", "cod_agencia", "des_bandeira", "des_produto",
    "tpo_funcionalidade", "des_subsegmento",
]
churn_cartoes_historico = _select(
    TABELA_CHURN_CARTOES, COLUNAS_CHURN_CARTOES,
    f"(filtro_ano_mes_inicial = {ANOMES_INICIAL} AND filtro_ano_mes_final = {ANOMES_FINAL})")

# ───────────────────────── 2º: associado prestes a sair da cooperativa (churn do associado)
TABELA_CHURN_ASSOCIADO = "cia_mpc_mod_churn_atual"
COLUNAS_CHURN_ASSOCIADO = [
    "ano_mes", "cod_cooperativa", "cpf_cnpj", "des_segmento", "des_subsegmento", "faixa_principalidade",
    "faixa_risco_atual", "score_prob_churn", "des_categoria_prob_churn", "motivadores_importantes",
    "des_cluster", "acoes_sugeridas", "des_resumo", "data_insercao", "data_atualizacao",
]
churn_associado = _select(TABELA_CHURN_ASSOCIADO, COLUNAS_CHURN_ASSOCIADO)

# ───────────────────────── 4º: propensão à inadimplência no cartão
TABELA_PROPENSAO_INAD = "cia_ctx_cre_mod_propensao_inad_cartoes_atual"
COLUNAS_PROPENSAO_INAD = [
    "ano_mes", "cod_cooperativa", "cpf_cnpj", "porte_padrao", "des_origem", "des_segmento_rfm_cartoes",
    "num_score_inadimplencia", "des_score_inadimplencia", "des_nivel_risco",
    "des_classificacao_matriz_inadimplencia", "mastercard_black", "visa_gold", "visa_platinum",
    "mastercard_gold", "visa_classic", "visa_infinite", "visa_touch", "mastercard_internacional",
    "mastercard_platinum", "visa_internacional", "qtd_flg_debito_automatico_ativo",
    "qtd_flg_debito_automatico_inativo", "qtd_conta_cartao", "max_valor_limite_total",
    "total_valor_limite_total", "max_valor_limite_utilizado", "total_valor_limite_utilizado",
    "max_saldo_rotativo_12meses", "total_saldo_rotativo_12meses", "total_qtd_fatura_12meses",
    "total_qtd_faturas_parceladas_12meses", "total_qtd_faturas_pagas_totalmente_12meses",
    "total_qtd_faturas_rotativadas_12meses", "total_qtd_faturas_zeradas_12meses",
    "total_qtd_faturas_sem_pagamento_12meses", "data_execucao", "data_insercao", "data_atualizacao",
]
propensao_inadimp_cart = _select(TABELA_PROPENSAO_INAD, COLUNAS_PROPENSAO_INAD)

# ───────────────────────── 1º: quem está propenso ao cartão (só família CARTAO)
TABELA_SCORE_PROPENSAO = "cia_scores_propensao_atual"
COLUNAS_SCORE_PROPENSAO = [
    "data_execucao", "ano_mes", "cod_cooperativa", "cpf_cnpj", "des_produto", "des_base_origem",
    "vlr_score_raw", "vlr_score_normalizado", "flg_propenso", "data_atualizacao_origem",
    "data_insercao", "data_atualizacao", "des_produto_normalizado", "des_tipo_familia_normalizado",
]
score_propensoes_cartao = _select(TABELA_SCORE_PROPENSAO, COLUNAS_SCORE_PROPENSAO,
                                  "des_tipo_familia_normalizado = 'CARTAO'")

# Ordem de execução e nome do DataFrame (e do arquivo gravado em output/)
CONSULTAS = {
    "df_propensao_cartao": score_propensoes_cartao,            # 1º obtém quem está propenso ao cartão
    "df_churn_assoc": churn_associado,                         # 2º associado prestes a sair da cooperativa
    "df_churn_cartoes_historico": churn_cartoes_historico,     # 3º histórico de churns no cartão
    "df_propensao_inad_cartoes": propensao_inadimp_cart,       # 4º propensão à inadimplência no cartão
}

# Colunas de cada DataFrame (usadas pelo gerador de dados fictícios no mesmo formato)
COLUNAS = {
    "df_propensao_cartao": COLUNAS_SCORE_PROPENSAO,
    "df_churn_assoc": COLUNAS_CHURN_ASSOCIADO,
    "df_churn_cartoes_historico": COLUNAS_CHURN_CARTOES,
    "df_propensao_inad_cartoes": COLUNAS_PROPENSAO_INAD,
}


def conectar():
    """Conexão ODBC com o Denodo (usa o DSN configurado na máquina; sem senha no código)."""
    import pyodbc
    return pyodbc.connect(f"DSN={DSN}")


def extrair(pasta: str | Path = "output", conn=None, salvar: bool = True) -> dict[str, pd.DataFrame]:
    """Executa as 4 consultas e devolve {nome_do_dataframe: DataFrame}. Grava CSV em `pasta`.
    Os arquivos contêm CPF/CNPJ reais: mantenha a pasta fora de repositórios e de e-mails."""
    fechar = conn is None
    conn = conn or conectar()
    destino = Path(pasta)
    if salvar:
        destino.mkdir(parents=True, exist_ok=True)
    brutos: dict[str, pd.DataFrame] = {}
    try:
        for nome, consulta in CONSULTAS.items():
            df = pd.read_sql(consulta, conn)
            print(f"{nome}: {len(df):,} linhas".replace(",", "."))
            brutos[nome] = df
            if salvar:
                df.to_csv(destino / f"{nome}.csv", index=False, sep=";", encoding="utf-8-sig")
    finally:
        if fechar:
            conn.close()
    return brutos


if __name__ == "__main__":
    extrair()
