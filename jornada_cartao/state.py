"""Estado do associado: uma linha por CPF a partir dos cartões."""
from __future__ import annotations

import logging

import numpy as np
import pandas as pd

from .config import Config

log = logging.getLogger("jornada_cartao")


def marcar_ativos(cartoes: pd.DataFrame, cfg: Config) -> pd.Series:
    m = pd.Series(True, index=cartoes.index)
    for col, val in cfg.filtros_ativo.items():
        m &= cartoes[col].astype(str).str.upper().str.strip().eq(str(val).upper())
    return m


def resumir_cartoes(cartoes: pd.DataFrame, churn_cartao: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Churn de cartão vem POR CARTÃO; agrega por CPF só entre cartões ativos
    (em churn = tem cartão ativo E todos os ativos em churn)."""
    k, fc, fp = cfg.chave, cfg.col_churn_cartao, cfg.col_pre_churn_cartao
    cc = churn_cartao.drop_duplicates(cfg.col_cartao_id, keep="last")
    c = cartoes.merge(cc[[cfg.col_cartao_id, fc, fp]], on=cfg.col_cartao_id, how="left")
    sem = int(c[fc].isna().sum())
    if sem:
        log.warning("%d cartões sem registro na base de churn de cartão (tratados como sem churn)", sem)
    for f in (fc, fp):
        c[f] = c[f].fillna(False).astype(bool)
    c["_ativo"] = marcar_ativos(c, cfg)
    c["_lim"] = np.where(c["_ativo"], c[cfg.col_limite].fillna(0.0), 0.0)
    c["_inad"] = c[cfg.col_inadimplente].fillna(False).astype(bool)

    r = c.groupby(k).agg(
        tem_cartao_ativo=("_ativo", "any"), qtd_cartoes_ativos=("_ativo", "sum"),
        limite_ativo_total=("_lim", "sum"), inadimplente_atual=("_inad", "any")).reset_index()
    a = c[c["_ativo"]].groupby(k).agg(em_churn_cartao=(fc, "all"), em_pre_churn_cartao=(fp, "all")).reset_index()
    r = r.merge(a, on=k, how="left")
    r["em_churn_cartao"] = r["em_churn_cartao"].fillna(False).astype(bool)
    r["em_pre_churn_cartao"] = r["em_pre_churn_cartao"].fillna(False).astype(bool) & ~r["em_churn_cartao"]
    r["presente_cartoes"] = True
    return r
