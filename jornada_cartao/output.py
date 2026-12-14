"""Saída: decisão de envio, prioridade, supressão, grupo de controle e exportação."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from .config import Config


def decidir_envio(df: pd.DataFrame) -> pd.DataFrame:
    df["enviar_comercial"] = ((df["jornada"].eq("REATIVACAO") & df["motivo_bloqueio"].eq(""))
                              | (df["jornada"].eq("OFERTA") & df["status_oferta"].eq("ELEGIVEL")))
    return df


def aplicar_supressao(df: pd.DataFrame, historico: pd.DataFrame | None, data_exec: pd.Timestamp,
                      cfg: Config) -> pd.DataFrame:
    """Não reenviar o mesmo associado/jornada dentro de dias_supressao.
    historico: colunas [cpf_cnpj, jornada, data_execucao]."""
    df["motivo_bloqueio"] = df["motivo_bloqueio"].astype(str)
    if historico is None or historico.empty:
        return df
    h = historico.copy()
    h[cfg.chave] = h[cfg.chave].astype(str).str.zfill(11)
    h["data_execucao"] = pd.to_datetime(h["data_execucao"])
    rec = h[h["data_execucao"] >= data_exec - pd.Timedelta(days=cfg.dias_supressao)]
    rec = rec[[cfg.chave, "jornada"]].drop_duplicates().assign(_sup=True)
    df = df.merge(rec, on=[cfg.chave, "jornada"], how="left")
    sup = df["_sup"].fillna(False).astype(bool) & df["enviar_comercial"]
    df.loc[sup, "motivo_bloqueio"] = "SUPRESSAO_RECENTE"
    df.loc[sup, "enviar_comercial"] = False
    return df.drop(columns="_sup")


def calcular_prioridade(df: pd.DataFrame) -> pd.DataFrame:
    """1 = mais prioritário. Só para quem envia. Reativação: AMBOS primeiro e depois
    limite x (1 + indica_upgrade). Oferta: maior prob. de cartão; desempate por menor inadimplência."""
    df["prioridade"] = np.nan
    env = df["enviar_comercial"]
    re = df[env & df["jornada"].eq("REATIVACAO")].copy()
    if len(re):
        re["_s"] = re["limite_ativo_total"] * (1 + re["indica_upgrade"].astype(int))
        re = re.sort_values(["_s"], ascending=False)
        re["_g"] = re["motivo_reativacao"].ne("AMBOS").astype(int)
        re = re.sort_values(["_g", "_s"], ascending=[True, False])
        df.loc[re.index, "prioridade"] = np.arange(1, len(re) + 1)
    of = df[env & df["jornada"].eq("OFERTA")].copy()
    if len(of):
        of = of.sort_values(["prob_cartao", "prob_inadimplencia"], ascending=[False, True])
        df.loc[of.index, "prioridade"] = np.arange(1, len(of) + 1)
    return df


def aplicar_controle(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    if not cfg.controle_ativo:
        return df
    rng = np.random.default_rng(cfg.semente)
    sorteio = rng.random(len(df)) < cfg.controle_pct
    df["grupo"] = np.where(df["enviar_comercial"], np.where(sorteio, "CONTROLE", "TRATAMENTO"), "")
    return df


def exportar(df: pd.DataFrame, pasta: str | Path) -> dict:
    p = Path(pasta)
    p.mkdir(parents=True, exist_ok=True)
    comp, env = p / "jornadas_completo.csv", p / "lista_comercial.csv"
    df.to_csv(comp, index=False, sep=";", encoding="utf-8-sig")
    lista = df[df["enviar_comercial"] & ~df.get("grupo", pd.Series("", index=df.index)).eq("CONTROLE")]
    lista.sort_values(["jornada", "prioridade"]).to_csv(env, index=False, sep=";", encoding="utf-8-sig")
    return {"completo": comp, "lista": env}
