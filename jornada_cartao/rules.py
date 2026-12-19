"""Propensão por associado e classificação (precedência: a primeira regra que casar vence)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config


def preparar_propensao(prop: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """Base associado x produto -> uma linha por associado, só família cartão.
    tem_propensao: algum produto de cartão com score > corte (recomendação da área: atuar acima de 0,50),
    e dentro de produtos_oferta, se definido.
    indica_upgrade: produto de upgrade com score > corte (upgrade com score baixo não vira ação).
    qtd_produtos_acima_corte: quantos produtos de cartão passaram do corte."""
    k, fam, prod = cfg.chave, cfg.col_familia, cfg.col_produto
    p = prop[prop[fam].astype(str).str.upper().str.strip() == cfg.familia_cartao].copy()
    p[prod] = p[prod].astype(str).str.upper().str.strip()
    tem_prob = bool(cfg.col_prop_cartao) and cfg.col_prop_cartao in p.columns
    p["_prob"] = p[cfg.col_prop_cartao].astype(float) if tem_prob else np.nan
    forte = (p["_prob"] > cfg.corte_prop_cartao) if tem_prob else pd.Series(True, index=p.index)
    if cfg.produtos_oferta:
        forte &= p[prod].isin(cfg.produtos_oferta)
    p["_forte"] = forte
    p["_up"] = p[prod].isin(cfg.produtos_upgrade) & forte
    p = p.sort_values("_prob", ascending=False, na_position="last")
    g = p.groupby(k).agg(prob_cartao=("_prob", "max"), tem_propensao=("_forte", "any"),
                         indica_upgrade=("_up", "any"), produto_propenso=(prod, "first"),
                         qtd_produtos_acima_corte=("_forte", "sum")).reset_index()
    g["presente_propensao"] = True
    return g


def classificar(estado: pd.DataFrame, prop: pd.DataFrame, churn: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    k = cfg.chave
    df = (estado.merge(prop, on=k, how="outer")
          .merge(churn[[k, cfg.col_churn]].assign(presente_churn_assoc=True), on=k, how="outer"))
    for b in ["tem_cartao_ativo", "em_churn_cartao", "em_pre_churn_cartao", "inadimplente_atual",
              "tem_propensao", "indica_upgrade", "presente_cartoes", "presente_propensao",
              "presente_churn_assoc"]:
        df[b] = df[b].fillna(False).astype(bool)
    for n in ["qtd_cartoes_ativos", "limite_ativo_total"]:
        df[n] = df[n].fillna(0)
    df["produto_propenso"] = df["produto_propenso"].fillna("")
    df["em_churn_associado"] = df[cfg.col_churn].fillna(False).astype(bool)

    ativo, ch_a, ch_c, prop_ = (df["tem_cartao_ativo"], df["em_churn_associado"],
                                df["em_churn_cartao"], df["tem_propensao"])
    df["jornada"] = np.select(
        [ativo & (ch_a | ch_c), ~ativo & ch_a & prop_, ~ativo & ~ch_a & prop_, ativo & prop_],
        ["REATIVACAO", "OFERTA", "BUSCAR_NOVA_OFERTA", "IGNORAR_ATIVO"], default="SEM_ACAO")
    re = df["jornada"].eq("REATIVACAO")
    df["motivo_reativacao"] = np.select(
        [re & ch_a & ch_c, re & ch_a, re & ch_c], ["AMBOS", "CHURN_ASSOCIADO", "CHURN_CARTAO"], default="")
    return df
