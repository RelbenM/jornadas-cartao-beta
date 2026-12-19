"""Fonte Denodo: converte os 4 DataFrames de sql.py nas 5 entradas que o pipeline espera.

  df_churn_cartoes_historico -> cartoes  (último mês de cada cartão; ativo = presente no mês mais recente)
                             -> churn_cartao (flg_churn_binario; pré-churn = num_proba_churn >= corte)
  df_churn_assoc             -> churn_associado (score_prob_churn >= corte_churn_assoc)
  df_propensao_cartao        -> propensao (score decimal de cfg.col_score_propensao_denodo como prob_cartao;
                                o corte corte_prop_cartao = 0,50 é aplicado em rules.py)
  df_propensao_inad_cartoes  -> inadimplencia (num_score_inadimplencia como prob_inadimplencia)

Os nomes de coluna são comparados sem underscores e em minúsculas ("anomes" == "ano_mes").
Scores em escala 0-100 ou 0-1000 são trazidos para 0-1.
"""
from __future__ import annotations

import copy
import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import ingest
from .config import Config

log = logging.getLogger("jornada_cartao")

ARQUIVOS = ("df_propensao_cartao", "df_churn_assoc", "df_churn_cartoes_historico", "df_propensao_inad_cartoes")

COLS_HIST = ["ano_mes", "num_cartao", "cpf_cnpj", "num_proba_churn", "flg_churn_binario",
             "vlr_limite_total", "tpo_funcionalidade"]
COLS_CHURN_ASSOC = ["cpf_cnpj", "score_prob_churn", "data_atualizacao"]
COLS_PROP = ["cpf_cnpj", "des_tipo_familia_normalizado", "des_produto_normalizado", "data_execucao"]
COLS_INAD = ["cpf_cnpj", "num_score_inadimplencia"]


def _k(nome) -> str:
    return re.sub(r"[^a-z0-9]", "", str(nome).lower())


def padronizar(df: pd.DataFrame, esperadas: list[str], nome: str) -> pd.DataFrame:
    """Renomeia colunas para o snake_case esperado, ignorando underscores e maiúsculas."""
    mapa = {_k(c): c for c in esperadas}
    df = df.rename(columns={c: mapa[_k(c)] for c in df.columns if _k(c) in mapa})
    faltando = [c for c in esperadas if c not in df.columns]
    if faltando:
        raise ValueError(f"[{nome}] colunas ausentes: {faltando}. Recebidas: {list(df.columns)}")
    return df


def _num(s: pd.Series) -> pd.Series:
    return pd.to_numeric(s.astype("string").str.replace(",", ".", regex=False), errors="coerce")


def _prob(s: pd.Series, nome: str) -> pd.Series:
    p = _num(s)
    mx = p.max()
    if pd.notna(mx) and mx > 1:
        escala = 100 if mx <= 100 else 1000
        log.warning("[%s] score com máximo %.2f: dividindo por %d para ficar em 0-1", nome, mx, escala)
        p = p / escala
    return p


def _id(s: pd.Series) -> pd.Series:
    """Número do cartão como texto (o ODBC pode devolver 1234.0)."""
    return s.astype("string").str.strip().str.replace(r"\.0$", "", regex=True)


def _texto(df: pd.DataFrame) -> pd.DataFrame:
    """O pipeline espera texto, como se viesse de CSV."""
    return df.astype(str).replace({"nan": "", "NaT": "", "<NA>": "", "None": ""})


def ler_pasta(pasta: str | Path) -> dict[str, pd.DataFrame]:
    """Lê os CSV gravados por sql.extrair (output/) ou pelo gerador fictício (data/ficticio_denodo/)."""
    p = Path(pasta)
    faltando = [n for n in ARQUIVOS if not (p / f"{n}.csv").exists()]
    if faltando:
        raise FileNotFoundError(f"Em {p}: faltam {[f + '.csv' for f in faltando]}. "
                                "Rode 'python sql.py' (Denodo) ou 'python gerar_dados_ficticios.py' (fictício).")
    return {n: ingest.carregar_csv(p / f"{n}.csv") for n in ARQUIVOS}


