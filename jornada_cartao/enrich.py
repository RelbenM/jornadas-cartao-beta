"""Enriquecimento: ação da reativação (pelo produto da propensão) e filtro de risco da oferta."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config


def enriquecer_reativacao(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Produto de upgrade na propensão => UPGRADE_CARTAO; senão MAJORACAO_LIMITE.
    Majoração para inadimplente atual é bloqueada."""
    re = df["jornada"].eq("REATIVACAO")
    df["acao"] = np.select([re & df["indica_upgrade"], re, df["jornada"].eq("OFERTA")],
                           ["UPGRADE_CARTAO", "MAJORACAO_LIMITE", "OFERTA_CARTAO"], default="")
    df["motivo_bloqueio"] = np.where(df["acao"].eq("MAJORACAO_LIMITE") & df["inadimplente_atual"],
                                     "INADIMPLENTE_ATUAL", "")
    return df


def enriquecer_oferta(df: pd.DataFrame, inad: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Score de inadimplência só para OFERTA. Sem score => não envia."""
    k = cfg.chave
    df = df.merge(inad[[k, cfg.col_pd]].drop_duplicates(k, keep="last"), on=k, how="left")
    df = df.rename(columns={cfg.col_pd: "prob_inadimplencia"})
    of = df["jornada"].eq("OFERTA")
    p = df["prob_inadimplencia"]
    df.loc[~of, "prob_inadimplencia"] = np.nan  # só a oferta usa o score
    p = df["prob_inadimplencia"]
    df["status_oferta"] = np.select([of & p.isna(), of & (p > cfg.corte_pd), of],
                                    ["SEM_SCORE_INAD", "BLOQUEADO_RISCO", "ELEGIVEL"], default="")
    return df