def converter(brutos: dict[str, pd.DataFrame], cfg: Config) -> tuple[dict[str, pd.DataFrame], Config]:
    """Devolve ({cartoes, propensao, churn_associado, churn_cartao, inadimplencia}, cfg ajustado)."""
    k = cfg.chave

    # ── cartões e churn de cartão: último registro de cada cartão no histórico
    h = padronizar(brutos["df_churn_cartoes_historico"], COLS_HIST, "df_churn_cartoes_historico")
    h = h.assign(_am=_num(h["ano_mes"]), _id=_id(h["num_cartao"])).dropna(subset=["_am"])
    if h.empty:
        raise ValueError("[df_churn_cartoes_historico] sem linhas com ano_mes válido")
    mes = int(h["_am"].max())
    foto = pd.Timestamp(year=mes // 100, month=mes % 100, day=1)
    u = h.sort_values("_am").drop_duplicates("_id", keep="last")
    prob_churn = _prob(u["num_proba_churn"], "num_proba_churn").fillna(0)
    churn = _num(u["flg_churn_binario"]).fillna(0) >= 1
    cartoes = pd.DataFrame({
        k: u["cpf_cnpj"], cfg.col_cartao_id: u["_id"],
        "status_cartao": np.where(u["_am"].eq(mes), "ATIVO", "FORA_DA_BASE"),
        "funcionalidade": u["tpo_funcionalidade"], cfg.col_limite: _num(u["vlr_limite_total"]),
        cfg.col_inadimplente: "0", cfg.col_data_cartoes: foto})
    churn_cartao = pd.DataFrame({
        cfg.col_cartao_id: u["_id"], cfg.col_churn_cartao: churn.astype(int),
        cfg.col_pre_churn_cartao: (churn | (prob_churn >= cfg.corte_pre_churn_cartao)).astype(int)})
    log.warning("Fonte Denodo: não há coluna de inadimplência atual por cartão; "
                "o bloqueio INADIMPLENTE_ATUAL fica desligado.")

    # ── churn do associado (pode haver um registro por cooperativa: fica o maior score)
    a = padronizar(brutos["df_churn_assoc"], COLS_CHURN_ASSOC, "df_churn_assoc")
    a = a.assign(_p=_prob(a["score_prob_churn"], "score_prob_churn")).sort_values("_p")
    churn_assoc = pd.DataFrame({k: a["cpf_cnpj"], cfg.col_churn: (a["_p"] >= cfg.corte_churn_assoc).astype(int),
                                cfg.col_data_churn: pd.to_datetime(a["data_atualizacao"], errors="coerce")})

    # ── propensão ao cartão (associado x produto)
    score = cfg.col_score_propensao_denodo
    p = padronizar(brutos["df_propensao_cartao"], COLS_PROP + [score], "df_propensao_cartao")
    propensao = pd.DataFrame({
        k: p["cpf_cnpj"], cfg.col_familia: p["des_tipo_familia_normalizado"],
        cfg.col_produto: p["des_produto_normalizado"],
        (cfg.col_prop_cartao or "prob_cartao"): _prob(p[score], score),
        cfg.col_data_propensao: pd.to_datetime(p["data_execucao"], errors="coerce")})

    # ── propensão à inadimplência (fica o maior score por associado)
    i = padronizar(brutos["df_propensao_inad_cartoes"], COLS_INAD, "df_propensao_inad_cartoes")
    i = i.assign(_p=_prob(i["num_score_inadimplencia"], "num_score_inadimplencia")).sort_values("_p")
    inad = pd.DataFrame({k: i["cpf_cnpj"], cfg.col_pd: i["_p"]})

    cfg = copy.copy(cfg)
    cfg.filtros_ativo = dict(cfg.filtros_ativo_denodo)
    entradas = {"cartoes": cartoes, "propensao": propensao, "churn_associado": churn_assoc,
                "churn_cartao": churn_cartao, "inadimplencia": inad}
    return {n: _texto(d.reset_index(drop=True)) for n, d in entradas.items()}, cfg
